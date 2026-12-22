/*
 * bench_trng.h - the chip's own random generator, as the extension's R1 measures it (the extension plan, item 1).
 *
 *
 *
 * This is NOT the harness's randomness. Keys, ciphertexts and signatures in E1-E4 keep coming from the seeded
 * `randombytes()` (bench_rng.h); nothing here feeds a crypto library. R1 measures the generator itself: the time
 * and energy to obtain bytes, the time from enabling it to its first ready word, the error and health flags it
 * reports, and a stream of its output for the host's statistical tests.
 *
 * One implementation per board, `firmware/<board>/trng.c` (`trng_host.c` for the host build, a seeded stand-in
 * marked as such), each through the vendor's documented driver or register interface:
 *   l4r5zi, l552zeq  the RNG peripheral (RM0432 / RM0438), through registers
 *   pico2            the RP2350 TRNG (datasheet), through registers, from the M33 (both cores share it)
 *
 *
 *
 * Timing is the caller's: the harness reads DWT->CYCCNT (bench.h) around these calls and raises the PPK2 trigger
 * (bench_platform_trigger) around the ones it measures for energy. An implementation therefore never prints,
 * never waits on the data link and never touches the trigger pin.
 *
 * Return values: BENCH_TRNG_OK (0) or a negative BENCH_TRNG_ERR_*; the vendor's own code, where there is one, is
 * kept in bench_trng_status_t.vendor_code, never mapped away.
 */
#ifndef BENCH_TRNG_H
#define BENCH_TRNG_H

#include <stddef.h>
#include <stdint.h>

#define BENCH_TRNG_IFACE_VERSION 1

#define BENCH_TRNG_OK 0
#define BENCH_TRNG_ERR_NOT_READY (-1)     /* bench_trng_poll(): no word yet (not an error; poll again) */
#define BENCH_TRNG_ERR_HEALTH (-2)        /* a health or self-test flag is set; see the status */
#define BENCH_TRNG_ERR_TIMEOUT (-3)       /* no word within the implementation's documented bound */
#define BENCH_TRNG_ERR_RESET_NEEDED (-4)  /* the driver requires a reset/re-open before further use */
#define BENCH_TRNG_ERR_UNSUPPORTED (-5)   /* e.g. an idle state the board does not have */
#define BENCH_TRNG_ERR_STATE (-6)         /* called in the wrong state (read while disabled, ...) */
#define BENCH_TRNG_ERR_NOT_EXPRESSIBLE (-7) /* the board's driver offers no way to perform this call (e.g. no
                                               non-blocking poll, no second recovery level): the harness records
                                               "not expressible" for the operation. Never a stub that returns OK
                                               (the review, 2026-11-16, check c) */

/* Flags, as counted per run: the harness ORs them into its counters, the CSV names them. One bit per kind of
 * event; which register bit or driver code produced it is in vendor_code. */
#define BENCH_TRNG_F_SEED_ERROR (1u << 0)   /* ST SECS / SEIS: seed error (noise source) */
#define BENCH_TRNG_F_CLOCK_ERROR (1u << 1)  /* ST CECS / CEIS: RNG clock too slow */
#define BENCH_TRNG_F_SELF_TEST (1u << 2)    /* a self-test failure the driver reports as such */


#define BENCH_TRNG_F_RESET_NEEDED (1u << 3) /* the driver reports that the generator must be reset */
#define BENCH_TRNG_F_RECOVERED (1u << 4)    /* recovery level 1 ran: the documented response, which keeps
                                               the configuration */
#define BENCH_TRNG_F_REOPENED (1u << 5)     /* recovery level 2 ran: level 1 did not clear the error, so the generator
                                               was powered down and opened again */
#define BENCH_TRNG_F_KEY_SETUP (1u << 6)    /* this poll set up the conditioning key and restarted the source;

                                               the harness stamps the call, so start-up splits into first start-up,
                                               key setup and second start-up */
#define BENCH_TRNG_F_OTHER (1u << 7)        /* any other documented flag; vendor_code says which */

typedef struct {
    uint32_t flags;        /* BENCH_TRNG_F_* raised by the last call (cleared at the start of each call) */
    int32_t vendor_code;   /* the driver's return code or the status register as read; 0 if none */
    uint32_t wait_polls;   /* bench_trng_read: polls that found no data yet (ST DRDY
                              clear); waiting for data, not a retry, and shown so the wait is visible */
} bench_trng_status_t;

/* What the readable output is, as the board's documentation states it (the review, check a): it decides what
 * an SP 800-90B estimate describes, so the report names it per board. */
typedef enum {
    BENCH_TRNG_OUT_UNKNOWN = 0,      /* the documentation does not say; the report says "unknown", never a guess */
    BENCH_TRNG_OUT_RAW = 1,          /* the noise source's bits, unconditioned */
    BENCH_TRNG_OUT_CONDITIONED = 2,  /* after a conditioning function */
    BENCH_TRNG_OUT_DRBG = 3          /* the output of a deterministic generator seeded from the source */
} bench_trng_output_t;

typedef struct {
    const char *source;       /* "stm32_rng", "rp2350_trng", "host_seeded" */
    const char *driver;       /* "registers (RM0438)", ... */
    bench_trng_output_t output; /* raw, conditioned, DRBG or unknown, per the documentation below */
    const char *output_note;  /* the documentation's words for it, quoted with their source (manual and section, or
                                 the build configuration that sets it); "" only with BENCH_TRNG_OUT_UNKNOWN */
    uint32_t word_bytes;      /* bytes per ready word: 4 on every board */
    const char *health_tests; /* the health-test configuration as built, e.g. "hardware defaults; health-test and
                                 AIS31 bypass never set"; never a bypass */
    const char *startup_clock; /* the counter that times start-up and its clock after wake, e.g. "DWT CYCCNT at the
                                  110 MHz core clock (MSI/PLL restored by bench_trng_idle)" (check b) */
    const char *config;        /* the vendor's name for the generator's configuration as built, e.g. "RM0438 Table
                                  223, configuration C" (R1's numbers belong to one named configuration; the project,
                                 , 2026-11-17); "driver default" where the driver offers no choice */
    uint32_t rng_clk_hz;       /* the generator's own clock as configured, before any internal divider; 0 if the
                                  board has none separate from the bus clock */
    const char *rng_clk_source; /* where it comes from, e.g. "HSI48", "PLL48M1CLK" */
} bench_trng_info_t;

/* Idle states the board can enter between start-up samples. BENCH_TRNG_IDLE_WFI on every board; Stop 1 and
 * stop1lp on the L552 only (the E3 states). */
typedef enum {
    BENCH_TRNG_IDLE_WFI = 1,
    BENCH_TRNG_IDLE_STOP1 = 2,
    BENCH_TRNG_IDLE_STOP1LP = 3
} bench_trng_idle_t;

/* Static description; never NULL. */
const bench_trng_info_t *bench_trng_info(void);

/* The configuration the last successful bench_trng_enable() read back from the block, as text ("NAME=0x...;NAME=..."),
 * or NULL when the driver reads nothing back. Optional: trng_suite.c holds a weak default returning NULL. It must not
 * touch the hardware (the block may be held in reset when it is called): the driver keeps what its enable read.
 * The suite prints it once per run, after the first successful enable, as "#trng_readback,<text>" with the row CRC
 * (2026-11-29: the RP2350 and the STM32s read their configuration back at every enable). */
const char *bench_trng_readback(void);

/* Clock and power the generator up and start it. Returns as soon as it is started, without waiting for the first
 * word (the start-up time is measured from this call's return to the first BENCH_TRNG_OK from bench_trng_poll).
 *
 *
 *
 *
 *
 */
int bench_trng_enable(bench_trng_status_t *st);

/* One non-blocking attempt at a word: BENCH_TRNG_OK with `word` filled (word_bytes bytes), BENCH_TRNG_ERR_NOT_READY,
 * or an error with st->flags set. Used for the start-up measurement, one call per loop iteration. A call that
 * performs a one-time setup and restarts the source returns BENCH_TRNG_ERR_NOT_READY with
 * BENCH_TRNG_F_KEY_SETUP set. */
int bench_trng_poll(uint8_t *word, bench_trng_status_t *st);

/* Fill `out` with `len` bytes, blocking: the operation rng_32 / rng_64 / rng_1024 time (any len; a trailing part
 * word is taken from one more word and the rest discarded). It waits for data (counted in st->wait_polls).
 * On a health error it stops, returns the error
 * and leaves the bytes written so far; it never retries after an error: the caller calls bench_trng_recover and
 * counts it. */
int bench_trng_read(uint8_t *out, size_t len, bench_trng_status_t *st);

/* The vendor's documented recovery after an error, in two levels, each an event and never silent. Level 1, the
 * documented response (ST: as the reference manual prescribes for the flag), sets
 * BENCH_TRNG_F_RECOVERED. Only if the error persists, level 2 (disable and enable again) sets
 * BENCH_TRNG_F_REOPENED. */
int bench_trng_recover(bench_trng_status_t *st);

/* Stop the generator and gate its clock, as before bench_trng_enable, leaving nothing readable: the next enable
 * starts from its initial state, so rng_startup times a real start-up. On ST this includes resetting the conditioning
 * logic (CONDRST): with RNGEN = 0 up to 4 + 4 words stay readable and an interrupted initialisation resumes where it
 * stopped (RM0438 28.3.8). */
void bench_trng_disable(void);

/* Enter `state` with the generator disabled and wake after about `ticks` of the board's wake-up timer (LPTIM on
 * the L552; implementation-defined elsewhere, stated in the implementation), with the clocks restored as the
 * harness expects. BENCH_TRNG_ERR_UNSUPPORTED for a state the board does not have. The harness then calls
 * bench_trng_enable and times the start-up: one sample per wake.
 *
 * The clock (the review, check b): the start-up interval begins when bench_trng_enable returns, after this
 * call has returned with the core clock restored, so the counter (`startup_clock`) need not run during the idle state
 * itself and does not: DWT CYCCNT stops with the core clock in Stop 1. What must hold is that the clock is back at its
 * pre-idle frequency before this call returns; the implementation checks it (the clock source's ready flag and the
 * system clock switch status, or the board's equivalent) and returns BENCH_TRNG_ERR_STATE if not. The generator's own
 * clock (ST: the RNG kernel clock) is restarted by bench_trng_enable and is part of the measured interval. */
int bench_trng_idle(bench_trng_idle_t state, uint32_t ticks);

#endif /* BENCH_TRNG_H */
