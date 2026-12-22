/*
 * firmware/l4r5zi/trng.c - bench_trng.h on the NUCLEO-L4R5ZI-P's RNG peripheral, through its registers.
 *
 * Every register, bit and sequence below is from RM0432 Rev 9 (parts/datasheets/RM0432.pdf), chapter 32, "True random
 * number generator (RNG) applied to STM32L4Rxxx and STM32L4Sxxx only"; the section is named at each use. Chapter 33
 * (the configurable RNG with NISTC, RNG_CONFIG1-3 and RNG_HTCR) applies to the STM32L4P5/Q5 only, and AN4230 Rev 15's
 * Table 3 lists the "STM32L4P/Q", not the L4R/S: this RNG has one configuration, named from RM0432 alone (the project on
 * 2026-11-17).
 * Clock: rng_clk 48 MHz from HSI48 (RCC_CCIPR CLK48SEL = 00, its reset value), with the clock error detector on
 * (CED = 0): the condition ST tested (32.6).
 */
#include <stddef.h>
#include <stdint.h>

#include "bench_platform.h"
#include "bench_trng.h"

#define REG(a) (*(volatile uint32_t *)(a))

/* RCC (RM0432 6.4; base 0x4002 1000, memory map 2.2.2) */
#define RCC_BASE 0x40021000u
#define RCC_CR REG(RCC_BASE + 0x00u)
#define RCC_CFGR REG(RCC_BASE + 0x08u)
#define RCC_AHB2RSTR REG(RCC_BASE + 0x2Cu)  /* 6.4.11, bit 18 RNGRST */
#define RCC_AHB2ENR REG(RCC_BASE + 0x4Cu)   /* 6.4.17, bit 18 RNGEN */
#define RCC_CCIPR REG(RCC_BASE + 0x88u)     /* 6.4.28, bits 27:26 CLK48SEL: 00 HSI48 (reset value) */
#define RCC_CRRCR REG(RCC_BASE + 0x98u)     /* 6.4.31, bit 0 HSI48ON, bit 1 HSI48RDY */
#define RCC_AHB2_RNG (1u << 18)
#define RCC_CCIPR_CLK48SEL_MASK (3u << 26)
#define RCC_CRRCR_HSI48ON (1u << 0)
#define RCC_CRRCR_HSI48RDY (1u << 1)
#define RCC_CR_PLLRDY (1u << 25)
#define RCC_CFGR_SWS_MASK (3u << 2)

/* RNG (RM0432 32.7; base 0x5006 0800) */
#define RNG_BASE 0x50060800u
#define RNG_CR REG(RNG_BASE + 0x000u)       /* 32.7.1, reset 0: CED b5, IE b3, RNGEN b2; nothing else */
#define RNG_SR REG(RNG_BASE + 0x004u)       /* 32.7.2 */
#define RNG_DR REG(RNG_BASE + 0x008u)       /* 32.7.3 */
#define RNG_CR_RNGEN (1u << 2)
#define RNG_SR_SEIS (1u << 6)
#define RNG_SR_CEIS (1u << 5)
#define RNG_SR_SECS (1u << 2)
#define RNG_SR_CECS (1u << 1)
#define RNG_SR_DRDY (1u << 0)
#define RECOVER_DISCARD_WORDS 12u           /* 32.3.7 step 2 */

static const bench_trng_info_t INFO = {
    .source = "stm32_rng",
    .driver = "registers (RM0432 Rev 9, chapter 32)",
    .output = BENCH_TRNG_OUT_CONDITIONED,
    .output_note = "RM0432 Rev 9 32.2: \"32-bit true random numbers, produced by an analog entropy source processed "
                   "by a high quality conditioning stage\"; no NIST SP800-90B wording for this part",
    .word_bytes = 4u,
    .health_tests = "continuous only (RM0432 32.2, 32.3.3: too-slow sampling clock detector, repetition count "
                    "tests); no start-up or known-answer tests listed; never bypassed; RNG_CR read back at every "
                    "enable, refused on a mismatch (2026-11-29)",
    .startup_clock = "DWT CYCCNT at the core clock (20 MHz reference), restored before enable",
    .config = "RM0432 Rev 9 chapter 32 (one configuration: no configuration fields; AN4230 does not cover the "
              "STM32L4R/S)",
    .rng_clk_hz = 48000000u,
    .rng_clk_source = "HSI48 (RCC_CCIPR CLK48SEL = 00)",
};

const bench_trng_info_t *bench_trng_info(void) { return &INFO; }

static void st_clear(bench_trng_status_t *st) { st->flags = 0u; st->vendor_code = 0; st->wait_polls = 0u; }

static int errors(uint32_t sr, bench_trng_status_t *st)
{
    if ((sr & (RNG_SR_SECS | RNG_SR_SEIS | RNG_SR_CECS | RNG_SR_CEIS)) == 0u) {
        return BENCH_TRNG_OK;
    }
    st->vendor_code = (int32_t)sr;
    if (sr & (RNG_SR_SECS | RNG_SR_SEIS)) {
        st->flags |= BENCH_TRNG_F_SEED_ERROR;
    }
    if (sr & (RNG_SR_CECS | RNG_SR_CEIS)) {
        st->flags |= BENCH_TRNG_F_CLOCK_ERROR;  /* 32.3.7: "no impact on generated random numbers"; still counted */
    }
    return BENCH_TRNG_ERR_HEALTH;
}

static int clocks_on(bench_trng_status_t *st)
{
    if ((RCC_CCIPR & RCC_CCIPR_CLK48SEL_MASK) != 0u) {
        st->vendor_code = (int32_t)RCC_CCIPR;
        return BENCH_TRNG_ERR_STATE;  /* another 48 MHz source was selected by someone else */
    }
    RCC_CRRCR |= RCC_CRRCR_HSI48ON;
    for (uint32_t i = 0; (RCC_CRRCR & RCC_CRRCR_HSI48RDY) == 0u; i++) {
        if (i > 1000000u) {
            return BENCH_TRNG_ERR_TIMEOUT;
        }
    }
    RCC_AHB2ENR |= RCC_AHB2_RNG;
    (void)RCC_AHB2ENR;
    return BENCH_TRNG_OK;
}

/* The values this enable read back, as text for bench_trng_readback() (no stdio in the images). */
static char rb_text[128];
static size_t rb_n;
static void rb_put(const char *s) { while (*s && rb_n + 1u < sizeof rb_text) { rb_text[rb_n++] = *s++; } rb_text[rb_n] = 0; }
static void rb_hex(uint32_t v)
{
    static const char hx[] = "0123456789abcdef";
    rb_put("0x");
    for (int k = 28; k >= 0; k -= 4) {
        char c[2] = {hx[(v >> k) & 0xFu], 0};
        rb_put(c);
    }
}
const char *bench_trng_readback(void) { return rb_n ? rb_text : 0; }

int bench_trng_enable(bench_trng_status_t *st)
{
    st_clear(st);
    int rc = clocks_on(st);
    if (rc != BENCH_TRNG_OK) {
        return rc;
    }
    RNG_CR = RNG_CR_RNGEN;  /* CED = 0, IE = 0 (polled); 32.3.4: initialisation, then samples */
    {   /* read back (the decision of 2026-11-29): a mismatch refuses the enable, the value as vendor code */
        const uint32_t cr = RNG_CR;
        rb_n = 0u;
        rb_put("RNG_CR="); rb_hex(cr);
        if (cr != RNG_CR_RNGEN) {
            st->vendor_code = (int32_t)cr;
            return BENCH_TRNG_ERR_STATE;
        }
    }
    return BENCH_TRNG_OK;
}

int bench_trng_poll(uint8_t *word, bench_trng_status_t *st)
{
    st_clear(st);
    uint32_t sr = RNG_SR;
    int rc = errors(sr, st);
    if (rc != BENCH_TRNG_OK) {
        return rc;
    }
    if ((sr & RNG_SR_DRDY) == 0u) {
        return BENCH_TRNG_ERR_NOT_READY;
    }
    uint32_t v = RNG_DR;
    if (v == 0u) {  /* 32.7.3: valid only when DRDY = 1 and the value is not 0 */
        st->flags |= BENCH_TRNG_F_SEED_ERROR;
        st->vendor_code = (int32_t)RNG_SR;
        return BENCH_TRNG_ERR_HEALTH;
    }
    for (unsigned i = 0; i < 4u; i++) {
        word[i] = (uint8_t)(v >> (8u * i));
    }
    return BENCH_TRNG_OK;
}

int bench_trng_read(uint8_t *out, size_t len, bench_trng_status_t *st)
{
    st_clear(st);
    size_t got = 0;
    while (got < len) {
        uint32_t sr = RNG_SR;
        int rc = errors(sr, st);
        if (rc != BENCH_TRNG_OK) {
            return rc;
        }
        if ((sr & RNG_SR_DRDY) == 0u) {
            st->wait_polls++;
            continue;
        }
        uint32_t v = RNG_DR;
        if (v == 0u) {
            st->flags |= BENCH_TRNG_F_SEED_ERROR;
            st->vendor_code = (int32_t)RNG_SR;
            return BENCH_TRNG_ERR_HEALTH;
        }
        for (unsigned i = 0; i < 4u && got < len; i++) {
            out[got++] = (uint8_t)(v >> (8u * i));
        }
    }
    return BENCH_TRNG_OK;
}

void bench_trng_disable(void)
{
    /* Nothing readable afterwards: with RNGEN = 0 the post-processing and the output buffer stay readable (32.3.8),
     * and this RNG has no CONDRST, so the RCC peripheral reset (RNGRST, 6.4.11) clears it, then its clock is gated.
     * HSI48 is left on: rng_startup times the RNG, not the oscillator. */
    RNG_CR = 0u;
    RCC_AHB2RSTR |= RCC_AHB2_RNG;
    RCC_AHB2RSTR &= ~RCC_AHB2_RNG;
    RCC_AHB2ENR &= ~RCC_AHB2_RNG;
}

/* Level 1: 32.3.7's sequence after a seed error (clear SEIS; read and discard 12 words; confirm SEIS still clear);
 * for a clock error, clear CEIS (HSI48 was checked by clocks_on). Level 2: disable (RCC reset) and enable. */
int bench_trng_recover(bench_trng_status_t *st)
{
    st_clear(st);
    RNG_SR = 0u;  /* SEIS and CEIS are rc_w0 (32.7.2); the other bits are read-only */
    for (unsigned k = 0; k < RECOVER_DISCARD_WORDS; k++) {
        for (uint32_t i = 0; (RNG_SR & RNG_SR_DRDY) == 0u; i++) {
            if (i > 1000000u || (RNG_SR & RNG_SR_SEIS)) {
                break;
            }
        }
        (void)RNG_DR;
    }
    st->flags |= BENCH_TRNG_F_RECOVERED;
    if ((RNG_SR & (RNG_SR_SEIS | RNG_SR_SECS | RNG_SR_CECS)) == 0u) {
        return BENCH_TRNG_OK;
    }
    bench_trng_disable();
    int rc = bench_trng_enable(st);
    st->flags |= BENCH_TRNG_F_RECOVERED | BENCH_TRNG_F_REOPENED;
    return rc;
}

/* The board's idle state through the platform (bench_platform.h; the decision of 2026-11-17): the platform
 * owns the clocks, enters the state, restores every clock and checks it; the generator must be disabled first. */
int bench_trng_idle(bench_trng_idle_t state, uint32_t ticks)
{
    if (RCC_AHB2ENR & RCC_AHB2_RNG) {
        return BENCH_TRNG_ERR_STATE;
    }
    switch (bench_platform_idle((int)state, ticks)) {
    case BENCH_IDLE_OK:
        return BENCH_TRNG_OK;
    case BENCH_IDLE_NOT_EXPRESSIBLE:
        return BENCH_TRNG_ERR_NOT_EXPRESSIBLE;  /* "not expressible on this board" */
    case BENCH_IDLE_NO_WAKE:
        return BENCH_TRNG_ERR_TIMEOUT;
    default:
        return BENCH_TRNG_ERR_STATE;            /* a clock differed after return */
    }
}
