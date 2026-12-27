#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct {
  int64_t left;
  int64_t data[];
} Arena;
static void fail(void) {
  fputs("LP: invalid size or exhausted memory\n", stderr);
  exit(2);
}
static void *storage(int64_t n, size_t header) {
  if (n < 0 || (uint64_t)n > (SIZE_MAX - header) / sizeof(int64_t))
    fail();
  size_t bytes = header + (size_t)n * sizeof(int64_t);
  void *p = calloc(1, bytes ? bytes : sizeof(int64_t));
  if (!p)
    fail();
  return p;
}
void *lp_buffer(int64_t count, int64_t width, const void *initial) {
  if (count < 0 || width <= 0 || (uint64_t)count > SIZE_MAX / (size_t)width)
    fail();
  size_t n = (size_t)count, w = (size_t)width;
  unsigned char *p = calloc(n ? n : 1, w);
  if (!p)
    fail();
  if (initial)
    for (size_t i = 0; i < n; i++)
      memcpy(p + i * w, initial, w);
  return p;
}
void *lp_heap(int64_t n) { return storage(n, 0); }
void *lp_arena(int64_t n) {
  Arena *a = storage(n, sizeof(Arena));
  a->left = n;
  return a;
}
void *lp_alloc(void *owner, int64_t n) {
  Arena *a = owner;
  if (n < 0 || n > a->left)
    fail();
  a->left -= n;
  return a->data + a->left;
}
void lp_free(void *p) { free(p); }

// Pool layout: capacity, occupancy words, then payload. The placement
// function sees only the read-only occupancy slice, never a raw address.
typedef struct {
  int64_t capacity;
  int64_t words[];
} Pool;
void *lp_pool(int64_t n) {
  if (n < 0 || n > INT64_MAX / 2)
    fail();
  Pool *p = storage(n * 2, sizeof(Pool));
  p->capacity = n;
  return p;
}
void *lp_map(void *pool) { return ((Pool *)pool)->words; }
int64_t lp_capacity(void *pool) { return ((Pool *)pool)->capacity; }
void *lp_claim(void *pool, int64_t pos, int64_t n) {
  Pool *p = pool;
  if (n < 0 || pos < 0 || n > p->capacity || pos > p->capacity - n)
    fail();
  int64_t *data = p->words + p->capacity + pos;
  for (int64_t j = 0; j < n; j++) {
    if (p->words[pos + j]) {
      fputs("LP: allocator overlap\n", stderr);
      exit(2);
    }
    p->words[pos + j] = 1;
    data[j] = 0;
  }
  return data;
}
void lp_return(void *pool, void *block, int64_t n) {
  if (!pool)
    return;
  Pool *p = pool;
  int64_t pos = (int64_t *)block - (p->words + p->capacity);
  for (int64_t j = 0; j < n; j++)
    p->words[pos + j] = 0;
}
