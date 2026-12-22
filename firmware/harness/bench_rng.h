/*
 * bench_rng.h - seeded, deterministic randomness for benchmarks.
 *
 * Provides the `randombytes()` symbol that PQClean, mlkem-native and
 * mldsa-native call (all three use `int randombytes(uint8_t *, size_t)`).
 * The output is a pure function of the seed, so every run (keys,
 * ciphertexts, ML-DSA rejection-sampling iterations, and therefore cycle
 * counts) can be reproduced from the seed logged in the CSV.
 *
 * NOT A CRYPTOGRAPHIC RNG. xoshiro256** seeded through SplitMix64 is fine
 * for timing and stack measurements, and must never generate keys that
 * protect anything.
 */
#ifndef BENCH_RNG_H
#define BENCH_RNG_H

#include <stddef.h>
#include <stdint.h>

/* Restart the stream from `seed`. */
void bench_rng_seed(uint64_t seed);

/* The seed of the current stream. */
uint64_t bench_rng_current_seed(void);

/* A snapshot of the stream, to replay the same bytes (bench_suite.c uses it
 * so sign_mu draws the randomness sign drew, and later rows are unchanged). */
typedef struct {
    uint64_t s[4];
    uint64_t seed;
} bench_rng_state_t;

void bench_rng_save(bench_rng_state_t *st);
void bench_rng_restore(const bench_rng_state_t *st);

/* Fill `out` with `outlen` bytes from the stream; always returns 0. */
/* T1 (t1_suite.c): bench_rng_feed(p, n) makes randombytes serve exactly the n bytes at p, in order, over one or more
 * calls (a key pair from a chosen seed: 32 bytes for ML-DSA, 64 for ML-KEM);
 * bench_rng_feed_end() ends the feed and returns 1 only if exactly n bytes were drawn and no call asked past them (such
 * a call got zeros and makes the measurement a harness error). */
void bench_rng_feed(const uint8_t *p, size_t n);
int bench_rng_feed_end(void);

int randombytes(uint8_t *out, size_t outlen);

#endif /* BENCH_RNG_H */
