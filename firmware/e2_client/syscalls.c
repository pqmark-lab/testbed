/*
 * syscalls.c - the heap for newlib's malloc, bounded.
 *
 * The heap grows up from the end of .bss (`end`) to `_heap_limit`
 * (e2_l552zeq.ld), which sits below the stack's reserved region: the
 * painted bytes plus a margin for frames. A request past the limit fails
 * (malloc returns NULL, wolfSSL reports MEMORY_E and the row shows
 * heap_failures > 0) instead of growing into the stack. The heap and
 * stack ceilings are therefore printed in the banner and recorded with
 * every run.
 *
 * Every other newlib stub comes from --specs=nosys.specs.
 */
#include <errno.h>
#include <stddef.h>
#include <stdint.h>

extern uint8_t end;         /* first byte after .bss (linker script) */
extern uint8_t _heap_limit; /* top of the heap region (linker script) */

void *_sbrk(ptrdiff_t incr);
void *_sbrk(ptrdiff_t incr)
{
    static uint8_t *brk = &end;
    uint8_t *prev = brk;
    if (incr < 0 ? (size_t)(-incr) > (size_t)(brk - &end) : (size_t)incr > (size_t)(&_heap_limit - brk)) {
        errno = ENOMEM;
        return (void *)-1;
    }
    brk += incr;
    return prev;
}

/* Bytes the heap may still grow by; for the banner. */
size_t e2_heap_capacity(void);
size_t e2_heap_capacity(void)
{
    return (size_t)(&_heap_limit - &end);
}
