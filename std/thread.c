#include "locks.h"
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include "budget.h"
#ifdef _WIN32
#include <process.h>
#endif
void lp_worker_begin(void);
void lp_reset(void *);

// Each worker has at most one synchronous dependency. Both registries use
// the same lock, so checking the chain and claiming the join are atomic.
// The join claim (or the inline call stack) keeps each target alive until
// its incoming edge is removed, before recycling the slot or freeing it.
typedef struct WaitNode {
  struct WaitNode *waiting;
} WaitNode;
static _Thread_local WaitNode *caller;

static int can_wait(WaitNode *target) {
  if (!caller) return 1;
  for (WaitNode *p = target; p; p = p->waiting)
    if (p == caller) return 0;
  return 1;
}

static int begin_wait(WaitNode *target) {
  if (!can_wait(target)) return 0;
  if (caller) caller->waiting = target;
  return 1;
}

static void end_wait(void) {
  if (caller) caller->waiting = NULL;
}

typedef struct {
  WaitNode wait;
  int64_t id, argument, result;
  int busy;
  atomic_int ready;
  int64_t (*worker)(int64_t);
#ifdef _WIN32
  HANDLE handle;
#else
  pthread_t handle;
#endif
} Job;
static Job jobs[CAPACITY];
static _Thread_local Job *current;
// All registry transitions happen under the lock. A reserved slot is busy
// until the OS handle has been published, even if its worker finishes first.
static int unused, available;
static int released[CAPACITY];

static void recycle(Job *job) {
  job->id = 0;
  released[available++] = (int)(job - jobs);
}

#ifdef _WIN32
static unsigned __stdcall run_job(void *ptr)
#else
static void *run_job(void *ptr)
#endif
{
  Job *job = ptr;
  current = job;
  caller = &job->wait;
  lp_worker_begin();
  job->result = job->worker(job->argument);
  lp_reset(NULL);
  atomic_store_explicit(&job->ready, 1, memory_order_release);
  return 0;
}

int64_t larstd_spawn(int64_t fn, int64_t argument) {
  enter();
  if ((!available && unused == CAPACITY) || serial >= INT64_MAX / CAPACITY) {
    leave();
    return 0;
  }
  int index = available ? released[--available] : unused++;
  Job *job = jobs + index;
  int64_t id = next_id() * CAPACITY + index;
  job->id = id;
  job->busy = 1;
  atomic_store_explicit(&job->ready, 0, memory_order_relaxed);
  leave();

  job->argument = argument;
  job->worker = (int64_t (*)(int64_t))(uintptr_t)fn;
#ifdef _WIN32
  job->handle = (HANDLE)_beginthreadex(NULL, 0, run_job, job, 0, NULL);
  int ok = job->handle != NULL;
#else
  int ok = pthread_create(&job->handle, NULL, run_job, job) == 0;
#endif
  enter();
  job->busy = 0;
  if (!ok)
    recycle(job);
  leave();
  return ok ? id : 0;
}

// Validate the generation under the registry lock. A poll never claims
// the handle, and workers can publish completion without taking the lock.
static int64_t future_status(int64_t id, int64_t *result);

int64_t larstd_ready(int64_t id) {
  if (id < 0) return future_status(id, NULL);
  if (id <= 0)
    return -1;
  Job *job = jobs + id % CAPACITY;
  enter();
  int ready = -1;
  if (job->id == id && !job->busy && current != job)
    ready = atomic_load_explicit(&job->ready, memory_order_acquire);
  leave();
  return ready;
}

int64_t larstd_join(int64_t id, int64_t *result) {
  if (id < 0) return future_status(id, result) == 1;
  if (id <= 0)
    return 0;
  Job *job = jobs + id % CAPACITY;
  enter();
  if (job->id != id || job->busy || !begin_wait(&job->wait)) {
    leave();
    return 0;
  }
  job->busy = 1;
  leave();
#ifdef _WIN32
  int ok = WaitForSingleObject(job->handle, INFINITE) == WAIT_OBJECT_0;
  if (ok)
    CloseHandle(job->handle);
#else
  int ok = pthread_join(job->handle, NULL) == 0;
#endif
  enter();
  end_wait();
  if (ok) {
    *result = job->result;
    recycle(job);
  }
  job->busy = 0;
  leave();
  return ok;
}

// A negative handle refers to a lightweight work item. A worker owns the
// item until it publishes done. Only one waiter may consume its result.
// The registry lock protects both indexes. Tasks and groups embed an Entry
// as their first member. Rehashing never moves handles or wait graph nodes.
typedef struct Entry {
  int64_t id;
  struct Entry *next;
} Entry;

enum { INITIAL_BUCKETS = 256 };
typedef struct {
  Entry **slots;
  size_t capacity, count;
  Entry *inline_slots[INITIAL_BUCKETS];
} Index;
static Index tasks = {tasks.inline_slots, INITIAL_BUCKETS, 0, {NULL}};
static Index groups = {groups.inline_slots, INITIAL_BUCKETS, 0, {NULL}};

static size_t bucket(int64_t id, size_t capacity) {
  uint64_t key = (uint64_t)id;
  return (size_t)(key ^ (key >> 32) ^ (key >> 16)) & (capacity - 1);
}

static void resize_index(Index *index, size_t capacity) {
  Entry **slots = capacity == INITIAL_BUCKETS ? index->inline_slots : lp_calloc(capacity, sizeof *slots);
  if (!slots) return; // A larger index is optional. Existing chains remain valid.
  for (size_t i = 0; i < index->capacity; ++i) {
    Entry *entry = index->slots[i];
    index->slots[i] = NULL;
    while (entry) {
      Entry *next = entry->next;
      size_t pos = bucket(entry->id, capacity);
      entry->next = slots[pos];
      slots[pos] = entry;
      entry = next;
    }
  }
  if (index->slots != index->inline_slots) lp_free(index->slots);
  index->slots = slots;
  index->capacity = capacity;
}

static Entry **find_slot(Index *index, int64_t id) {
  Entry **slot = &index->slots[bucket(id, index->capacity)];
  while (*slot && (*slot)->id != id) slot = &(*slot)->next;
  return slot;
}

static void publish(Index *index, Entry *entry, int64_t id) {
  if (index->count >= index->capacity * 2 && index->count % index->capacity == 0 &&
      index->capacity <= SIZE_MAX / sizeof(Entry *) / 2)
    resize_index(index, index->capacity * 2);
  // next_id never reuses a handle. No search is needed on insertion.
  size_t pos = bucket(id, index->capacity);
  entry->id = id;
  entry->next = index->slots[pos];
  index->slots[pos] = entry;
  ++index->count;
}

static void unpublish(Index *index, Entry *entry) {
  *find_slot(index, entry->id) = entry->next;
  --index->count;
  if (index->capacity > INITIAL_BUCKETS && index->count == index->capacity / 4)
    resize_index(index, index->capacity / 2);
  else if (!index->count && index->capacity > INITIAL_BUCKETS)
    resize_index(index, INITIAL_BUCKETS);
}

#ifdef _WIN32
typedef CONDITION_VARIABLE Completion;
#else
typedef pthread_cond_t Completion;
#endif
typedef struct Group Group;
typedef struct Queue {
  struct Task *first, *last;
} Queue;
typedef struct Task {
  Entry entry;
  WaitNode wait;
  Completion *waiter;
  struct Task *next, *prev, *parent;
  Group *group;
  struct Task *older, *newer;
  int64_t argument, result;
  int64_t (*fn)(int64_t);
  Queue *queue;
  struct TaskPage *page;
  unsigned char done, joining, skipped, resume;
  atomic_int requested;
} Task;
static _Thread_local Task *running;
unsigned lp_compute_limit(void);
int lp_worker_acquire(void);
void lp_worker_release(void);
void lp_compute_started(void);
enum { POOL = 256 };
// The last deque accepts external submissions in FIFO order. Each worker
// owns the tail of its own deque. Thieves take from the opposite end.
// All queue pointers are protected by the same lock as the handle table.
static Queue queues[POOL + 1];
static _Thread_local Queue *local_queue;
// Group membership and the task registry share one lock. A completed
// task remains a member until an individual join or the final drain.
struct Group {
  Entry entry;
  int sealed, draining;
  Task *members;
};
// Registry lock protects all pool accounting. Newly started workers count as
// available before they enter the scheduler. Inline calls borrow their caller.
static unsigned workers, busy, worker_limit;
static size_t queued;
void *lp_mark(void);
int64_t lp_task_id(void);
void lp_set_task_id(int64_t id);

#ifdef _WIN32
static CONDITION_VARIABLE work_ready = CONDITION_VARIABLE_INIT;
static void signal_work(void) { WakeConditionVariable(&work_ready); }
static void wait_work(void) { SleepConditionVariableSRW(&work_ready, &registry, INFINITE, 0); }
#else
static pthread_cond_t work_ready = PTHREAD_COND_INITIALIZER;
static void signal_work(void) { pthread_cond_signal(&work_ready); }
static void wait_work(void) { pthread_cond_wait(&work_ready, &registry); }
#endif

// joining and draining are mutually exclusive. There is at most one
// sleeper per task, so store its condition only for the duration of a wait.
// Registration, publication and removal all hold the registry lock.
static void wait_until_done(Task *t) {
  if (t->done) return;
#ifdef _WIN32
  Completion ready = CONDITION_VARIABLE_INIT;
  t->waiter = &ready;
  while (!t->done) SleepConditionVariableSRW(&ready, &registry, INFINITE, 0);
  t->waiter = NULL;
#else
  Completion ready = PTHREAD_COND_INITIALIZER;
  t->waiter = &ready;
  while (!t->done) pthread_cond_wait(&ready, &registry);
  t->waiter = NULL;
  pthread_cond_destroy(&ready);
#endif
}

static void complete(Task *t) {
  t->done = 1;
  if (!t->waiter) return;
#ifdef _WIN32
  WakeConditionVariable(t->waiter);
#else
  pthread_cond_signal(t->waiter);
#endif
}

static void enqueue(Queue *q, Task *t);

// Only the executing worker may set the next state. Publish it after the
// step returns, so defers and region cleanup precede any new invocation.
int64_t larstd_reschedule(int64_t state) {
  if (!running || running->parent || running->resume) return 0;
  running->argument = state;
  running->resume = 1;
  return 1;
}

// Enter and return with the registry locked. Never run user code under
// the lock. A worker can claim the next job in the same critical section
// that publishes the previous result, without an extra lock handoff.
static void execute_task(Task *t, int inherit) {
  leave();
  // Only nested dispatch has an enclosing region or identity to save.
  void *mark = running ? lp_mark() : NULL;
  int64_t outer = running ? lp_task_id() : 0;
  WaitNode *outer_caller = caller;
  caller = &t->wait;
  Task *outer_task = running;
  t->parent = inherit ? outer_task : NULL;
  running = t;
  lp_set_task_id(t->entry.id);
  t->result = t->fn(t->argument);
  lp_set_task_id(outer);
  running = outer_task;
  lp_reset(mark);
  enter();
  caller = outer_caller;
  end_wait();
  if (t->resume) {
    t->resume = 0;
    if (!atomic_load_explicit(&t->requested, memory_order_acquire)) {
      // FIFO behind existing external work, even on a one-worker pool.
      enqueue(&queues[POOL], t);
      if (queued <= workers - busy) signal_work();
      return;
    }
    t->skipped = 1;
  }
  complete(t);
}

// Both cancellation and dispatch remove items under the same registry lock.
// Once dequeued, the worker owns the task until it publishes completion.
static void unlink_task(Task *t) {
  Queue *q = t->queue;
  if (t->prev) t->prev->next = t->next;
  else q->first = t->next;
  if (t->next) t->next->prev = t->prev;
  else q->last = t->prev;
  t->next = t->prev = NULL;
  t->queue = NULL;
  --queued;
}

static void enqueue(Queue *q, Task *t) {
  t->queue = q;
  t->prev = q->last;
  if (q->last) q->last->next = t;
  else q->first = t;
  q->last = t;
  ++queued;
}

static _Thread_local unsigned cursor, burst;

// Prefer depth-first execution for locality. Periodically take the oldest
// job from a rotating queue, including our own, to bound starvation under
// continuous local submission. An idle worker scans every queue before sleep.
static Task *take_work(void) {
  if (!queued) return NULL;
  if (queues[POOL].first && workers == 1 && !local_queue->last) return queues[POOL].first;
  if (local_queue->last && burst < 8) {
    ++burst;
    return local_queue->last;
  }
  burst = 0;
  for (unsigned n = 0; n <= workers; ++n) {
    Queue *q = &queues[cursor == workers ? POOL : cursor];
    cursor = cursor == workers ? 0 : cursor + 1;
    if (q->first) return q->first;
  }
  return NULL;
}

// A join or group drain pins t. Run the requested child first, then
// rotate normally so a rescheduled consumer cannot starve its producer.
// The registry remains locked between restoring and replacing the edge.
static void help_or_wait(Task *t) {
  Task *next = t;
  while (running && t->queue) {
    caller->waiting = &next->wait;
    unlink_task(next);
    execute_task(next, 0);
    if (!t->done) caller->waiting = &t->wait;
    if (t->queue) next = take_work();
  }
  wait_until_done(t);
  end_wait();
}

// A cooperative handoff preserves the caller's region and dependency edge.
// Bound the stack used by chains of explicit handoffs.
static _Thread_local unsigned handoffs;
int64_t larstd_yield_now(void) {
  if (!running || handoffs >= 32) return 0;
  enter();
  Task *t = take_work();
  if (!t || !begin_wait(&t->wait)) { leave(); return 0; }
  unlink_task(t);
  ++handoffs;
  execute_task(t, 0);
  --handoffs;
  leave();
  return 1;
}

#ifdef _WIN32
static unsigned __stdcall schedule_loop(void *owner)
#else
static void *schedule_loop(void *owner)
#endif
{
  local_queue = owner;
  cursor = (unsigned)(local_queue - queues) + 1;
  lp_worker_begin();
  enter();
  for (;;) {
    Task *t;
    while (!(t = take_work())) wait_work();
    unlink_task(t);
    ++busy;
    execute_task(t, 0);
    --busy;
  }
  return 0;
}

// Grow by at most one thread per submission. Count queued work as well as
// occupied workers, since several submissions can precede the first dequeue.
static int ensure_worker(void) {
  if (!worker_limit) worker_limit = lp_compute_limit();
  if (workers < worker_limit && queued >= workers - busy && lp_worker_acquire()) {
#ifdef _WIN32
    HANDLE h = (HANDLE)_beginthreadex(NULL, 0, schedule_loop, &queues[workers], 0, NULL);
    if (!h) { lp_worker_release(); return workers != 0; }
    CloseHandle(h);
#else
    pthread_t thread;
    if (pthread_create(&thread, NULL, schedule_loop, &queues[workers])) { lp_worker_release(); return workers != 0; }
    pthread_detach(thread);
#endif
    ++workers;
    lp_compute_started();
  }
  return workers != 0;
}

int64_t larstd_group(void) {
  Group *g = lp_calloc(1, sizeof *g);
  if (!g) return 0;
  enter();
  int64_t id = -next_id();
  if (id) publish(&groups, &g->entry, id);
  leave();
  if (!id) lp_free(g);
  return id;
}

// The registry lock also protects page membership. Full pages leave the
// available list. A sparse tail can pin at most 16 slots per retained job.
// With a hard byte limit use exact allocations so free space stays fungible.
enum { PAGE_TASKS = 16 };
typedef struct TaskPage {
  struct TaskPage *next, *prev;
  Task *available;
  unsigned live;
  Task slots[PAGE_TASKS];
} TaskPage;
static TaskPage *pages;
// An approximate hint is sufficient: the actual choice is protected by
// the registry and either representation can coexist with the other.
static atomic_int bulk_tasks;

static void unlink_page(TaskPage *p) {
  if (p->prev) p->prev->next = p->next;
  else pages = p->next;
  if (p->next) p->next->prev = p->prev;
}

static void link_page(TaskPage *p) {
  p->prev = NULL;
  p->next = pages;
  if (pages) pages->prev = p;
  pages = p;
}

static Task *claim_task(void) {
  if (!pages) {
    if (larstd_memory_limit() || larstd_memory_pressure())
      return lp_calloc(1, sizeof(Task));
    TaskPage *fresh = lp_malloc(sizeof *fresh);
    if (!fresh) return lp_calloc(1, sizeof(Task));
    fresh->live = 0;
    fresh->available = NULL;
    for (unsigned i = PAGE_TASKS; i--;) {
      fresh->slots[i].next = fresh->available;
      fresh->available = &fresh->slots[i];
    }
    link_page(fresh);
  }
  TaskPage *p = pages;
  Task *t = p->available;
  p->available = t->next;
  if (++p->live == PAGE_TASKS) unlink_page(p);
  memset(t, 0, sizeof *t);
  t->page = p;
  return t;
}

static void retire_task(Task *t) {
  TaskPage *p = t->page;
  if (!p) { lp_free(t); return; }
  if (p->live == PAGE_TASKS) link_page(p);
  t->next = p->available;
  p->available = t;
  if (!--p->live) {
    unlink_page(p);
    lp_free(p);
  }
}

static int64_t schedule(int64_t fn, int64_t argument, int64_t group, int forked) {
  Task *t;
  // Nested forks fan out from competing workers. Share their page
  // immediately rather than making each contend on the byte counter.
  int bulk = (running && forked) || atomic_load_explicit(&bulk_tasks, memory_order_relaxed);
  if (bulk) {
    enter();
    t = claim_task();
    if (!t) { leave(); return 0; }
  } else {
    t = lp_calloc(1, sizeof *t);
    if (!t) return 0;
  }
  atomic_init(&t->requested, 0);
  t->fn = (int64_t (*)(int64_t))(uintptr_t)fn;
  t->argument = argument;
  if (!bulk) enter();
  Group *g = group ? (Group *)*find_slot(&groups, group) : NULL;
  int64_t id = group && (!g || g->sealed) ? 0 : -next_id();
  if (!id || ((!running || forked) && !ensure_worker())) {
    retire_task(t);
    leave();
    return 0;
  }
  publish(&tasks, &t->entry, id);
  if (tasks.count == INITIAL_BUCKETS && !larstd_memory_limit())
    atomic_store_explicit(&bulk_tasks, 1, memory_order_relaxed);
  if (g) {
    t->group = g;
    t->older = g->members;
    if (t->older) t->older->newer = t;
    g->members = t;
  }
  if (running && !forked) {
    // The parent synchronously depends on this fresh, unblocked child
    // until execute_task returns. Include this edge in cycle detection.
    caller->waiting = &t->wait;
    execute_task(t, 1);
  } else {
    enqueue(local_queue ? local_queue : &queues[POOL], t);
    // Completion waiters cannot make progress until a task finishes. Wake
    // just one idle worker instead of broadcasting to the entire registry.
    if (queued <= workers - busy) signal_work();
  }
  leave();
  return id;
}

int64_t larstd_schedule(int64_t fn, int64_t argument) {
  return schedule(fn, argument, 0, 0);
}

int64_t larstd_schedule_in(int64_t fn, int64_t argument, int64_t group) {
  return group < 0 ? schedule(fn, argument, group, 0) : 0;
}

int64_t larstd_fork_in(int64_t fn, int64_t argument, int64_t group) {
  return group < 0 ? schedule(fn, argument, group, 1) : 0;
}

static int request_cancel(Task *t) {
  if (t->done || atomic_exchange_explicit(&t->requested, 1, memory_order_release))
    return 0;
  if (t->queue) {
    unlink_task(t);
    t->skipped = 1;
    complete(t);
  }
  return 1;
}

int64_t larstd_cancel_task(int64_t id) {
  if (id >= 0) return -1;
  enter();
  Task *t = (Task *)*find_slot(&tasks, id);
  int status = t ? request_cancel(t) : -1;
  leave();
  return status;
}

int64_t larstd_cancel_group(int64_t id) {
  enter();
  Group *g = (Group *)*find_slot(&groups, id);
  if (!g) { leave(); return -1; }
  g->sealed = 1;
  int64_t count = 0;
  for (Task *t = g->members; t; t = t->older) count += request_cancel(t);
  leave();
  return count;
}

int64_t larstd_finish_group(int64_t id) {
  enter();
  Group *g = (Group *)*find_slot(&groups, id);
  if (!g || g->draining) { leave(); return -1; }
  // An existing join owns its result. Do not steal it or wait for our
  // own completion, including through a chain of inline children.
  for (Task *t = g->members; t; t = t->older) {
    if (t->joining || !can_wait(&t->wait)) { leave(); return -1; }
  }
  g->draining = g->sealed = 1;
  int64_t count = 0;
  for (Task *t = g->members; t; t = t->older) {
    ++count;
    if (t->done) continue;
    // Dependencies may have changed during an earlier wait. Delay all
    // consumption until success so a rejected drain never loses results.
    if (!begin_wait(&t->wait)) {
      g->draining = 0;
      leave();
      return -1;
    }
    help_or_wait(t);
  }
  unpublish(&groups, &g->entry);
  while (g->members) {
    Task *t = g->members;
    g->members = t->older;
    unpublish(&tasks, &t->entry);
    retire_task(t);
  }
  if (tasks.count < INITIAL_BUCKETS / 2)
    atomic_store_explicit(&bulk_tasks, 0, memory_order_relaxed);
  leave();
  lp_free(g);
  return count;
}

int64_t larstd_cancel_requested(void) {
  // Inline calls are nested synchronously. An ancestor cannot finish or be
  // released while a child is polling its cancellation token.
  for (Task *t = running; t; t = t->parent)
    if (atomic_load_explicit(&t->requested, memory_order_acquire)) return 1;
  return 0;
}

static int64_t future_status(int64_t id, int64_t *result) {
  enter();
  Task *t = (Task *)*find_slot(&tasks, id);
  if (!t || t->joining || (t->group && t->group->draining) || lp_task_id() == id) {
    leave();
    return -1;
  }
  if (!result) {
    int ready = t->done;
    leave();
    return ready;
  }
  if (!begin_wait(&t->wait)) {
    leave();
    return -1;
  }
  t->joining = 1;
  help_or_wait(t);
  int skipped = t->skipped;
  if (!skipped) *result = t->result;
  unpublish(&tasks, &t->entry);
  if (t->group) {
    if (t->newer) t->newer->older = t->older;
    else t->group->members = t->older;
    if (t->older) t->older->newer = t->newer;
  }
  if (tasks.count == INITIAL_BUCKETS / 2)
    atomic_store_explicit(&bulk_tasks, 0, memory_order_relaxed);
  if (t->page) {
    retire_task(t);
    leave();
  } else {
    leave();
    lp_free(t);
  }
  return skipped ? -2 : 1;
}

int64_t larstd_await_task(int64_t id, int64_t *result) {
  return id < 0 ? future_status(id, result) : larstd_join(id, result);
}
