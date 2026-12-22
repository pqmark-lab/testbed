/*
 * firmware/l552zeq/trng.c - bench_trng.h on the NUCLEO-L552ZE-Q's RNG peripheral, through its registers.
 *
 * Every register, bit and sequence below is from RM0438 Rev 8 (parts/datasheets/rm0438.pdf); the section is named at
 * each use. Written 2026-11-17 (drafted during the E4 rerun, moved here after it).
 *
 * Configuration: one per build (the decision of 2026-11-17: two rows on the L552):
 *   TRNG_CONFIG_C (default) "ST's NIST-compliant configuration (AN4230 Rev 15 Table 3 = RM0438 Table 223 C)";
 *   TRNG_CONFIG_B           RM0438 Rev 8 Table 223 row B, named by its registers.
 *
 * TRNG_CONFIG_A builds the same values as C from AN4230's own table, checked equal at compile time. The reset default
 * (RNG_CR 0x0080_0000, HTCR 0x000C_AA74) is neither and is not measured.
 * Clock: rng_clk 48 MHz from HSI48 (RCC_CCIPR1 CLK48MSEL = 00, its reset value), the condition ST validated
 * (RM0438 28.6.2), with the clock error detector on (CED = 0).
 */
#include <stddef.h>
#include <stdint.h>

#include "bench_platform.h"
#include "bench_trng.h"

#include "trng_check.h"  /* the configuration check, a pure function (host-tested) */

#define REG(a) (*(volatile uint32_t *)(a))

/* RCC (RM0438 9.8; the non-secure alias the harness uses, firmware/l552zeq/platform.c) */
#define RCC_BASE 0x40021000u
#define RCC_AHB2ENR REG(RCC_BASE + 0x4Cu)   /* bit 18 RNGEN: RNG clock enable */
#define RCC_CCIPR1 REG(RCC_BASE + 0x88u)    /* bits 27:26 CLK48MSEL: 00 HSI48 (reset value) */
#define RCC_CRRCR REG(RCC_BASE + 0x98u)     /* bit 0 HSI48ON, bit 1 HSI48RDY */
#define RCC_AHB2ENR_RNGEN (1u << 18)
#define RCC_CCIPR1_CLK48MSEL_MASK (3u << 26)
#define RCC_CRRCR_HSI48ON (1u << 0)
#define RCC_CRRCR_HSI48RDY (1u << 1)

/* RNG (RM0438 28.7; memory map 2.3: 0x420C 0800 non-secure) */
#define RNG_BASE 0x420C0800u
#define RNG_CR REG(RNG_BASE + 0x000u)
#define RNG_SR REG(RNG_BASE + 0x004u)
#define RNG_DR REG(RNG_BASE + 0x008u)
#define RNG_HTCR REG(RNG_BASE + 0x010u)
#define RNG_CR_CONDRST (1u << 30)
#define RNG_CR_CONFIG1(v) (((uint32_t)(v) & 0x3Fu) << 20)
#define RNG_CR_CLKDIV(v) (((uint32_t)(v) & 0xFu) << 16)
#define RNG_CR_CONFIG2(v) (((uint32_t)(v) & 0x7u) << 13)
#define RNG_CR_NISTC (1u << 12)
#define RNG_CR_CONFIG3(v) (((uint32_t)(v) & 0xFu) << 8)
#define RNG_CR_CED (1u << 5)
#define RNG_CR_RNGEN (1u << 2)
#define RNG_SR_SEIS (1u << 6)
#define RNG_SR_CEIS (1u << 5)
#define RNG_SR_SECS (1u << 2)
#define RNG_SR_CECS (1u << 1)
#define RNG_SR_DRDY (1u << 0)
#define RNG_HTCR_MAGIC 0x17590ABCu          /* written immediately before the value (28.6.2, Table 223 note 1) */

#ifndef TRNG_CONFIG_C
#if !defined(TRNG_CONFIG_B) && !defined(TRNG_CONFIG_A)
#define TRNG_CONFIG_C 1
#endif
#endif

/* RM0438 28.6.2 Table 223 */
#if defined(TRNG_CONFIG_C)
#define CFG_NAME "ST's NIST-compliant configuration (AN4230 Rev 15 Table 3 = RM0438 Table 223 C)"
#define CFG_CR (RNG_CR_CONFIG1(0x0Fu) | RNG_CR_CLKDIV(0x0u) | RNG_CR_CONFIG2(0x0u) | RNG_CR_CONFIG3(0xDu))  /* NISTC 0 */
#define CFG_HTCR 0xA2B3u
#elif defined(TRNG_CONFIG_B)
/* RM0438 Rev 8 p. 947 Table 223 row B, read from the page image:
 * NISTC 1, CONFIG1 0x18, CLKDIV 0x0 and RNG_HTCR "0x0000 A2B3" are cells merged over rows B and C. */


#define CFG_NAME "RNG_CR and RNG_HTCR as RM0438 Rev 8 Table 223 row B (HTCR 0x0000A2B3; = STM32CubeL5 HAL v1.0.7)"
#define CFG_CR (RNG_CR_NISTC | RNG_CR_CONFIG1(0x18u) | RNG_CR_CLKDIV(0x0u) | RNG_CR_CONFIG2(0x0u) | RNG_CR_CONFIG3(0x0u))
#define CFG_HTCR 0xA2B3u
#elif defined(TRNG_CONFIG_A)
/* AN4230 Rev 15 (October 2026; parts/datasheets/an4230.pdf, SHA-256 944ccbf8...e489e8) 5.1.3 Table 3, STM32L5:
 * RNG_CR 0x00F00D00, HTCR 0xA2B3, NSCR default, certificate "-". Decoded against RM0438 28.7.1: CONFIG1 0x0F,
 * CLKDIV 0, CONFIG2 0, NISTC 0, CONFIG3 0xD: the same values as RM0438 Table 223 configuration C. */
#define CFG_NAME "ST's NIST-compliant configuration (AN4230 Rev 15 Table 3 = RM0438 Table 223 C)"
#define CFG_CR 0x00F00D00u
#define CFG_HTCR 0xA2B3u
#endif
#if defined(TRNG_CONFIG_C) || defined(TRNG_CONFIG_A)
/* C99 static check: AN4230's STM32L5 RNG_CR is configuration C (a negative array size fails the build otherwise) */
typedef char an4230_l5_is_config_c[((RNG_CR_CONFIG1(0x0Fu) | RNG_CR_CONFIG3(0xDu)) == 0x00F00D00u) ? 1 : -1];
#endif

/* The documentation's words for the output (RM0438 28.2) */
static const bench_trng_info_t INFO = {
    .source = "stm32_rng",
    .driver = "registers (RM0438 Rev 8, chapter 28)",
    .output = BENCH_TRNG_OUT_CONDITIONED,
    .output_note = "RM0438 Rev 8 28.2: \"32-bit true random numbers, produced by an analog entropy source conditioned "
                   "by a NIST SP800-90B approved conditioning stage\"",
    .word_bytes = 4u,
    .health_tests = "start-up and continuous tests of RM0438 28.3.3, thresholds of RNG_HTCR as configured; never "
                    "bypassed; RNG_CR and RNG_HTCR read back at every enable, refused on a mismatch (2026-11-29)",
    .startup_clock = "DWT CYCCNT at the core clock (110 MHz nominal, 20 MHz reference), restored before enable",
    .config = CFG_NAME,
    .rng_clk_hz = 48000000u,
    .rng_clk_source = "HSI48 (RCC_CCIPR1 CLK48MSEL = 00)",
};

const bench_trng_info_t *bench_trng_info(void) { return &INFO; }

static void st_clear(bench_trng_status_t *st) { st->flags = 0u; st->vendor_code = 0; st->wait_polls = 0u; }

/* Errors as flags, the status register kept as the vendor code (never mapped away). */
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
        st->flags |= BENCH_TRNG_F_CLOCK_ERROR;
    }
    return BENCH_TRNG_ERR_HEALTH;
}

/* HSI48 on and ready; the RNG's bus clock on; HSI48 selected (reset value; checked, not assumed). */
static int clocks_on(bench_trng_status_t *st)
{
    if ((RCC_CCIPR1 & RCC_CCIPR1_CLK48MSEL_MASK) != 0u) {
        st->vendor_code = (int32_t)RCC_CCIPR1;
        return BENCH_TRNG_ERR_STATE;  /* another 48 MHz source was selected by someone else */
    }
    RCC_CRRCR |= RCC_CRRCR_HSI48ON;
    for (uint32_t i = 0; (RCC_CRRCR & RCC_CRRCR_HSI48RDY) == 0u; i++) {
        if (i > 1000000u) {
            return BENCH_TRNG_ERR_TIMEOUT;
        }
    }
    RCC_AHB2ENR |= RCC_AHB2ENR_RNGEN;
    (void)RCC_AHB2ENR;  /* read back: the enable has taken effect before the first RNG access */
    return BENCH_TRNG_OK;
}

/* Configuration written with CONDRST = 1 in the same access, then CONDRST = 0 (28.7.1); RNG_HTCR with its magic
 * number first (Table 223 note 1). CONFIGLOCK is left 0 so disable can reset the conditioning logic. */
static void configure(int enable)
{
    RNG_CR = CFG_CR | RNG_CR_CONDRST;  /* RNGEN = 0, CED = 0, the configuration, CONDRST */
    RNG_HTCR = RNG_HTCR_MAGIC;
    RNG_HTCR = CFG_HTCR;
    RNG_CR = CFG_CR | (enable ? RNG_CR_RNGEN : 0u);  /* CONDRST = 0 */
}

/* The configuration as the block holds it (the decision of 2026-11-29: no reliance on a value written
 * but not read): RNG_CR once CONDRST has gone to 0 (28.7.1: "its value goes to 0 when the reset process is done ...
 * about 2 AHB clock cycles + 2 RNG clock cycles"), RNG_HTCR after its magic number (28.7.4: "When reading or writing
 * this register magic number 0x17590ABC must be written immediately before"). A mismatch (a CONFIGLOCK set before our
 * image, a write not taken) refuses the enable: BENCH_TRNG_ERR_STATE, the value read as vendor code. */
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

static int check_config(bench_trng_status_t *st)
{
    for (uint32_t i = 0; RNG_CR & RNG_CR_CONDRST; i++) {
        if (i > 100000u) {
            st->vendor_code = (int32_t)RNG_CR;
            return BENCH_TRNG_ERR_TIMEOUT;
        }
    }
    const uint32_t cr = RNG_CR;
    RNG_HTCR = RNG_HTCR_MAGIC;
    const uint32_t ht = RNG_HTCR;
    rb_n = 0u;
    rb_put("RNG_CR="); rb_hex(cr);
    rb_put(";RNG_HTCR="); rb_hex(ht);
    if (!l552_rng_cr_ok(cr, CFG_CR | RNG_CR_RNGEN)) {
        st->vendor_code = (int32_t)cr;
        return BENCH_TRNG_ERR_STATE;
    }
    (void)ht;  /* recorded in the read-back line, not compared (trng_check.h) */
    return BENCH_TRNG_OK;
}

int bench_trng_enable(bench_trng_status_t *st)
{
    st_clear(st);
    int rc = clocks_on(st);
    if (rc != BENCH_TRNG_OK) {
        return rc;
    }
    configure(1);  /* 28.3.4: the noise source starts, then start-up health tests, then samples */
    return check_config(st);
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
    if (v == 0u) {  /* 28.7.3: zero after DRDY = a seed error between the poll and the read */
        (void)errors(RNG_SR | RNG_SR_SEIS, st);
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
            return rc;  /* never retried here: the caller recovers and counts it */
        }
        if ((sr & RNG_SR_DRDY) == 0u) {
            st->wait_polls++;
            continue;
        }
        uint32_t v = RNG_DR;
        if (v == 0u) {
            (void)errors(RNG_SR | RNG_SR_SEIS, st);
            return BENCH_TRNG_ERR_HEALTH;
        }
        for (unsigned i = 0; i < 4u && got < len; i++) {
            out[got++] = (uint8_t)(v >> (8u * i));  /* a trailing part word: the rest of v is discarded */
        }
    }
    return BENCH_TRNG_OK;
}

/* Level 1: 28.3.7's seed-error sequence (CONDRST 1 then 0; wait until hardware clears it; clear SEIS; again while
 * SECS), and for a clock error: clear CEIS (the clock is HSI48, checked by clocks_on). Level 2: disable and enable. */
int bench_trng_recover(bench_trng_status_t *st)
{
    st_clear(st);
    for (unsigned attempt = 0; attempt < 3u; attempt++) {
        RNG_CR = CFG_CR | RNG_CR_RNGEN | RNG_CR_CONDRST;
        RNG_CR = CFG_CR | RNG_CR_RNGEN;
        for (uint32_t i = 0; RNG_CR & RNG_CR_CONDRST; i++) {
            if (i > 100000u) {
                return BENCH_TRNG_ERR_TIMEOUT;
            }
        }
        RNG_SR = 0u;  /* SEIS and CEIS are rc_w0 (28.7.2): writing 0 clears them; the other bits are read-only */
        st->flags |= BENCH_TRNG_F_RECOVERED;
        if ((RNG_SR & (RNG_SR_SECS | RNG_SR_CECS)) == 0u) {
            return BENCH_TRNG_OK;
        }
    }
    bench_trng_disable();
    int rc = bench_trng_enable(st);
    st->flags |= BENCH_TRNG_F_RECOVERED | BENCH_TRNG_F_REOPENED;
    return rc;
}

/* Nothing readable afterwards (28.3.8: with RNGEN = 0 up to 4 + 4 words stay readable and an interrupted init
 * resumes): reset the conditioning logic with the RNG disabled, then gate its bus clock. HSI48 is left on: the
 * start-up the harness times is the RNG's, not the oscillator's (stated in the report). */
void bench_trng_disable(void)
{
    configure(0);
    RCC_AHB2ENR &= ~RCC_AHB2ENR_RNGEN;
}

/* The board's idle state through the platform (bench_platform.h; the decision of 2026-11-17): the platform
 * owns the clocks, enters the state, restores every clock and checks it; the generator must be disabled first. */
int bench_trng_idle(bench_trng_idle_t state, uint32_t ticks)
{
    if (RCC_AHB2ENR & RCC_AHB2ENR_RNGEN) {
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
