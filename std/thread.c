#include "locks.h"
#ifdef _WIN32
#include <process.h>
#endif
void lp_worker_begin(void);
void lp_reset(void *);
typedef struct {
  int64_t id, argument, result;
  int joining;
  int64_t (*worker)(int64_t);
#ifdef _WIN32
  HANDLE handle;
#else
  pthread_t handle;
#endif
} Job;
static Job jobs[CAPACITY];
static _Thread_local Job *current;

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
  return 0;
}

int64_t larstd_spawn(int64_t fn, int64_t argument) {
  enter();
  int64_t id = 0;
  for (int i = 0; i < CAPACITY; ++i) {
    Job *job = jobs + i;
    if (job->id)
      continue;
    if (!(job->id = next_id()))
      break;
    job->argument = argument;
    job->worker = (int64_t (*)(int64_t))(uintptr_t)fn;
#ifdef _WIN32
    job->handle = (HANDLE)_beginthreadex(NULL, 0, run_job, job, 0, NULL);
    if (!job->handle)
#else
    if (pthread_create(&job->handle, NULL, run_job, job))
#endif
      job->id = 0;
    id = job->id;
    break;
  }
  leave();
  return id;
}

int64_t larstd_join(int64_t id, int64_t *result) {
  enter();
  Job *job = NULL;
  for (int i = 0; i < CAPACITY; ++i)
    if (id > 0 && jobs[i].id == id && !jobs[i].joining && current != &jobs[i]) {
      job = &jobs[i];
      job->joining = 1;
      break;
    }
  leave();
  if (!job)
    return 0;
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
    job->id = 0;
  }
  job->joining = 0;
  leave();
  return ok;
}
