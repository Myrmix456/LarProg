#include "locks.h"
#include <string.h>

// The registry lock protects all fields. A logical mutex can remain held
// across LarProg calls without keeping the registry locked.
typedef struct {
  int64_t id, owner, value;
} Cell;
static Cell cells[CAPACITY];
static _Thread_local int64_t self;
#ifdef _WIN32
static CONDITION_VARIABLE changed = CONDITION_VARIABLE_INIT;
static int wait_change(void) {
  return SleepConditionVariableSRW(&changed, &registry, INFINITE, 0) != 0;
}
static void notify(void) { WakeAllConditionVariable(&changed); }
#else
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static int wait_change(void) {
  return pthread_cond_wait(&changed, &registry) == 0;
}
static void notify(void) { pthread_cond_broadcast(&changed); }
#endif

int64_t larstd_cell(int64_t value) {
  int64_t id = 0;
  enter();
  for (int i = 0; i < CAPACITY; i++) {
    if (cells[i].id)
      continue;
    id = next_id();
    cells[i] = (Cell){id, 0, value};
    break;
  }
  leave();
  return id;
}

enum { LOAD, STORE, ADD, LOCK, UNLOCK, CLOSE, TRY_LOCK };
static int operate(Cell *cell, int64_t id, int64_t op, int64_t value,
                   int64_t *out) {
  if (!self && !(self = next_id()))
    return 0;
  if (op == CLOSE) {
    if (cell->owner)
      return 0;
    cell->id = 0;
    return 1;
  }
  if (op == UNLOCK) {
    if (cell->owner != self)
      return 0;
    cell->owner = 0;
    notify();
    return 1;
  }
  if (op == TRY_LOCK && cell->owner)
    return 1;
  while (cell->owner && cell->owner != self) {
    if (!wait_change() || cell->id != id)
      return 0;
  }
  switch (op) {
  case TRY_LOCK:
  case LOCK:
    if (cell->owner)
      return 0;
    cell->owner = self;
    *out = 1;
    return 1;
  case STORE:
    cell->value = value;
    break;
  case ADD: {
    uint64_t bits = (uint64_t)cell->value + (uint64_t)value;
    memcpy(&cell->value, &bits, sizeof bits);
    break;
  }
  case LOAD:
    break;
  default:
    return 0;
  }
  *out = cell->value;
  return 1;
}

int64_t larstd_sync(int64_t id, int64_t op, int64_t value, int64_t *out) {
  if (id <= 0)
    return 0;
  enter();
  int ok = 0;
  for (int i = 0; i < CAPACITY; i++)
    if (cells[i].id == id) {
      ok = operate(&cells[i], id, op, value, out);
      break;
    }
  leave();
  return ok;
}
