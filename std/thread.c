#include "locks.h"
#include <stdatomic.h>
#include <stdlib.h>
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
typedef struct Group Group;
typedef struct Queue {
  struct Task *first, *last;
} Queue;
typedef struct Task {
  WaitNode wait;
  struct Task *next, *prev, *chain, *parent;
  Group *group;
  struct Task *older, *newer;
  int64_t id, argument, result;
  int64_t (*fn)(int64_t);
  Queue *queue;
  int done, joining, skipped;
  atomic_int requested;
} Task;
static _Thread_local Task *running;
enum { POOL = 4, TASK_BUCKETS = 1024 };
static Task *tasks[TASK_BUCKETS];
// The last deque accepts external submissions in FIFO order. Each worker
// owns the tail of its own deque. Thieves take from the opposite end.
// All queue pointers are protected by the same lock as the handle table.
static Queue queues[POOL + 1];
static _Thread_local Queue *local_queue;
// Group membership and the task registry share one lock. A completed
// task remains a member until an individual join or the final drain.
struct Group {
  int64_t id;
  int sealed, draining;
  Task *members;
  Group *next;
};
static Group *groups[TASK_BUCKETS];
// Registry lock protects all pool accounting. Newly started workers count as
// available before they enter the scheduler. Inline calls borrow their caller.
static unsigned workers, busy, worker_limit;
static size_t queued;
void *lp_mark(void);
int64_t lp_task_id(void);
void lp_set_task_id(int64_t id);

#ifdef _WIN32
static CONDITION_VARIABLE changed = CONDITION_VARIABLE_INIT;
static CONDITION_VARIABLE work_ready = CONDITION_VARIABLE_INIT;
static void wake(void) { WakeAllConditionVariable(&changed); }
static void wait_task(void) { SleepConditionVariableSRW(&changed, &registry, INFINITE, 0); }
static void signal_work(void) { WakeConditionVariable(&work_ready); }
static void wait_work(void) { SleepConditionVariableSRW(&work_ready, &registry, INFINITE, 0); }
#else
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static pthread_cond_t work_ready = PTHREAD_COND_INITIALIZER;
static void wake(void) { pthread_cond_broadcast(&changed); }
static void wait_task(void) { pthread_cond_wait(&changed, &registry); }
static void signal_work(void) { pthread_cond_signal(&work_ready); }
static void wait_work(void) { pthread_cond_wait(&work_ready, &registry); }
#endif

static void execute_task(Task *t, int inherit) {
  void *mark = lp_mark();
  int64_t outer = lp_task_id();
  WaitNode *outer_caller = caller;
  caller = &t->wait;
  Task *outer_task = running;
  t->parent = inherit ? outer_task : NULL;
  running = t;
  lp_set_task_id(t->id);
  t->result = t->fn(t->argument);
  lp_set_task_id(outer);
  running = outer_task;
  lp_reset(mark);
  enter();
  caller = outer_caller;
  end_wait();
  if (!outer_task) --busy;
  t->done = 1;
  wake();
  leave();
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

// Prefer depth-first execution for locality. Periodically take the oldest
// job from a rotating queue, including our own, to bound starvation under
// continuous local submission. An idle worker scans every queue before sleep.
static Task *take_work(unsigned *cursor, unsigned *burst) {
  if (local_queue->last && *burst < 8) {
    ++*burst;
    return local_queue->last;
  }
  *burst = 0;
  for (unsigned n = 0; n <= POOL; ++n) {
    Queue *q = &queues[*cursor];
    *cursor = (*cursor + 1) % (POOL + 1);
    if (q->first) return q->first;
  }
  return NULL;
}

#ifdef _WIN32
static unsigned __stdcall schedule_loop(void *owner)
#else
static void *schedule_loop(void *owner)
#endif
{
  local_queue = owner;
  unsigned cursor = (unsigned)(local_queue - queues) + 1, burst = 0;
  lp_worker_begin();
  for (;;) {
    enter();
    Task *t;
    while (!(t = take_work(&cursor, &burst))) wait_work();
    unlink_task(t);
    ++busy;
    leave();
    execute_task(t, 0);
  }
  return 0;
}

// Grow by at most one thread per submission. Count queued work as well as
// occupied workers, since several submissions can precede the first dequeue.
static int ensure_worker(void) {
  if (!worker_limit) {
    const char *value = getenv("LARPROG_WORKERS");
    worker_limit = value && value[0] >= '1' && value[0] <= '0' + POOL && !value[1]
                     ? (unsigned)(value[0] - '0') : POOL;
  }
  if (workers < worker_limit && queued >= workers - busy) {
#ifdef _WIN32
    HANDLE h = (HANDLE)_beginthreadex(NULL, 0, schedule_loop, &queues[workers], 0, NULL);
    if (!h) return workers != 0;
    CloseHandle(h);
#else
    pthread_t thread;
    if (pthread_create(&thread, NULL, schedule_loop, &queues[workers])) return workers != 0;
    pthread_detach(thread);
#endif
    ++workers;
  }
  return workers != 0;
}

static Task **task_slot(int64_t id) {
  Task **slot = &tasks[(uint64_t)id % TASK_BUCKETS];
  while (*slot && (*slot)->id != id) slot = &(*slot)->chain;
  return slot;
}

static Group **group_slot(int64_t id) {
  Group **slot = &groups[(uint64_t)id % TASK_BUCKETS];
  while (*slot && (*slot)->id != id) slot = &(*slot)->next;
  return slot;
}

int64_t larstd_group(void) {
  Group *g = calloc(1, sizeof *g);
  if (!g) return 0;
  enter();
  int64_t id = -next_id();
  if (id) {
    g->id = id;
    *group_slot(id) = g;
  }
  leave();
  if (!id) free(g);
  return id;
}

static int64_t schedule(int64_t fn, int64_t argument, int64_t group, int forked) {
  Task *t = calloc(1, sizeof *t);
  if (!t) return 0;
  atomic_init(&t->requested, 0);
  t->fn = (int64_t (*)(int64_t))(uintptr_t)fn;
  t->argument = argument;
  enter();
  Group *g = group ? *group_slot(group) : NULL;
  int64_t id = group && (!g || g->sealed) ? 0 : -next_id();
  if (!id || ((!running || forked) && !ensure_worker())) {
    leave();
    free(t);
    return 0;
  }
  t->id = id;
  *task_slot(id) = t;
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
    leave();
    execute_task(t, 1);
  } else {
    enqueue(local_queue ? local_queue : &queues[POOL], t);
    // Completion waiters cannot make progress until a task finishes. Wake
    // just one idle worker instead of broadcasting to the entire registry.
    if (workers > busy) signal_work();
    leave();
  }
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
    t->skipped = t->done = 1;
  }
  return 1;
}

int64_t larstd_cancel_task(int64_t id) {
  if (id >= 0) return -1;
  enter();
  Task *t = *task_slot(id);
  int status = t ? request_cancel(t) : -1;
  if (status == 1 && t->skipped) wake();
  leave();
  return status;
}

int64_t larstd_cancel_group(int64_t id) {
  enter();
  Group *g = *group_slot(id);
  if (!g) { leave(); return -1; }
  g->sealed = 1;
  int64_t count = 0;
  for (Task *t = g->members; t; t = t->older) count += request_cancel(t);
  if (count) wake();
  leave();
  return count;
}

int64_t larstd_finish_group(int64_t id) {
  enter();
  Group *g = *group_slot(id);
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
    if (running && t->queue) {
      // Help a queued member without inheriting an unrelated waiter's
      // cancellation token. The draining claim keeps every member alive.
      unlink_task(t);
      leave();
      execute_task(t, 0);
      enter();
    } else {
      while (!t->done) wait_task();
      end_wait();
    }
  }
  *group_slot(id) = g->next;
  for (Task *t = g->members; t; t = t->older) *task_slot(t->id) = t->chain;
  leave();
  while (g->members) {
    Task *t = g->members;
    g->members = t->older;
    free(t);
  }
  free(g);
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
  Task *t = *task_slot(id);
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
  if (running && t->queue) {
    // All workers may be awaiting a fork. The join claim pins this task
    // while we run it, without inheriting the waiter's cancellation token.
    unlink_task(t);
    leave();
    execute_task(t, 0);
    enter();
  }
  while (!t->done) wait_task();
  end_wait();
  int skipped = t->skipped;
  if (!skipped) *result = t->result;
  *task_slot(id) = t->chain;
  if (t->group) {
    if (t->newer) t->newer->older = t->older;
    else t->group->members = t->older;
    if (t->older) t->older->newer = t->newer;
  }
  leave();
  free(t);
  return skipped ? -2 : 1;
}

int64_t larstd_await_task(int64_t id, int64_t *result) {
  return id < 0 ? future_status(id, result) : larstd_join(id, result);
}
