#ifndef LARSTD_LOCKS_H
#define LARSTD_LOCKS_H
#include <stdint.h>
#ifdef _WIN32
#include <windows.h>
static SRWLOCK registry = SRWLOCK_INIT;
static void enter(void) { AcquireSRWLockExclusive(&registry); }
static void leave(void) { ReleaseSRWLockExclusive(&registry); }
#else
#include <pthread.h>
static pthread_mutex_t registry = PTHREAD_MUTEX_INITIALIZER;
static void enter(void) { pthread_mutex_lock(&registry); }
static void leave(void) { pthread_mutex_unlock(&registry); }
#endif

// Each translation unit owns a registry. Never recycle a live or stale ID.
enum { CAPACITY = 256 };
static int64_t serial;
static int64_t next_id(void) { return serial == INT64_MAX ? 0 : ++serial; }
#endif
