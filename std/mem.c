#if defined(__linux__) && defined(__aarch64__)
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE
#endif
#include <sys/mman.h>
#include <unistd.h>
#endif
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "budget.h"

#ifdef _WIN32
#include <windows.h>
#else
#include <unistd.h>
#endif

// The MSVC C17 reference tests do not require /experimental:c11atomics.
// The runtime itself is also compiled with Clang and Zig on Windows.
#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
typedef volatile __int64 Counter;
static int64_t load_counter(Counter *p) {
  return _InterlockedCompareExchange64(p, 0, 0);
}
static int change_counter(Counter *p, int64_t *old, int64_t value) {
  int64_t found = _InterlockedCompareExchange64(p, value, *old);
  if (found == *old) return 1;
  *old = found;
  return 0;
}
#else
#include <stdatomic.h>
typedef _Atomic(int64_t) Counter;
static int64_t load_counter(Counter *p) {
  return atomic_load_explicit(p, memory_order_relaxed);
}
static int change_counter(Counter *p, int64_t *old, int64_t value) {
  return atomic_compare_exchange_strong_explicit(p, old, value,
                                                 memory_order_relaxed, memory_order_relaxed);
}
#endif

static Counter used_bytes, peak_bytes, hard_limit = -1, soft_limit;

static int64_t read_limit(void) {
  const char *s = getenv("LARPROG_MEMORY_BYTES");
  int64_t n = 0;
  if (!s) return 0;
  for (; *s; ++s) {
    if (*s < '0' || *s > '9' || n > (INT64_MAX - (*s - '0')) / 10) {
      fputs("LP: invalid LARPROG_MEMORY_BYTES\n", stderr);
      exit(2);
    }
    n = n * 10 + (*s - '0');
  }
  return n;
}

int64_t larstd_memory_limit(void) {
  int64_t value = load_counter(&hard_limit);
  if (value >= 0) return value;
  int64_t configured = read_limit();
  return change_counter(&hard_limit, &value, configured) ? configured : value;
}

int64_t larstd_memory_used(void) { return load_counter(&used_bytes); }
int64_t larstd_memory_peak(void) { return load_counter(&peak_bytes); }

// An initial availability hint controls only optional caches, never the
// success of a mandatory allocation. Sampling on every access would put
// a system call in the inner loop of lp_local_buffer.
static int64_t available_target(void) {
#ifdef _WIN32
  MEMORYSTATUSEX info = {0};
  info.dwLength = sizeof info;
  if (GlobalMemoryStatusEx(&info) && info.ullAvailPhys)
    return (int64_t)(info.ullAvailPhys / 2);
#elif defined(_SC_AVPHYS_PAGES) && defined(_SC_PAGESIZE)
  long pages = sysconf(_SC_AVPHYS_PAGES), bytes = sysconf(_SC_PAGESIZE);
  if (pages > 0 && bytes > 0 && pages <= INT64_MAX / bytes)
    return (int64_t)pages * bytes / 2;
#endif
  return INT64_MAX;
}

int64_t larstd_memory_pressure(void) {
  int64_t target = load_counter(&soft_limit);
  if (!target) {
    int64_t ceiling = larstd_memory_limit();
    int64_t hint = available_target();
    if (ceiling && ceiling - ceiling / 8 < hint) hint = ceiling - ceiling / 8;
    if (change_counter(&soft_limit, &target, hint)) target = hint;
  }
  return larstd_memory_used() >= target;
}

// Only these counters are shared. Do not invoke user code, take subsystem
// locks or wait for other owners to free memory on the allocation path.
static int reserve_bytes(int64_t bytes) {
  int64_t limit = larstd_memory_limit();
  if (!limit) limit = INT64_MAX;
  int64_t old = larstd_memory_used();
  do {
    if (bytes > limit - old) return 0;
  } while (!change_counter(&used_bytes, &old, old + bytes));
  int64_t peak = larstd_memory_peak();
  while (peak < old + bytes && !change_counter(&peak_bytes, &peak, old + bytes)) {}
  return 1;
}

static void release_bytes(int64_t bytes) {
#if defined(_MSC_VER) && !defined(__clang__)
  _InterlockedExchangeAdd64(&used_bytes, -bytes);
#else
  atomic_fetch_sub_explicit(&used_bytes, bytes, memory_order_relaxed);
#endif
}

typedef struct {
#if defined(_MSC_VER) && !defined(__clang__)
  // MSVC's C headers do not expose max_align_t. The supported Windows
  // x64 CRT supplies 16-byte alignment.
  __declspec(align(16)) size_t total;
#else
  _Alignas(max_align_t) size_t total;
#endif
  // Keep the 16-byte alignment supplied by the x64 Windows CRT even when
  // the compiler's max_align_t has only 8-byte alignment.
  size_t padding;
} Allocation;

static void *allocate_block(void *ptr, size_t size, int zero) {
  if (!size) size = 1;
  if (size > PTRDIFF_MAX - sizeof(Allocation)) return NULL;
  size_t total = sizeof(Allocation) + size;
  // Count both copies until the allocator has released the old block.
  if (!reserve_bytes((int64_t)total)) return NULL;
  Allocation *prev = ptr ? (Allocation *)ptr - 1 : NULL;
  size_t previous = prev ? prev->total : 0;
  Allocation *block = prev ? realloc(prev, total) :
                      zero ? calloc(1, total) : malloc(total);
  if (!block) {
    release_bytes((int64_t)total);
    return NULL;
  }
  if (previous) release_bytes((int64_t)previous);
  block->total = total;
  return block + 1;
}

void *lp_malloc(size_t size) { return allocate_block(NULL, size, 0); }
void *lp_calloc(size_t count, size_t width) {
  if (width && count > SIZE_MAX / width) return NULL;
  return allocate_block(NULL, count * width, 1);
}
void lp_free(void *ptr) {
  if (!ptr) return;
  Allocation *block = (Allocation *)ptr - 1;
  size_t total = block->total;
  free(block);
  release_bytes((int64_t)total);
}
void *lp_realloc(void *ptr, size_t size) {
  if (!size) {
    lp_free(ptr);
    return NULL;
  }
  return allocate_block(ptr, size, 0);
}

#ifdef LP_TEST_STORAGE
// Only the single-threaded unit harness can change policy between cases.
int lp_test_budget(int64_t limit) {
  if (larstd_memory_used() || limit < 0) return 0;
  hard_limit = limit;
  soft_limit = peak_bytes = 0;
  return 1;
}
#endif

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
  void *p = lp_calloc(1, bytes ? bytes : sizeof(int64_t));
  if (!p)
    fail();
#if defined(__linux__) && defined(__aarch64__) && defined(MADV_HUGEPAGE)
  // On 4 KiB arm64 kernels, hint only complete 2 MiB regions owned
  // by a large heap buffer. Do not touch allocator metadata or neighbors.
  const size_t block = 2u << 20;
  if (!header && bytes >= 4 * block && sysconf(_SC_PAGESIZE) == 4096) {
    const char *policy = getenv("LARPROG_THP");
    if (!policy || strcmp(policy, "0")) {
      size_t skip = (-(uintptr_t)p) & (block - 1);
      size_t span = (bytes - skip) & ~(block - 1);
      (void)madvise((unsigned char *)p + skip, span, MADV_HUGEPAGE);
    }
  }
#endif
  return p;
}
static void *initialize(unsigned char *data, int64_t n, size_t width,
                        const void *initial) {
  if (initial && n) {
    size_t bytes = (size_t)n * width;
    memcpy(data, initial, width);
    for (size_t filled = width; filled < bytes;) {
      size_t take = filled < bytes - filled ? filled : bytes - filled;
      memcpy(data + filled, data, take);
      filled += take;
    }
  }
  return data;
}
void *lp_buffer(int64_t count, int64_t width, const void *initial) {
  if (width <= 0)
    fail();
  return initialize(storage(count, width, 0), count, width, initial);
}
void *lp_heap(int64_t n) { return lp_buffer(n, sizeof(int64_t), NULL); }

// Private storage for indexed-only zeroed i64 owners. No address into a
// tile escapes. The generated code checks bounds before either accessor.
enum { TILE = 256, GROUP = 256, SMALL = 4096, PROMOTE = 128, DEMOTE = 48 };
typedef struct {
  uint64_t bits[4];
  // Byte w counts entries in words [0,w). Dense tiles ignore these counts.
  uint32_t prefixes;
  uint16_t used, capacity;
  int64_t items[];
} Tile;
typedef struct {
  unsigned live;
  Tile *tiles[GROUP];
} Group;
typedef struct {
  size_t groups;
  int64_t *dense;
  Group *directory[];
} Flex;

void *lp_flex_strided(int64_t n, int64_t step) {
  if (n < 0 || (uint64_t)n > PTRDIFF_MAX / sizeof(int64_t))
    fail();
  // A full pass at stride one or two would promote every tile.
  int contiguous = n < SMALL || step == 1 || step == 2;
  size_t groups = contiguous ? 0 : ((size_t)n + TILE * GROUP - 1) / (TILE * GROUP);
  Flex *f = storage(groups, sizeof(Group *), sizeof(Flex));
  f->groups = groups;
  if (!groups)
    f->dense = lp_heap(n);
  return f;
}

void *lp_flex_new(int64_t n) { return lp_flex_strided(n, 0); }

static unsigned pop64(uint64_t x) {
  x -= (x >> 1) & UINT64_C(0x5555555555555555);
  x = (x & UINT64_C(0x3333333333333333)) + ((x >> 2) & UINT64_C(0x3333333333333333));
  x = (x + (x >> 4)) & UINT64_C(0x0f0f0f0f0f0f0f0f);
  return (unsigned)((x * UINT64_C(0x0101010101010101)) >> 56);
}

static uint64_t bit_at(unsigned k) { return UINT64_C(1) << (k % 64); }

// Change every prefix after k's word in one operation. Each byte stays
// in [0, PROMOTE] so additions and removals cannot carry or borrow.
static uint32_t prefix_delta(unsigned k) {
  return UINT32_C(0x01010100) << (8 * (k / 64));
}

static unsigned packed_index(const Tile *t, unsigned k) {
  unsigned before = (t->prefixes >> (8 * (k / 64))) & 255u;
  return before + pop64(t->bits[k / 64] & (bit_at(k) - 1));
}

int64_t lp_flex_get(const void *owner, int64_t index) {
  const Flex *f = owner;
  if (f->dense) return f->dense[index];
  size_t offset = (size_t)index;
  const Group *g = f->directory[offset / (TILE * GROUP)];
  if (!g) return 0;
  const Tile *t = g->tiles[offset / TILE % GROUP];
  if (!t) return 0;
  unsigned k = offset % TILE;
  if (t->capacity == TILE) return t->items[k];
  if (!(t->bits[k / 64] & bit_at(k))) return 0;
  return t->items[packed_index(t, k)];
}

static Tile *new_tile(unsigned capacity) {
  Tile *t = storage(capacity, sizeof(int64_t), sizeof(Tile));
  t->capacity = capacity;
  return t;
}

static Tile *convert_tile(Tile *old, unsigned capacity, int optional) {
  if (capacity < TILE && old->capacity < TILE) {
    Tile *resized = lp_realloc(old, sizeof(Tile) + capacity * sizeof(int64_t));
    if (!resized) {
      if (optional) return old;
      fail();
    }
    resized->capacity = capacity;
    return resized;
  }
  // Demotion is optional. If the packed replacement does not fit alongside
  // this live tile, keep the dense one with its already updated contents.
  Tile *t = lp_calloc(1, sizeof(Tile) + capacity * sizeof(int64_t));
  if (!t) {
    if (optional) return old;
    fail();
  }
  t->capacity = capacity;
  t->used = old->used;
  if (old->capacity == TILE) {
    unsigned j = 0;
    for (unsigned k = 0; k < TILE; ++k)
      if (old->items[k]) {
        t->bits[k / 64] |= bit_at(k);
        t->prefixes += prefix_delta(k);
        t->items[j++] = old->items[k];
      }
  } else {
    unsigned j = 0;
    for (unsigned k = 0; k < TILE; ++k)
      if (old->bits[k / 64] & bit_at(k))
        t->items[k] = old->items[j++];
  }
  lp_free(old);
  return t;
}

static void release_tile(Group **entry, Tile **slot) {
  lp_free(*slot);
  *slot = NULL;
  if (--(*entry)->live == 0) { lp_free(*entry); *entry = NULL; }
}

void lp_flex_set(void *owner, int64_t index, int64_t value) {
  Flex *f = owner;
  if (f->dense) { f->dense[index] = value; return; }
  size_t offset = (size_t)index;
  Group **entry = &f->directory[offset / (TILE * GROUP)];
  if (!*entry) {
    if (!value) return;
    *entry = storage(1, sizeof(Group), 0);
  }
  Group *g = *entry;
  Tile **slot = &g->tiles[offset / TILE % GROUP];
  if (!*slot) {
    if (!value) return;
    *slot = new_tile(2);
    ++g->live;
  }
  Tile *t = *slot;
  unsigned k = offset % TILE;
  if (t->capacity == TILE) {
    t->used += (value != 0) - (t->items[k] != 0);
    t->items[k] = value;
    if (!t->used) release_tile(entry, slot);
    else if (t->used <= DEMOTE) *slot = convert_tile(t, 64, 1);
    return;
  }
  uint64_t mask = bit_at(k);
  int present = (t->bits[k / 64] & mask) != 0;
  if (!present && !value) return;
  unsigned pos = packed_index(t, k);
  if (present) {
    if (value) { t->items[pos] = value; return; }
    if (--t->used == 0) {
      release_tile(entry, slot);
      return;
    }
    t->bits[k / 64] &= ~mask;
    t->prefixes -= prefix_delta(k);
    if (pos < t->used)
      memmove(t->items + pos, t->items + pos + 1, (t->used - pos) * sizeof(int64_t));
    if (t->capacity > 2 && t->used <= t->capacity / 4)
      *slot = convert_tile(t, t->capacity / 2, 1);
  } else {
    if (t->used == t->capacity) {
      *slot = t = convert_tile(t, t->capacity * 2, 0);
      if (t->capacity == TILE) {
        // A previous optional promotion failed. This insertion now
        // requires the dense representation and uses a direct index.
        t->items[k] = value;
        ++t->used;
        return;
      }
    }
    if (pos < t->used)
      memmove(t->items + pos + 1, t->items + pos, (t->used - pos) * sizeof(int64_t));
    t->bits[k / 64] |= mask;
    t->prefixes += prefix_delta(k);
    t->items[pos] = value;
    if (++t->used == PROMOTE) *slot = convert_tile(t, TILE, 1);
  }
}

#ifdef LP_TEST_STORAGE
unsigned lp_flex_capacity(const void *owner, int64_t index) {
  const Flex *f = owner;
  if (f->dense) return TILE;
  const Group *g = f->directory[index / (TILE * GROUP)];
  const Tile *t = g ? g->tiles[index / TILE % GROUP] : NULL;
  return t ? t->capacity : 0;
}
#endif

void lp_flex_free(void *owner) {
  Flex *f = owner;
  if (!f) return;
  for (size_t i = 0; i < f->groups; ++i) {
    Group *g = f->directory[i];
    if (!g) continue;
    for (unsigned j = 0; j < GROUP; ++j) lp_free(g->tiles[j]);
    lp_free(g);
  }
  lp_free(f->dense);
  lp_free(f);
}

// One lazy page per activation with a heap allocation inside a loop.
// The first slot owns the page, the second is non-null only while idle.
// Nested live buffers use the ordinary allocator and never alias the page.
enum { PAGE_BYTES = 4096 };
void *lp_local_buffer(void **slot, int64_t n, int64_t width, const void *initial) {
  if (width <= 0 || n <= 0 || n > PAGE_BYTES / width)
    return lp_buffer(n, width, initial);
  if (!slot[0]) {
    if (larstd_memory_pressure()) return lp_buffer(n, width, initial);
    slot[0] = lp_malloc(PAGE_BYTES);
    if (!slot[0])
      return lp_buffer(n, width, initial);
  } else if (!slot[1]) {
    return lp_buffer(n, width, initial);
  }
  slot[1] = NULL;
  if (!initial)
    return memset(slot[0], 0, (size_t)n * width);
  return initialize(slot[0], n, (size_t)width, initial);
}
void lp_local_release(void **slot, void *p) {
  if (!p)
    return;
  if (p == slot[0]) {
    if (!larstd_memory_pressure()) {
      slot[1] = p;
      return;
    }
    slot[0] = slot[1] = NULL;
  }
  lp_free(p);
}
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
