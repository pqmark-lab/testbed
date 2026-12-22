/*
 * trng_suite.h - R1's measurement sequence for the chip's random generator (trng_suite.c; bench_trng.h).
 */
#ifndef TRNG_SUITE_H
#define TRNG_SUITE_H

#include <stdint.h>

typedef struct {
    uint32_t iterations;       /* rows per rng_32 / rng_64 / rng_1024 (the harness's usual 400) */
    uint32_t startup_samples;  /* rng_startup samples per series (the plan: 1,000) */
    int idle_state;            /* 0: none; else a bench_trng_idle_t for a second start-up series after that state */
    uint32_t idle_ticks;       /* the wake-up timer's ticks per idle sample */
} trng_suite_cfg_t;

/* Emit the #trng_info line, the rows and the #trng_flags line; returns the number of rows whose status is not "ok". */
unsigned trng_suite_run(const trng_suite_cfg_t *cfg);

/* The quality stream: `bytes` of the generator's output on "#trng_s,<seq>,<hex>" lines, then "#trng_stream_end";
 * returns the number of errors recovered during it (each line read across an error is read again). */
unsigned trng_stream_run(uint32_t bytes);

/* One rng_startup sample from reset (the generator never enabled since boot), with the #trng_info line: the reset
 * group's image (make RNG_RESET=1), booted N times by the host. */
unsigned trng_reset_sample_run(void);

#endif /* TRNG_SUITE_H */
