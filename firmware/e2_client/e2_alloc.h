/*
 * e2_alloc.h - wolfSSL's allocator hooks with a high-water mark.
 *
 * e2_alloc_install() points wolfSSL's XMALLOC / XFREE / XREALLOC at
 * wrappers around the C library's malloc that keep the bytes in use (as
 * requested by wolfSSL, without the 8-byte size header or the allocator's
 * own overhead) and the peak of that since the last e2_alloc_reset_peak().
 * peak_heap in the E2 rows is that peak.
 */
#ifndef E2_ALLOC_H
#define E2_ALLOC_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    size_t in_use;      /* bytes currently allocated */
    size_t peak;        /* most bytes in use at once since the last reset */
    uint32_t allocs;    /* successful allocations since the last reset */
    uint32_t failures;  /* allocations that returned NULL since the last reset */
} e2_alloc_stats_t;

/* Install the hooks (wolfSSL_SetAllocators). Returns 0 on success. */
int e2_alloc_install(void);

/* Start a new peak from the current in-use figure; clear the counts. */
void e2_alloc_reset_peak(void);

void e2_alloc_get_stats(e2_alloc_stats_t *out);

#endif /* E2_ALLOC_H */
