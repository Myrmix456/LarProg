#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct {
  int64_t left;
  size_t width;
  unsigned char data[];
} Arena;
static void fail(void) {
  fputs("LP: invalid size or exhausted memory\n", stderr);
  exit(2);
}
static void *storage(int64_t n, size_t width, size_t header) {
  if (n < 0 || (uint64_t)n > (PTRDIFF_MAX - header) / width)
    fail();
  size_t bytes = header + (size_t)n * width;
  void *p = calloc(1, bytes ? bytes : sizeof(int64_t));
  if (!p)
    fail();
  return p;
}
static void *initialize(unsigned char *data, int64_t n, size_t width,
                        const void *initial) {
  if (initial)
    for (int64_t i = 0; i < n; i++)
      memcpy(data + i * width, initial, width);
  return data;
}
void *lp_buffer(int64_t count, int64_t width, const void *initial) {
  if (width <= 0)
    fail();
  return initialize(storage(count, width, 0), count, width, initial);
}
void *lp_heap(int64_t n) { return lp_buffer(n, sizeof(int64_t), NULL); }
void *lp_arena_typed(int64_t n, int64_t width) {
  if (width <= 0)
    fail();
  Arena *a = storage(n, width, sizeof(Arena));
  a->width = width;
  a->left = n;
  return a;
}
void *lp_alloc_typed(void *owner, int64_t n, const void *initial) {
  Arena *a = owner;
  if (n < 0 || n > a->left)
    fail();
  a->left -= n;
  return initialize(a->data + a->left * a->width, n, a->width, initial);
}
void lp_free(void *p) { free(p); }

// Pool layout: capacity, element width, occupancy words, then payload. The placement
// function sees only the read-only occupancy slice, never a raw address.
typedef struct {
  int64_t capacity;
  size_t width;
  int64_t words[];
} Pool;
void *lp_pool_typed(int64_t n, int64_t width) {
  if (width <= 0 || (uint64_t)width > SIZE_MAX - sizeof(int64_t))
    fail();
  Pool *p = storage(n, (size_t)width + sizeof(int64_t), sizeof(Pool));
  p->width = width;
  p->capacity = n;
  return p;
}
void *lp_map(void *pool) { return ((Pool *)pool)->words; }
int64_t lp_capacity(void *pool) { return ((Pool *)pool)->capacity; }
static unsigned char *payload(Pool *p) {
  return (unsigned char *)(p->words + p->capacity);
}
void *lp_claim_typed(void *pool, int64_t pos, int64_t n, const void *initial) {
  Pool *p = pool;
  if (n < 0 || pos < 0 || n > p->capacity || pos > p->capacity - n)
    fail();
  unsigned char *data = payload(p) + pos * p->width;
  for (int64_t j = 0; j < n; j++) {
    if (p->words[pos + j]) {
      fputs("LP: allocator overlap\n", stderr);
      exit(2);
    }
    p->words[pos + j] = 1;
  }
  if (!initial)
    memset(data, 0, n * p->width);
  return initialize(data, n, p->width, initial);
}
void lp_return(void *pool, void *block, int64_t n) {
  if (!pool)
    return;
  Pool *p = pool;
  int64_t pos = ((unsigned char *)block - payload(p)) / p->width;
  for (int64_t j = 0; j < n; j++)
    p->words[pos + j] = 0;
}

// Keep the i64 calling convention used by 0.5.0 object files.
void *lp_arena(int64_t n) { return lp_arena_typed(n, sizeof(int64_t)); }
void *lp_alloc(void *owner, int64_t n) {
  return lp_alloc_typed(owner, n, NULL);
}
void *lp_pool(int64_t n) { return lp_pool_typed(n, sizeof(int64_t)); }
void *lp_claim(void *pool, int64_t pos, int64_t n) {
  return lp_claim_typed(pool, pos, n, NULL);
}
