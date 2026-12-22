/*
 * e2_wctest.c - wolfCrypt's own test suite on the board (Makefile TEST=1).
 *
 * The known-answer self-test of the E2 stack for docs/ONBOARDING.md item 4:
 * libs/wolfssl/wolfcrypt/test/test.c (unchanged) is compiled with the
 * client's user_settings.h and CRYPTO= variant, so it tests exactly the
 * algorithms and code paths (Thumb-2 assembly with CRYPTO=asm) that the E2
 * client links. Its printf goes through XPRINTF = e2_wctest_printf: each
 * line is sent as a text line on the VCP, prefixed "#wctest,". Nothing is
 * timed.
 */
#include <stdarg.h>
#include <stdio.h>

#include "bench.h"
#include "e2_wctest.h"

int e2_wctest_printf(const char *fmt, ...)
{
    static char line[192];
    static size_t n = 0;
    char buf[256];
    int len, i;
    va_list ap;
    va_start(ap, fmt);
    len = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    for (i = 0; i < len && i < (int)sizeof buf - 1; i++) {
        if (buf[i] == '\n' || n + 1 >= sizeof line - 8) {
            char out[sizeof line + 8] = "#wctest,";
            size_t k;
            for (k = 0; k < n; k++) {
                out[8 + k] = line[k];
            }
            out[8 + n] = '\0';
            bench_emit_line(out);
            n = 0;
            if (buf[i] == '\n') {
                continue;
            }
        }
        if (buf[i] != '\r') {
            line[n++] = buf[i];
        }
    }
    return len;
}
