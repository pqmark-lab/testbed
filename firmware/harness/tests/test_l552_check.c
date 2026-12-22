/*
 * test_l552_check.c - the L552 RNG's configuration check (firmware/l552zeq/trng_check.h) on fixed register
 * values: RNG_CR 0x00F00D04 after configuration C's enable, RNG_HTCR 0x00000000.
 * The enable must be accepted; a configuration not taken must still be refused.
 */
#include <stdio.h>

#include "../../l552zeq/trng_check.h"

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

int main(void)
{
    const uint32_t cfg_c = (0x0Fu << 20) | (0xDu << 8);  /* RM0438 Table 223 row C: CONFIG1 0x0F, CONFIG3 0xD, NISTC 0 */
    const uint32_t rngen = 1u << 2;
    CHECK(l552_rng_cr_ok(0x00F00D04u, cfg_c | rngen));           /* accepted */
    CHECK(l552_rng_cr_ok(0x00F00D04u | 0x80u, cfg_c | rngen));   /* a reserved bit (7) set: not ours, masked */
    CHECK(l552_rng_cr_ok(0x80F00D04u, cfg_c | rngen));           /* CONFIGLOCK (31): not compared */
    CHECK(!l552_rng_cr_ok(0x40F00D04u, cfg_c | rngen));          /* CONDRST still set: the reset not done */
    CHECK(!l552_rng_cr_ok(0x00F00D00u, cfg_c | rngen));          /* RNGEN not set */
    CHECK(!l552_rng_cr_ok(0x01801004u, cfg_c | rngen));          /* configuration B (NISTC 1, CONFIG1 0x18): not what was written */
    CHECK(!l552_rng_cr_ok(0x00000000u, cfg_c | rngen));          /* nothing taken */
    if (failures) {
        fprintf(stderr, "test_l552_check: %d failure(s)\n", failures);
        return 1;
    }
    fprintf(stderr, "test_l552_check: ok\n");
    return 0;
}
