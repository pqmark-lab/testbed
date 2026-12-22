/*
 * e2_alloc.c - counting allocator hooks for wolfSSL; see e2_alloc.h.
 *
 * Each block carries an 8-byte header holding the requested size, so free
 * and realloc know what to subtract. 8 bytes keep the payload aligned for
 * any type wolfSSL stores (malloc's alignment is at least 8 on both targets).
 */
#include "e2_alloc.h"

#include <stdlib.h>
#include <string.h>

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/wolfcrypt/memory.h>

#define HDR 8u

static e2_alloc_stats_t st;

static void account_add(size_t n)
{
    st.in_use += n;
    if (st.in_use > st.peak) {
        st.peak = st.in_use;
    }
    st.allocs++;
}

static void *e2_malloc(size_t n)
{
    unsigned char *p;
    if (n == 0) {
        return NULL;
    }
    p = (unsigned char *)malloc(n + HDR);
    if (p == NULL) {
        st.failures++;
        return NULL;
    }
    memcpy(p, &n, sizeof n);
    account_add(n);
    return p + HDR;
}

static void e2_free(void *ptr)
{
    unsigned char *p;
    size_t n;
    if (ptr == NULL) {
        return;
    }
    p = (unsigned char *)ptr - HDR;
    memcpy(&n, p, sizeof n);
    st.in_use -= n;
    free(p);
}

static void *e2_realloc(void *ptr, size_t n)
{
    unsigned char *p, *q;
    size_t old;
    if (ptr == NULL) {
        return e2_malloc(n);
    }
    if (n == 0) {
        e2_free(ptr);
        return NULL;
    }
    p = (unsigned char *)ptr - HDR;
    memcpy(&old, p, sizeof old);
    q = (unsigned char *)realloc(p, n + HDR);
    if (q == NULL) {
        st.failures++;
        return NULL;
    }
    memcpy(q, &n, sizeof n);
    st.in_use -= old;
    account_add(n);
    return q + HDR;
}

int e2_alloc_install(void)
{
    memset(&st, 0, sizeof st);
    return wolfSSL_SetAllocators(e2_malloc, e2_free, e2_realloc);
}

void e2_alloc_reset_peak(void)
{
    st.peak = st.in_use;
    st.allocs = 0;
    st.failures = 0;
}

void e2_alloc_get_stats(e2_alloc_stats_t *out)
{
    *out = st;
}
