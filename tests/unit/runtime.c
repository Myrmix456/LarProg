#include <stdint.h>
#include <string.h>
#include "../../std/budget.h"
int lp_test_budget(int64_t limit);
void *lp_mark(void);
void lp_reset(void *);
void lp_set_args(int, char **);
int64_t larstd_arg_count(void);
const char *lp_arg(int64_t, int64_t *);
const char *lp_concat(const char *, const char *);
const char *lp_sub(const char *, int64_t, int64_t);
int64_t lp_chars(const char *);
int64_t lp_code(const char *, int64_t);
void *lp_buffer(int64_t, int64_t, const void *);
void *lp_local_buffer(void **, int64_t, int64_t, const void *);
void lp_local_release(void **, void *);
void *lp_heap(int64_t);
void *lp_arena(int64_t);
void *lp_alloc(void *, int64_t);
void *lp_pool(int64_t);
void *lp_claim(void *, int64_t, int64_t);
void *lp_arena_typed(int64_t, int64_t);
void *lp_alloc_typed(void *, int64_t, const void *);
void *lp_pool_typed(int64_t, int64_t);
void *lp_claim_typed(void *, int64_t, int64_t, const void *);
void *lp_map(void *);
void lp_return(void *, void *, int64_t);
void *lp_flex_new(int64_t);
void *lp_flex_strided(int64_t, int64_t);
void lp_flex_set(void *, int64_t, int64_t);
int64_t lp_flex_get(const void *, int64_t);
unsigned lp_flex_capacity(const void *, int64_t);
void lp_flex_free(void *);

static int budget(void) {
  if (!lp_test_budget(0) || larstd_memory_limit()) return 50;
  unsigned char *p = lp_calloc(4, 17);
  if (!p || p[0] || p[67]) return 51;
  int64_t charged = larstd_memory_used();
  if (charged <= 68 || charged != larstd_memory_peak()) return 52;
  if (lp_test_budget(1)) return 53;
  lp_free(p);
  lp_free(NULL);
  if (larstd_memory_used() || larstd_memory_peak() != charged) return 54;
  if (!lp_test_budget(charged) || lp_malloc(69) || larstd_memory_used()) return 55;
  p = lp_realloc(NULL, 68);
  if (!p || larstd_memory_used() != charged || !larstd_memory_pressure()) return 56;
  p[0] = 17;
  p[67] = 42;
  if (lp_realloc(p, 69) || lp_malloc(1)) return 57;
  if (p[0] != 17 || p[67] != 42 || larstd_memory_peak() != charged) return 58;
  if (lp_realloc(p, 0) || larstd_memory_used()) return 59;
  if (!lp_test_budget(2 * charged + 1)) return 60;
  p = lp_malloc(68);
  if (!p) return 61;
  p[67] = 91;
  if (lp_realloc(p, 70) || larstd_memory_used() != charged) return 62;
  p = lp_realloc(p, 69);
  if (!p || p[67] != 91 || larstd_memory_used() != charged + 1 ||
      larstd_memory_peak() != 2 * charged + 1) return 63;
  lp_free(p);
  if (!lp_test_budget(0) || lp_calloc(SIZE_MAX, 2) ||
      lp_malloc(SIZE_MAX) || larstd_memory_used() || larstd_memory_peak()) return 64;

  // Cache is optional. Release it under pressure, then allocate exactly
  // the requested size while the caller still owns a much larger buffer.
  if (!lp_test_budget(4608)) return 65;
  void *slots[2] = {NULL, NULL};
  void *page = lp_local_buffer(slots, 1, 8, NULL);
  if (slots[0] != page || !larstd_memory_pressure()) return 66;
  lp_local_release(slots, page);
  if (slots[0] || slots[1] || larstd_memory_used()) return 67;
  void *held = lp_malloc(4100);
  if (!held) return 68;
  void *tiny = lp_local_buffer(slots, 1, 8, NULL);
  if (slots[0] || !tiny) return 69;
  lp_local_release(slots, tiny);
  lp_free(held);
  if (!lp_test_budget(0)) return 70;

  // Measure the actual dense allocation, then force a failed, optional
  // tile demotion. Existing elements and the current write must survive.
  void *owner = lp_flex_new(65536);
  for (int i = 0; i < 128; ++i) lp_flex_set(owner, i, i + 1);
  int64_t peak = larstd_memory_peak();
  int64_t dense = larstd_memory_used();
  lp_flex_free(owner);
  if (!lp_test_budget(peak)) return 71;
  owner = lp_flex_new(65536);
  for (int i = 0; i < 128; ++i) lp_flex_set(owner, i, i + 1);
  held = lp_malloc((size_t)(peak - dense - (charged - 68)));
  if (!held || larstd_memory_used() != peak) return 72;
  for (int i = 0; i < 80; ++i) lp_flex_set(owner, i, 0);
  if (lp_flex_capacity(owner, 0) != 256 || lp_flex_get(owner, 79) ||
      lp_flex_get(owner, 80) != 81) return 73;
  lp_free(held);
  lp_flex_set(owner, 80, 0);
  if (lp_flex_capacity(owner, 0) != 64 || lp_flex_get(owner, 81) != 82) return 74;
  lp_flex_free(owner);
  if (!lp_test_budget(peak)) return 75;
  owner = lp_flex_new(65536);
  int64_t empty = larstd_memory_used();
  for (int i = 0; i < 128; ++i) lp_flex_set(owner, i, i + 1);
  held = lp_malloc((size_t)(peak - dense - (charged - 68)));
  if (!held) return 77;
  for (int i = 0; i < 128; ++i) lp_flex_set(owner, i, 0);
  lp_free(held);
  if (lp_flex_capacity(owner, 0) || larstd_memory_used() != empty) return 78;
  lp_flex_free(owner);

  // The packed tile already holds element 128. Deny only its optional
  // promotion, then permit a noncontiguous insertion that requires growth.
  owner = lp_flex_new(65536);
  for (int i = 0; i < 127; ++i) lp_flex_set(owner, i, i + 1);
  held = lp_malloc(1);
  if (!held) return 79;
  lp_flex_set(owner, 127, 128);
  if (lp_flex_capacity(owner, 0) != 128 || lp_flex_get(owner, 127) != 128) return 80;
  lp_free(held);
  lp_flex_set(owner, 222, 42);
  if (lp_flex_get(owner, 222) != 42 || lp_flex_get(owner, 128) ||
      lp_flex_get(owner, 127) != 128) return 81;
  lp_flex_free(owner);
  return lp_test_budget(0) ? 0 : 82;
}

static int adaptive_storage(void) {
  lp_flex_free(NULL);
  for (int step = 1; step <= 3; ++step) {
    void *buf = lp_flex_strided(4096, step);
    if (lp_flex_capacity(buf, 0) != (step <= 2 ? 256u : 0u)) return 39;
    lp_flex_set(buf, 4095, 42);
    if (lp_flex_get(buf, 4095) != 42) return 40;
    lp_flex_free(buf);
  }
  lp_flex_free(lp_flex_new(0));
  void *a = lp_flex_new(4095);
  lp_flex_set(a, 4094, -7);
  if (lp_flex_get(a, 4094) != -7 || lp_flex_get(a, 0)) return 31;
  lp_flex_free(a);
  a = lp_flex_new(65537);
  lp_flex_set(a, 65536, 0);
  if (lp_flex_capacity(a, 65536)) return 32;
  lp_flex_set(a, 65536, INT64_MIN);
  lp_flex_set(a, 65535, INT64_MAX);
  for (int pass = 0; pass < 3; ++pass) {
    for (int i = 0; i < 256; ++i) {
      int k = i * 173 % 256;
      lp_flex_set(a, k, -1);
      lp_flex_set(a, k, k + 1);
      if ((lp_flex_capacity(a, k) == 256) != (i >= 127)) return 33;
    }
    for (int i = 255; i >= 0; --i) {
      if (lp_flex_get(a, i) != i + 1) return 34;
      lp_flex_set(a, i, 0);
      lp_flex_set(a, i, 0);
      if ((lp_flex_capacity(a, i) == 256) != (i > 48)) return 35;
      if (lp_flex_get(a, i)) return 36;
    }
    if (lp_flex_capacity(a, 0) || lp_flex_get(a, 65535) != INT64_MAX ||
        lp_flex_get(a, 65536) != INT64_MIN) return 37;
  }
  lp_flex_set(a, 65536, 0);
  if (lp_flex_get(a, 65536)) return 38;
  // Keep values in all four words through demotion. Mutate a neighboring
  // sparse tile as the first tile changes its representation.
  int64_t expected[512] = {0};
  for (int i = 0; i < 512; ++i) {
    int k = (i * 173) % 256;
    int neighbor = 256 + ((i * 61) % 97) * 2;
    expected[k] = i < 256 ? k + 1 : 0;
    expected[neighbor] = i % 3 ? -i : 0;
    lp_flex_set(a, k, expected[k]);
    lp_flex_set(a, neighbor, expected[neighbor]);
    for (int j = 0; j < 512; ++j)
      if (lp_flex_get(a, j) != expected[j]) return 41;
  }
  lp_flex_free(a);
  return 0;
}
int main(void) {
  int accounting = budget();
  if (accounting) return accounting;
  int adaptive = adaptive_storage();
  if (adaptive) return adaptive;
  if (larstd_memory_used()) return 76;
  char *args[] = {"program", "\xd1\x97", "\xf0\x9f", NULL};
  int64_t status;
  lp_set_args(3, args);
  if (larstd_arg_count() != 2 || strcmp(lp_arg(0, &status), args[1]) || status)
    return 8;
  if (*lp_arg(1, &status) || status != 2)
    return 9;
  if (*lp_arg(INT64_MAX, &status) || status != 1)
    return 10;
  lp_set_args(0, NULL);
  if (larstd_arg_count() || *lp_arg(0, &status) || status != 1)
    return 11;
  int64_t init[] = {4, 8};
  void *slot[2] = {NULL, NULL};
  int64_t *small = lp_local_buffer(slot, 3, 16, init);
  int64_t *other = lp_local_buffer(slot, 1, 8, NULL);
  other[0] = 9;
  if (small[0] != 4 || small[5] != 8 || small == other)
    return 22;
  lp_local_release(slot, small);
  int64_t *again = lp_local_buffer(slot, 512, 8, NULL);
  if (again != small || again[0] || again[5] || again[511] || other[0] != 9)
    return 23;
  lp_local_release(slot, other);
  lp_local_release(slot, again);
  int64_t *large = lp_local_buffer(slot, 513, 8, NULL);
  if (large == again || large[512])
    return 24;
  lp_local_release(slot, large);
  lp_free(slot[0]);
  // A non-page-sized buffer crossing the large allocation threshold.
  const int64_t count = (1 << 20) + 3;
  int64_t *wide_heap = lp_heap(count);
  for (int64_t j = 0; j < count; ++j) {
    if (wide_heap[j]) return 25;
    wide_heap[j] = j;
  }
  lp_free(wide_heap);
  wide_heap = lp_heap(count);
  if (wide_heap[0] || wide_heap[count / 2] || wide_heap[count - 1]) return 26;
  lp_free(wide_heap);
  int64_t *cells = lp_buffer(5, sizeof(init), init);
  cells[2] = 6;
  if (cells[0] != 4 || cells[9] != 8)
    return 7;
  lp_free(cells);
  void *pool0 = lp_pool(3);
  int64_t *data = lp_claim(pool0, 1, 2);
  data[1] = 7;
  if (((int64_t *)lp_map(pool0))[2] != 1)
    return 5;
  lp_return(pool0, data, 2);
  data = lp_claim(pool0, 1, 2);
  if (data[1] != 0)
    return 6;
  lp_return(pool0, data, 2);
  lp_free(pool0);
  void *wide = lp_pool_typed(3, sizeof(init));
  int64_t *pair = lp_claim_typed(wide, 1, 2, init);
  if (pair[0] != 4 || pair[1] != 8 || pair[2] != 4 || pair[3] != 8)
    return 12;
  lp_return(wide, pair, 2);
  pair = lp_claim_typed(wide, 1, 2, NULL);
  if (pair[0] || pair[1] || pair[2] || pair[3])
    return 13;
  lp_return(wide, pair, 2);
  lp_free(wide);
  void *arena = lp_arena_typed(3, sizeof(init));
  int64_t *tail = lp_alloc_typed(arena, 1, init);
  int64_t *head = lp_alloc_typed(arena, 2, NULL);
  head[3] = 17;
  if (tail[0] != 4 || tail[1] != 8 || head[0] != 0)
    return 14;
  lp_free(arena);
  const char *root = lp_concat("a", "\xf0\x9f\x8c\x8d");
  if (lp_chars(root) != 2 || lp_code(root, 0) != 'a' ||
      lp_code(root, 1) != 127757 || lp_code(root, 0) != 'a' ||
      lp_chars(root) != 2 || lp_code(root, 1) != 127757)
    return 20;
  void *outer = lp_mark();
  for (int i = 0; i < 1000; i++) {
    const char *ascii = lp_concat("ab", "cd");
    if (lp_chars(ascii) != 4 || lp_code(ascii, 3) != 'd')
      return 21;
    lp_reset(outer);
    const char *s = lp_sub(root, 1, 2);
    if (lp_chars(s) != 1 || lp_code(s, 0) != 127757)
      return 1;
    lp_reset(outer);
    if (lp_mark() != outer || strlen(root) != 5)
      return 2;
    int64_t *a = lp_heap(4);
    if (a[3])
      return 3;
    lp_free(a);
    void *pool = lp_arena(4);
    int64_t *x = lp_alloc(pool, 2), *y = lp_alloc(pool, 2);
    x[1] = 5;
    y[1] = 9;
    if (x[1] != 5 || x[0] || y[0])
      return 4;
    lp_free(pool);
  }
  lp_reset(NULL);
  return lp_mark() != NULL;
}
