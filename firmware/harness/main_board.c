/*
 * main_board.c - entry point on a board: run the suite once, then idle.
 *
 * The run is fixed at build time (no input channel yet):
 *   BENCH_BOARD_SEED        RNG seed                     (default 1)
 *   BENCH_BOARD_ITERATIONS  iterations per algorithm     (default 10)
 *   BENCH_BOARD_MSG_BYTES   message length for signing   (default 32)
 *   BENCH_BOARD_SLIP        1: SLIP frames (FTDI link), 0: text lines (default 0)
 *   BENCH_BOARD_ALGS        algorithm names, a C initializer list
 *                           (Makefile ALGS=; default "ML-KEM-768", "ML-DSA-65")
 *   BENCH_BOARD_IDLE_MS     idle window after the header, in ms (default 0)
 *   BENCH_BOARD_HZ          core clock, to time the idle window
 *
 * With BENCH_BOARD_IDLE_MS > 0 the image prints "#idle,<ms>" after the
 * header and spins on the cycle counter for that long, trigger low, before
 * the first operation: the PPK2 measures the board's idle (run-mode)
 * current there (orchestrator/energy.py).
 *
 * Right after the header, "#vdd,<mV>,<sum>,<n>,<cal>" gives the supply
 * measured at boot from VREFINT (bench_platform_vdd_mv; mV = 0 where the
 * board does not measure it).
 *
 * After the last row a trailer line "#end,<rows not ok>" marks the end of
 * the run; it is not a CSV row (see the schema docs).
 *
 * With -DBENCH_CLOCK_CHECK the image instead prints "#clk,<k>" each time
 * the cycle counter passes k * BENCH_CLOCK_CHECK_CYCLES, k = 0..10, so the
 * host can time the lines and check the core clock against its own clock.
 *
 * With -DBENCH_KAT (Makefile KAT=1) the image runs the known-answer
 * self-test instead (kat.c: "#kat,..." lines, BENCH_KAT_VECTORS seeds from
 * BENCH_BOARD_SEED), then "#end,<failed checks>"; nothing is timed.
 */
#include <stdint.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_suite.h"
#include "crypto_iface.h"
#if defined(BENCH_KAT)
#include "kat.h"
#endif
#if defined(BENCH_RNG)
#include "trng_suite.h"
#endif
#if defined(BENCH_V1)
#include "v1_suite.h"
#endif
#if defined(BENCH_T1)
#include "t1_suite.h"
#endif

#ifndef BENCH_BOARD_SEED
#define BENCH_BOARD_SEED 1u
#endif
#ifndef BENCH_BOARD_ITERATIONS
#define BENCH_BOARD_ITERATIONS 10u
#endif
#ifndef BENCH_BOARD_MSG_BYTES
#define BENCH_BOARD_MSG_BYTES 32u
#endif
#ifndef BENCH_BOARD_SLIP
#define BENCH_BOARD_SLIP 0
#endif
#ifndef BENCH_BOARD_ALGS
#define BENCH_BOARD_ALGS "ML-KEM-768", "ML-DSA-65"
#endif
#ifndef BENCH_CLOCK_CHECK_CYCLES
#define BENCH_CLOCK_CHECK_CYCLES 20000000u
#endif
#ifndef BENCH_BOARD_IDLE_MS
#define BENCH_BOARD_IDLE_MS 0u
#endif
#ifndef BENCH_BOARD_HZ
#define BENCH_BOARD_HZ 20000000u
#endif


/* "<prefix><n>" into buf (no printf on the board). */
static void emit_tagged(const char *prefix, unsigned n)
{
    char buf[32];
    char digits[11];
    size_t i = 0, k = 0;
    while (prefix[i] != '\0' && i < sizeof buf - sizeof digits - 1) {
        buf[i] = prefix[i];
        i++;
    }
    do {
        digits[k++] = (char)('0' + n % 10u);
        n /= 10u;
    } while (n != 0 && k < sizeof digits);
    while (k > 0) {
        buf[i++] = digits[--k];
    }
    buf[i] = '\0';
    bench_emit_line(buf);
}

#if !defined(BENCH_CLOCK_CHECK) && !defined(BENCH_KAT)
/* "#vdd,<mV>,<sum>,<n>,<cal>": the supply measured at boot (bench_platform_vdd_mv;
 * 0 where not measured), with the raw readings to recompute it. */
static void emit_vdd(void)
{
    uint32_t v[4];
    char buf[64] = "#vdd";
    size_t i = 4, j;
    v[0] = bench_platform_vdd_mv(&v[1], &v[2], &v[3]);
    for (j = 0; j < 4; j++) {
        char d[11];
        size_t k = 0;
        uint32_t x = v[j];
        buf[i++] = ',';
        do {
            d[k++] = (char)('0' + x % 10u);
            x /= 10u;
        } while (x != 0u);
        while (k > 0 && i < sizeof buf - 1) {
            buf[i++] = d[--k];
        }
    }
    buf[i] = '\0';
    bench_emit_line(buf);
}
#endif

#if !defined(BENCH_CLOCK_CHECK) && !defined(BENCH_KAT) && !defined(BENCH_V1) && !defined(BENCH_T1)
#ifndef BENCH_OVERHEAD_N
#define BENCH_OVERHEAD_N 31u
#endif
/* "#bench_overhead,<n>,<min>,<median>,<max>": the timed window around an empty operation, in counter units (bench.h
 * bench_overhead); a recorded diagnostic, printed once before the measured rows and outside every measured window. */
static void emit_overhead(void)
{
    uint64_t v[4];
    char buf[96] = "#bench_overhead";
    size_t i = 15, j;
    v[0] = BENCH_OVERHEAD_N;
    bench_overhead(BENCH_OVERHEAD_N, &v[1], &v[2], &v[3]);
    for (j = 0; j < 4; j++) {
        char d[21];
        size_t k = 0;
        uint64_t x = v[j];
        buf[i++] = ',';
        do {
            d[k++] = (char)('0' + (unsigned)(x % 10u));
            x /= 10u;
        } while (x != 0u);
        while (k > 0 && i < sizeof buf - 1) {
            buf[i++] = d[--k];
        }
    }
    buf[i] = '\0';
    bench_emit_line(buf);
}
#endif





int main(void)
{
    bench_platform_init();
    bench_init();
    bench_set_output(BENCH_BOARD_SLIP ? BENCH_OUT_SLIP : BENCH_OUT_TEXT);

#if defined(BENCH_CLOCK_CHECK)
    {
        unsigned k;
        uint64_t t0 = bench_counter_now();
        for (k = 0; k <= 10u; k++) {
            while (bench_counter_now() - t0 < (uint64_t)k * BENCH_CLOCK_CHECK_CYCLES) {
            }
            emit_tagged("#clk,", k);
        }
    }






#elif defined(BENCH_V1)
    {
        /* V1 (make V1=1 V1_SRC=...): input validation, the vectors compiled in (v1_suite.c). The same start marker as
         * the RNG image, so the host reads only this image's lines. */
        bench_platform_write((const uint8_t *)"\n", 1u);
        bench_emit_line("#start," BENCH_BUILD_ID);
        emit_vdd();
        emit_tagged("#end,", v1_suite_run());
    }
#elif defined(BENCH_T1)
    {
        /* T1 (make T1=1 T1_TEST=... T1_N=... T1_SEED=...): one fixed-against-random timing test (t1_suite.h); the same
         * start marker as the V1 and RNG images */
        t1_cfg_t tc;
        unsigned r = 1u;
        bench_platform_write((const uint8_t *)"\n", 1u);
        bench_emit_line("#start," BENCH_BUILD_ID);
        emit_vdd();
        tc.alg = BENCH_T1_ALG;
        tc.n = BENCH_T1_N;
        tc.seed = BENCH_T1_SEED;
        if (t1_test_from_name(BENCH_T1_TEST, &tc.test) == 0) {
            r = t1_suite_run(&tc);
        }
        emit_tagged("#end,", r);
    }
#elif defined(BENCH_RNG)
    {
        /* R1 (make RNG=1): the chip's own generator, not the seeded randombytes(); trng_suite.c */
        trng_suite_cfg_t rcfg;
        unsigned not_ok;
        /* first line: this build's id (Makefile build_id.h); the parsers read from the marker of the image the
         * manifest names, so the previous image's first lines (OpenOCD's reset before programming) are never read
         * as this one's (the decision of 2026-11-18) */
        /* a bare newline first: the previous image's last line may be unterminated, and the marker must start a line */

        bench_platform_write((const uint8_t *)"\n", 1u);
        bench_emit_line("#start," BENCH_BUILD_ID);
        rcfg.iterations = BENCH_BOARD_ITERATIONS;
        rcfg.startup_samples = BENCH_RNG_STARTUP;
        rcfg.idle_state = BENCH_RNG_IDLE;        /* make RNG_IDLE: a second rng_startup series after that state */
        rcfg.idle_ticks = BENCH_RNG_IDLE_TICKS;
        if (BENCH_RNG_RESET) {  /* one start-up sample from reset, then #end (make RNG_RESET=1; the host reboots it) */
            bench_emit_line(bench_csv_header());
            not_ok = trng_reset_sample_run();
        } else if (BENCH_RNG_STREAM_BYTES > 0u) {  /* the quality stream instead of the timings (make RNG_STREAM_BYTES=N) */
            emit_vdd();
            not_ok = trng_stream_run(BENCH_RNG_STREAM_BYTES);
        } else {
            bench_emit_line(bench_csv_header());
            emit_vdd();
            emit_overhead();
#if BENCH_BOARD_IDLE_MS > 0
            {   /* the energy baseline, as for the crypto suite (orchestrator/energy.py reads "#idle,<ms>") */
                uint64_t t0;
                emit_tagged("#idle,", BENCH_BOARD_IDLE_MS);
                t0 = bench_counter_now();
                while (bench_counter_now() - t0 < (uint64_t)BENCH_BOARD_IDLE_MS * (BENCH_BOARD_HZ / 1000u)) {
                }
            }
#endif
            not_ok = trng_suite_run(&rcfg);
        }
        emit_tagged("#end,", not_ok);
    }
#elif defined(BENCH_KAT)
    {
        static const char *const algs[] = {BENCH_BOARD_ALGS};
        bench_emit_line("#kat_header,alg,impl,vector,item,value");
        unsigned failed = kat_run(algs, sizeof algs / sizeof algs[0], BENCH_KAT_VECTORS, BENCH_BOARD_SEED,
                                  BENCH_BOARD_MSG_BYTES);
        crypto_adapter_trailer();
        emit_tagged("#end,", failed);
    }
#else
    {
        static const char *const algs[] = {BENCH_BOARD_ALGS};
        bench_suite_cfg_t cfg;
        unsigned not_ok;
        cfg.algs = algs;
        cfg.n_algs = sizeof algs / sizeof algs[0];
        cfg.iterations = BENCH_BOARD_ITERATIONS;
        cfg.seed = BENCH_BOARD_SEED;
        cfg.msg_bytes = BENCH_BOARD_MSG_BYTES;

        bench_emit_line(bench_csv_header());
        emit_vdd();
        emit_overhead();
#if BENCH_BOARD_IDLE_MS > 0
        {
            uint64_t t0;
            emit_tagged("#idle,", BENCH_BOARD_IDLE_MS);
            t0 = bench_counter_now();
            while (bench_counter_now() - t0 < (uint64_t)BENCH_BOARD_IDLE_MS * (BENCH_BOARD_HZ / 1000u)) {
            }
        }
#endif
        not_ok = bench_suite_run(&cfg);
        crypto_adapter_trailer();
        emit_tagged("#end,", not_ok);
    }
#endif
    return 0;
}
