#include "locks.h"
#include <stdatomic.h>
#ifdef _WIN32
#include <process.h>
#endif
void lp_worker_begin(void);
void lp_reset(void *);
typedef struct {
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
int64_t larstd_ready(int64_t id) {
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
  if (id <= 0)
    return 0;
  Job *job = jobs + id % CAPACITY;
  enter();
  if (job->id != id || job->busy || current == job) {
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
  if (ok) {
    *result = job->result;
    recycle(job);
  }
  job->busy = 0;
  leave();
  return ok;
}
