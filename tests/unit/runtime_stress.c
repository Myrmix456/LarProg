// Build the real hosted runtime with a race detector. No mock scheduler.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "../../std/budget.h"

int64_t larstd_spawn(int64_t, int64_t);
int64_t larstd_join(int64_t, int64_t *);
int64_t larstd_group(void);
int64_t larstd_finish_group(int64_t);
int64_t larstd_fork_in(int64_t, int64_t, int64_t);
int64_t larstd_cancel_task(int64_t);
int64_t larstd_reschedule(int64_t);
int64_t larstd_await_task(int64_t, int64_t *);
int64_t larstd_channel(int64_t);
int64_t larstd_exchange(int64_t, int64_t, int64_t, int64_t *);
int64_t larstd_workers(void);
int64_t larstd_worker_limit(void);

#define CHECK(expr) do { if (!(expr)) { \
  fprintf(stderr, "line %d: %s\n", __LINE__, #expr); abort(); \
} } while (0)
#define FN(fn) ((int64_t)(uintptr_t)(fn))
enum { CLIENTS = 4, TASKS = 1024, ROUNDS = 4 };

static int64_t step(int64_t n) {
  if (n < 0) return -n;
  CHECK(n > 0 && larstd_reschedule(-n));
  return 0; // Must never be observed as a completed result.
}

static int64_t receive(int64_t channel) {
  int64_t value;
  return larstd_exchange(channel, 1, 0, &value);
}

static int64_t submit(int64_t client) {
  int64_t jobs[TASKS];
  for (int round = 0; round < ROUNDS; ++round) {
    int64_t group = larstd_group();
    CHECK(group < 0);
    int64_t base = 1 + (client * ROUNDS + round) * TASKS;
    for (int i = 0; i < TASKS; ++i) {
      jobs[i] = larstd_fork_in(FN(step), base + i, group);
      CHECK(jobs[i] < 0);
      if (i % 3 == 0) CHECK(larstd_cancel_task(jobs[i]) >= 0);
    }
    for (int i = 0; i < TASKS; i += 2) {
      int64_t value = 0;
      int64_t status = larstd_await_task(jobs[i], &value);
      CHECK((status == 1 && value == base + i) || (status == -2 && i % 3 == 0));
      CHECK(larstd_cancel_task(jobs[i]) == -1);
    }
    CHECK(larstd_finish_group(group) == TASKS / 2);
    CHECK(larstd_workers() <= larstd_worker_limit());
    // Close may overlap dispatch, entry to a wait or its wakeup.
    int64_t ch = larstd_channel(1), out;
    CHECK(ch > 0);
    group = larstd_group();
    CHECK(group < 0);
    for (int i = 0; i < 16; ++i) {
      jobs[i] = larstd_fork_in(FN(receive), ch, group);
      CHECK(jobs[i] < 0);
    }
    CHECK(larstd_exchange(ch, 4, 0, &out) == 1);
    for (int i = 0; i < 16; ++i)
      CHECK(larstd_await_task(jobs[i], &out) == 1 && out == 0);
    CHECK(larstd_finish_group(group) == 0);
    CHECK(larstd_exchange(ch, 5, 0, &out) == 1);
  }
  return client;
}

int main(void) {
  int64_t clients[CLIENTS], result;
  for (int i = 0; i < CLIENTS; ++i) {
    clients[i] = larstd_spawn(FN(submit), i);
    CHECK(clients[i] > 0);
  }
  for (int i = 0; i < CLIENTS; ++i)
    CHECK(larstd_join(clients[i], &result) && result == i);
  CHECK(larstd_memory_used() == 0);
  CHECK(!larstd_memory_limit() || larstd_memory_peak() <= larstd_memory_limit());
  return 0;
}
