/*
 * trng_check.h - the L552 RNG's configuration check after an enable (firmware/l552zeq/trng.c check_config), as a pure
 * function so the host test (firmware/harness/tests/test_l552_check.c) runs it on the values the chip returned.
 *
 * RNG_CR (RM0438 Rev 8, 28.7.1, p. 948-950): the configuration fields CONDRST (30), RNG_CONFIG1 (25:20), CLKDIV (19:16),
 * RNG_CONFIG2 (15:13), NISTC (12), RNG_CONFIG3 (11:8), CED (5), IE (3) and RNGEN (2) are compared. Bits 29:26, 7, 6, 4
 * and 1:0 are "Reserved, must be kept at reset value", and CONFIGLOCK (31) is not ours to set: they are masked.
 *
 * RNG_HTCR (28.7.4, p. 952) is written (the magic number 0x17590ABC immediately before the value, Table 223 note 1) and
 * not compared.
 *
 *
 *
 *
 *
 */
#ifndef L552_TRNG_CHECK_H
#define L552_TRNG_CHECK_H

#include <stdint.h>

#define L552_RNG_CR_CHECKED ((1u << 30) | (0x3Fu << 20) | (0xFu << 16) | (0x7u << 13) | (1u << 12) | (0xFu << 8) | \
                             (1u << 5) | (1u << 3) | (1u << 2))

/* 1 when RNG_CR as read holds the configuration written (the masked fields equal), else 0 */
static inline int l552_rng_cr_ok(uint32_t cr_read, uint32_t cr_written)
{
    return (cr_read & L552_RNG_CR_CHECKED) == (cr_written & L552_RNG_CR_CHECKED);
}

#endif
