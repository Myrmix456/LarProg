#ifndef LARPROG_BUDGET_H
#define LARPROG_BUDGET_H

#include <stddef.h>
#include <stdint.h>

// Use only with pointers returned by these functions. Foreign allocations
// retain their original release convention. Errors never consume a live
// pointer except for lp_realloc(p, 0), which frees it and returns NULL.
void *lp_malloc(size_t size);
void *lp_calloc(size_t count, size_t width);
void *lp_realloc(void *ptr, size_t size);
void lp_free(void *ptr);

// Charges include allocator headers and pending reservations, not CRT
// internals or OS page rounding. A hard limit of zero means unbounded.
int64_t larstd_memory_limit(void);
int64_t larstd_memory_used(void);
int64_t larstd_memory_peak(void);
int64_t larstd_memory_pressure(void);

#endif
