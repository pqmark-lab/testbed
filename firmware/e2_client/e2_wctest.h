/*
 * e2_wctest.h - wolfCrypt's test suite on the board (Makefile TEST=1, e2_wctest.c).
 */
#ifndef E2_WCTEST_H
#define E2_WCTEST_H

/* printf for libs/wolfssl/wolfcrypt/test/test.c (XPRINTF): whole lines as "#wctest,<text>". */
int e2_wctest_printf(const char *fmt, ...);

#endif /* E2_WCTEST_H */
