// File and HTTP operations run on a bounded worker pool. TCP leases are
// driven by readiness in poll/wait, without tying up a worker per socket.
#ifndef _WIN32
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <errno.h>
#include <time.h>
#else
#include <process.h>
#endif
#include "locks.h"
#include "aio.h"
#include "../compiler/include/utf8.h"
#include <stdlib.h>
#include "budget.h"
#include <string.h>

#include "http.h"
const char *lp_concat(const char *, const char *);
void lp_worker_begin(void);
void *lp_mark(void);
void lp_reset(void *);
int lp_io_acquire(void);
void lp_worker_release(void);

enum { READ_FILE, WRITE_FILE, APPEND_FILE, HTTP_REQUEST, RECEIVE };
enum { EMPTY, QUEUED, ACTIVE, LISTENING, POLLING, READY, DISCARDED };
enum { WORKERS = 4, MAX_BYTES = 4 * 1024 * 1024 };

typedef struct Job {
  struct Job *next, *prev, *chain;
  int64_t id, code;
  int kind, state;
  char *path, *input, *output, *method, *mime;
  void *reader;
} Job;
// Entries never move while a worker holds a pointer. The bucket count
// only affects lookup cost. Each submission gets a fresh generation.
enum { BUCKETS = 1024 };
static Job *jobs[BUCKETS], *head, *tail;
// All counts include work submitted before a newly started worker takes
// the registry lock. Active cancellations stay busy until perform returns.
static size_t queued;
static int started, busy, helpers, worker_limit, stopping, registered;
static _Thread_local int executing_io;

static void dequeue(Job *job) {
  --queued;
  if (job->prev) job->prev->next = job->next;
  else head = job->next;
  if (job->next) job->next->prev = job->prev;
  else tail = job->prev;
  job->prev = job->next = NULL;
}
#ifdef _WIN32
static HANDLE workers[WORKERS];
static CONDITION_VARIABLE changed = CONDITION_VARIABLE_INIT;
static CONDITION_VARIABLE work_ready = CONDITION_VARIABLE_INIT;
static void signal_work(void) { WakeConditionVariable(&work_ready); }
static void wake_workers(void) { WakeAllConditionVariable(&work_ready); }
static int wait_work(void) { return SleepConditionVariableSRW(&work_ready, &registry, INFINITE, 0); }
static void notify(void) { WakeAllConditionVariable(&changed); }
static int64_t clock_ms(void) { return (int64_t)GetTickCount64(); }
static int wait_change(int ms) {
  return SleepConditionVariableSRW(&changed, &registry, ms < 0 ? INFINITE : (DWORD)ms, 0)
      || GetLastError() == ERROR_TIMEOUT;
}
#else
static pthread_t workers[WORKERS];
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static pthread_cond_t work_ready = PTHREAD_COND_INITIALIZER;
static void signal_work(void) { pthread_cond_signal(&work_ready); }
static void wake_workers(void) { pthread_cond_broadcast(&work_ready); }
static int wait_work(void) { return !pthread_cond_wait(&work_ready, &registry); }
static void notify(void) { pthread_cond_broadcast(&changed); }
static int64_t clock_ms(void) {
  struct timespec now;
  clock_gettime(CLOCK_MONOTONIC, &now);
  return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}
static int wait_change(int ms) {
  if (ms < 0)
    return !pthread_cond_wait(&changed, &registry);
  struct timespec until;
  clock_gettime(CLOCK_REALTIME, &until);
  until.tv_sec += ms / 1000;
  until.tv_nsec += (ms % 1000) * 1000000L;
  until.tv_sec += until.tv_nsec / 1000000000L;
  until.tv_nsec %= 1000000000L;
  int err = pthread_cond_timedwait(&changed, &registry, &until);
  return !err || err == ETIMEDOUT;
}
#endif

static char *copy_text(const char *s) {
  size_t size = strlen(s) + 1;
  char *p = lp_malloc(size);
  if (p)
    memcpy(p, s, size);
  return p;
}

static int64_t read_text(FILE *f, char **output) {
  size_t size = 0, cap = 4096;
  char *buf = NULL;
  for (;;) {
    char *next = lp_realloc(buf, cap + 1);
    if (!next) {
      lp_free(buf);
      return -3;
    }
    buf = next;
    size += fread(buf + size, 1, cap - size, f);
    if (size < cap)
      break;
    if (cap == MAX_BYTES) {
      if (fgetc(f) != EOF) {
        lp_free(buf);
        return -4;
      }
      break;
    }
    cap *= 2;
  }
  if (ferror(f) || !feof(f)) {
    lp_free(buf);
    return -3;
  }
  buf[size] = 0;
  const char *p = buf;
  while (p < buf + size) {
    if (!*p || decode_utf8(&p) < 0) {
      lp_free(buf);
      return -5;
    }
  }
  *output = buf;
  return (int64_t)size;
}

static int64_t perform(Job *job) {
  if (job->kind == HTTP_REQUEST) {
    int64_t status;
    const char *body = lp_http_request(job->method, job->path, job->input, job->mime, &status);
    if (status < 100)
      return status == -3 ? -4 : status == -4 ? -5 : -6;
    job->output = copy_text(body);
    return job->output ? status : -3;
  }
  FILE *file = lp_open_file(job->path, job->kind);
  if (!file)
    return -3;
  int64_t code;
  if (job->kind == READ_FILE)
    code = read_text(file, &job->output);
  else {
    size_t n = strlen(job->input);
    code = fwrite(job->input, 1, n, file) == n ? (int64_t)n : -3;
  }
  return fclose(file) ? -3 : code;
}

// The registry owns jobs and their copies. An active worker exclusively
// owns the buffers until it publishes completion under the registry lock.
static void recycle(Job *job) {
  lp_free(job->path);
  lp_free(job->input);
  lp_free(job->output);
  lp_free(job->method);
  lp_free(job->mime);
  if (job->reader)
    lp_net_release_reader(job->reader);
  if (job->id) {
    if (job->state == QUEUED) dequeue(job);
    Job **link = &jobs[job->id % BUCKETS];
    while (*link != job) link = &(*link)->chain;
    *link = job->chain;
    lp_free(job);
  }
}

// Claim under the registry lock. The entry stays live during perform, even
// if a concurrent cancellation discards it. A caller helping its own job
// must preserve the strings and captured values of the surrounding task.
static void execute_io(Job *job, int helping) {
  dequeue(job);
  if (helping) ++helpers;
  else ++busy;
  job->state = ACTIVE;
  leave();
  executing_io = 1;
  void *mark = lp_mark();
  int64_t result = perform(job);
  lp_reset(mark);
  executing_io = 0;
  lp_free(job->path);
  lp_free(job->input);
  job->path = job->input = NULL;
  enter();
  if (helping) --helpers;
  else --busy;
  if (job->state == DISCARDED)
    recycle(job);
  else {
    job->code = result;
    job->state = READY;
  }
  notify();
}

#ifdef _WIN32
static unsigned __stdcall worker(void *unused)
#else
static void *worker(void *unused)
#endif
{
  (void)unused;
  lp_worker_begin();
  enter();
  for (;;) {
    Job *job = head;
    if (!job) {
      if (stopping || !wait_work())
        break;
      continue;
    }
    execute_io(job, 0);
  }
  leave();
  lp_worker_release();
  return 0;
}

static void shutdown_pool(void) {
  // A fatal allocation failure in perform may itself call exit(). Never
  // try to join that same worker or wait for our own in-flight operation.
  if (executing_io) return;
  enter();
  stopping = 1;
  wake_workers();
  notify();
  // A hard shared limit may have prevented every I/O thread from starting.
  // Finish accepted writes even if their handles were never collected.
  while (helpers || (!started && head)) {
    if (!started && head && helpers < worker_limit) execute_io(head, 1);
    else if (!wait_change(-1)) break;
  }
  leave();
  for (int i = 0; i < started; ++i) {
#ifdef _WIN32
    WaitForSingleObject(workers[i], INFINITE);
    CloseHandle(workers[i]);
#else
    pthread_join(workers[i], NULL);
#endif
  }
  enter();
  for (int i = 0; i < BUCKETS; ++i) {
    Job *next;
    for (Job *job = jobs[i]; job; job = next) {
      next = job->chain;
      if (job->state == READY || job->state == LISTENING) recycle(job);
    }
  }
  leave();
}

// If no worker can be reserved, an unbounded waiter can run its own
// operation. A genuine OS thread creation failure retains the old error.
static int ensure_worker(void) {
  if (!worker_limit) {
    const char *value = getenv("LARPROG_IO_WORKERS");
    worker_limit = value && value[0] >= '1' && value[0] <= '0' + WORKERS && !value[1]
                     ? value[0] - '0' : WORKERS;
  }
  if (started + helpers < worker_limit && queued >= (size_t)(started - busy)) {
    if (!lp_io_acquire()) return 1;
#ifdef _WIN32
    workers[started] = (HANDLE)_beginthreadex(NULL, 0, worker, NULL, 0, NULL);
    if (!workers[started]) {
#else
    if (pthread_create(&workers[started], NULL, worker, NULL)) {
#endif
      lp_worker_release();
      return started != 0;
    }
    ++started;
  }
  return 1;
}

int64_t larstd_aio_workers(void) {
  enter();
  int count = started;
  leave();
  return count;
}

static Job *lookup(int64_t id) {
  if (id <= 0)
    return NULL;
  for (Job *job = jobs[id % BUCKETS]; job; job = job->chain)
    if (job->id == id && job->state != DISCARDED) return job;
  return NULL;
}

static int64_t submit(int64_t kind, const char *path, const char *input, int64_t socket_id,
                      const char *method, const char *mime) {
  if (kind < READ_FILE || kind > RECEIVE)
    return 0;
  Job job = {.kind = (int)kind, .state = QUEUED};
  if (kind == RECEIVE) {
    job.reader = lp_net_reader(socket_id);
    if (!job.reader)
      return 0;
    job.state = LISTENING;
  } else {
    if (kind == HTTP_REQUEST) {
      int error = lp_http_validate(method, input, mime);
      if (error)
        return error;
      job.method = copy_text(method);
      job.mime = copy_text(mime);
      if (!job.method || !job.mime) {
        recycle(&job);
        return 0;
      }
    }
    job.path = copy_text(path);
    job.input = copy_text(input);
    if (!job.path || !job.input) {
      recycle(&job);
      return 0;
    }
  }

  Job *live = lp_malloc(sizeof *live);
  if (!live) { recycle(&job); return 0; }
  enter();
  if (!registered && !stopping)
    registered = atexit(shutdown_pool) == 0;
  if (registered && !stopping && serial < INT64_MAX &&
      (kind == RECEIVE || ensure_worker())) {
    job.id = next_id();
    *live = job;
    size_t index = job.id % BUCKETS;
    live->chain = jobs[index];
    jobs[index] = live;
    if (kind != RECEIVE) {
      live->prev = tail;
      if (tail) tail->next = live;
      else head = live;
      tail = live;
      ++queued;
      if (started > busy) signal_work();
    }
  }
  leave();
  if (!job.id) {
    lp_free(live);
    recycle(&job);
  }
  return job.id;
}

int64_t larstd_aio_submit(int64_t kind, const char *path, const char *input, int64_t socket_id) {
  return submit(kind, path, input, socket_id, "GET", "");
}

int64_t larstd_aio_request(const char *method, const char *url, const char *data, const char *mime) {
  return submit(HTTP_REQUEST, url, data, 0, method, mime);
}

int64_t larstd_aio_cancel(int64_t id) {
  enter();
  Job *job = lookup(id);
  int found = job != NULL;
  if (job) {
    if (job->state == ACTIVE || job->state == POLLING)
      job->state = DISCARDED;
    else
      recycle(job);
    notify();
  }
  leave();
  return found;
}

// Only a poller may touch a leased socket. A second waiter sleeps until
// that poller publishes a byte or returns the lease to LISTENING.
int64_t larstd_aio_wait(int64_t id, int64_t timeout_ms) {
  if (timeout_ms < -1 || timeout_ms > INT32_MAX)
    return -1;
  int64_t end = clock_ms() + timeout_ms;
  int64_t result = -1;
  int first = 1;
  enter();
  for (;;) {
    Job *job = lookup(id);
    if (!job)
      break;
    if (job->state == READY) {
      result = 1;
      break;
    }
    int64_t remaining = timeout_ms < 0 ? -1 : end - clock_ms();
    if (timeout_ms >= 0 && remaining <= 0) {
      if (!first || job->state != LISTENING) {
        result = 0;
        break;
      }
      remaining = 0;
    }
    first = 0;
    if (job->state == QUEUED && !started && timeout_ms < 0 && !stopping &&
        helpers < worker_limit) {
      // No blocking operation may run from poll or a bounded wait. After
      // execution look up the handle again: cancellation may have freed it.
      execute_io(job, 1);
    } else if (job->state == LISTENING) {
      job->state = POLLING;
      leave();
      // Limit cancellation latency when another thread is in await().
      int ms = remaining < 0 || remaining > 50 ? 50 : (int)remaining;
      int code = lp_net_poll_byte(job->reader, ms);
      enter();
      if (job->state == DISCARDED) {
        recycle(job);
        notify();
        break;
      }
      if (code == -3)
        job->state = LISTENING;
      else {
        lp_net_release_reader(job->reader);
        job->reader = NULL;
        job->code = code;
        job->state = READY;
      }
      notify();
    } else if (!wait_change((int)remaining))
      break;
  }
  leave();
  return result;
}

const char *lp_aio_take(int64_t id, int64_t *code) {
  *code = -7;
  enter();
  Job *job = lookup(id);
  char *data = NULL;
  if (job && job->state == READY) {
    *code = job->code;
    data = job->output;
    job->output = NULL;
    recycle(job);
    notify();
  }
  leave();
  const char *result = data && *code >= 0 ? lp_concat(data, "") : "";
  lp_free(data);
  return result;
}
