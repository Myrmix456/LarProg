#ifdef __linux__
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <sched.h>
#endif
#ifndef _WIN32
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#else
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif
#include <stdint.h>
#include <stdio.h>
#include "../compiler/include/lp_paths.h"
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdatomic.h>

// Unlike the per-module registries, both pools charge the same process counter.
// The common platform object is present even in programs using just one pool.
static atomic_uint active_workers, thread_limit, compute_limit;

static unsigned configured(const char *name, unsigned maximum, unsigned fallback) {
  const char *s = getenv(name);
  if (!s || *s < '1' || *s > '9') return fallback;
  unsigned n = 0;
  while (*s) {
    if (*s < '0' || *s > '9') return fallback;
    n = n * 10 + (unsigned)(*s++ - '0');
    if (n > maximum) return fallback;
  }
  return n;
}

unsigned lp_compute_limit(void) {
  unsigned n = atomic_load(&compute_limit);
  if (n) return n;
  unsigned cpus = 0;
#ifdef _WIN32
  DWORD_PTR mask, system_mask;
  if (GetProcessAffinityMask(GetCurrentProcess(), &mask, &system_mask))
    for (; mask; mask &= mask - 1) ++cpus;
#elif defined(__linux__)
  cpu_set_t allowed;
  if (!sched_getaffinity(0, sizeof allowed, &allowed))
    cpus = (unsigned)CPU_COUNT(&allowed);
#endif
  // Existing blocking protocols may require four independent workers.
  unsigned automatic = cpus < 4 ? 4 : cpus > 32 ? 32 : cpus;
  unsigned cap = configured("LARPROG_WORKERS", 256, automatic);
  return atomic_compare_exchange_strong(&compute_limit, &n, cap) ? cap : n;
}

int64_t larstd_worker_limit(void) {
  unsigned n = atomic_load(&thread_limit);
  if (n) return n;
  unsigned cap = configured("LARPROG_MAX_THREADS", 260, lp_compute_limit() + 4);
  return atomic_compare_exchange_strong(&thread_limit, &n, cap) ? cap : n;
}

int64_t larstd_workers(void) { return atomic_load(&active_workers); }

static int claim_worker(unsigned reserve) {
  unsigned cap = (unsigned)larstd_worker_limit() - reserve;
  unsigned n = atomic_load(&active_workers);
  while (n < cap)
    if (atomic_compare_exchange_weak(&active_workers, &n, n + 1)) return 1;
  return 0;
}
int lp_worker_acquire(void) { return claim_worker(0); }
// Compute workers persist until process exit. Only reserve a slot until
// the first thread has successfully started, even if thread creation fails.
static atomic_uint compute_started;
void lp_compute_started(void) { atomic_store(&compute_started, 1); }
int lp_io_acquire(void) { return claim_worker(!atomic_load(&compute_started)); }
void lp_worker_release(void) { atomic_fetch_sub(&active_workers, 1); }

int64_t larstd_write(const char *path, const char *data, int64_t append_mode) {
  FILE *file = lp_fopen(path, append_mode ? "ab" : "wb");
  if (!file)
    return -1;
  size_t n = strlen(data);
  size_t written = fwrite(data, 1, n, file);
  return fclose(file) == 0 && written == n ? (int64_t)n : -1;
}
int64_t larstd_size(const char *path) {
  FILE *file = lp_fopen(path, "rb");
  if (!file)
    return -1;
#ifdef _WIN32
  int64_t n = _fseeki64(file, 0, SEEK_END) == 0 ? _ftelli64(file) : -1;
#else
  int64_t n = fseek(file, 0, SEEK_END) == 0 ? ftell(file) : -1;
#endif
  return fclose(file) == 0 ? n : -1;
}
int64_t larstd_has_env(const char *name) { return getenv(name) != NULL; }
int64_t larstd_monotonic_us(void) {
#ifdef _WIN32
  LARGE_INTEGER ticks, hz;
  if (!QueryPerformanceFrequency(&hz) || !QueryPerformanceCounter(&ticks))
    return -1;
  return ticks.QuadPart / hz.QuadPart * 1000000 +
         ticks.QuadPart % hz.QuadPart * 1000000 / hz.QuadPart;
#else
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
    return -1;
  return (int64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
#endif
}

int64_t larstd_now(void) { return (int64_t)time(NULL); }
