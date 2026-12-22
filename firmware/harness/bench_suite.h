/*
 * bench_suite.h - the measurement sequence shared by all targets.
 *
 * For each requested algorithm, and each iteration:
 *   KEM: keypair, encaps, decaps (+ check that both shared secrets match)
 *   SIG: keypair, sign, verify   (+ check that a corrupted signature is rejected)
 *        sign_mu, when the adapter provides external-mu signing: mu is
 *        computed unmeasured, the RNG is rewound to where sign started so
 *        sign_mu draws the same randomness, and its signature must equal
 *        sign's (status "mismatch" otherwise). The RNG is then put back to
 *        where sign left it, so all other rows are the same as without it.
 * Each operation is one bench_measure() call and one CSV line. The RNG is
 * re-seeded with `seed` at the start of every algorithm, so an algorithm's
 * rows do not depend on which algorithms ran before it, and two libraries
 * given the same seed see the same random bytes.
 *
 * Inputs and outputs live in static buffers, not on the stack, so the
 * stack figure is the operation's own usage.
 */
#ifndef BENCH_SUITE_H
#define BENCH_SUITE_H

#include <stddef.h>
#include <stdint.h>

/* Buffer sizes: large enough for ML-KEM-1024 and ML-DSA-87. Raise them
 * (e.g. -DBENCH_MAX_SIG=49856 for SLH-DSA-256f) when adding algorithms. */
#ifndef BENCH_MAX_PK
#define BENCH_MAX_PK 2592u
#endif
#ifndef BENCH_MAX_SK
#define BENCH_MAX_SK 4896u
#endif
#ifndef BENCH_MAX_CT
#define BENCH_MAX_CT 1568u
#endif
#ifndef BENCH_MAX_SS
#define BENCH_MAX_SS 32u
#endif
#ifndef BENCH_MAX_SIG
#define BENCH_MAX_SIG 4627u
#endif
#ifndef BENCH_MAX_MSG
#define BENCH_MAX_MSG 1024u
#endif

typedef struct {
    const char *const *algs;  /* algorithm names, e.g. {"ML-KEM-768", "ML-DSA-65"} */
    size_t n_algs;
    uint32_t iterations;
    uint64_t seed;
    size_t msg_bytes;         /* message length for sign/verify */
} bench_suite_cfg_t;

/* Run the suite, emitting one CSV line per operation (the header is not
 * emitted here). An algorithm the linked adapter lacks gives one row with
 * op "setup" and status "unsupported". Returns the number of rows whose
 * status is not "ok". */
unsigned bench_suite_run(const bench_suite_cfg_t *cfg);

#endif /* BENCH_SUITE_H */
