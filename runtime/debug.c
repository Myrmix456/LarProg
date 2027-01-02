// Instrumentation is linked only by "larc debug" and "larc coverage".
// A single console belongs to the main thread. Worker hooks are no-ops.
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include "../std/budget.h"
#include <string.h>

static _Thread_local int mode;
static int stepping = 1;
static int64_t stop_at;
static size_t capacity;
static uint64_t *visits;

static void report(void) {
  for (size_t line = 1; line < capacity; ++line)
    if (visits[line])
      fprintf(stderr, "larc-coverage %zu %" PRIu64 "\n", line, visits[line]);
  lp_free(visits);
}

void lp_debug_start(int64_t requested) {
  mode = (int)requested;
  if (mode == 2 && atexit(report)) exit(2);
}

void lp_debug_line(int64_t line) {
  if (!mode || line <= 0) return;
  if (mode == 2) {
    if ((uint64_t)line >= capacity) {
      size_t n = (size_t)line + 64;
      uint64_t *p = lp_realloc(visits, n * sizeof *visits);
      if (!p) exit(2);
      memset(p + capacity, 0, (n - capacity) * sizeof *p);
      visits = p;
      capacity = n;
    }
    visits[line]++;
    return;
  }
  if (!stepping && stop_at != line) return;
  fprintf(stderr, "larc-debug line %" PRId64 "\n", line);
  for (;;) {
    char cmd[128];
    fputs("(larc) ", stderr);
    fflush(stderr);
    if (!fgets(cmd, sizeof cmd, stdin)) {
      mode = 0;
      return;
    }
    cmd[strcspn(cmd, "\r\n")] = 0;
    if (!strcmp(cmd, "quit") || !strcmp(cmd, "q")) exit(0);
    if (!strcmp(cmd, "step") || !strcmp(cmd, "s")) { stepping = 1; return; }
    if (!strcmp(cmd, "continue") || !strcmp(cmd, "c")) { stepping = 0; return; }
    if (!strcmp(cmd, "clear")) { stop_at = 0; continue; }
    int64_t next;
    if (sscanf(cmd, "break %" SCNd64, &next) == 1 && next > 0) {
      stop_at = next;
      continue;
    }
    fputs("step | break LINE | clear | continue | quit\n", stderr);
  }
}
