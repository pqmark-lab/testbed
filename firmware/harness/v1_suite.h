/*
 * v1_suite.h - V1, input validation (the extension plan section 3): the pinned
 * Wycheproof and ACVP-Server tests of one parameter set, compiled into the image (orchestrator/v1_vectors.py writes
 * the table), run through the adapter's own entry points.
 *
 * Output, one line per event, each ending with ",0x<crc16>" over the text before it (the row CRC, as schema 5):
 *   #v1_begin,<i>,<source>,<tcId>
 *   #v1,<i>,<source>,<tcId>,<op>,<class>,<expect>,<entry>,<outcome>,<rc>,<out_fnv64>
 * outcome: accepted | rejected | not_expressible | wrong_output (a valid test whose output differs from the vector)
 * entry: the entry point called (kem, kem_derand, v1_encaps, v1_decaps, keygen_seed, check_pk, check_sk, verify,
 *        v1_verify) or "-" when nothing was called. out_fnv64: FNV-1a 64 of what an invalid input produced when the
 *        library accepted it (the evidence of a finding), empty otherwise.
 */
#ifndef V1_SUITE_H
#define V1_SUITE_H

#include <stddef.h>
#include <stdint.h>

#include "crypto_iface.h"

enum {
    V1_OP_ENCAPS = 0,
    V1_OP_DECAPS_SEED,
    V1_OP_DECAPS_DK,
    V1_OP_CHECK_EK,
    V1_OP_CHECK_DK,
    V1_OP_VERIFY,
    /* qualification only: the two deliberate cases each board's V1
     * qualification runs before any real vector */
    V1_OP_TEST_HANG,   /* an infinite loop: the host's timeout, then the probe's PC */
    V1_OP_TEST_CRASH   /* an undefined instruction (udf): the fault handler's #v1_fault line */
};

enum {
    V1_CLS_VALID = 0,
    V1_CLS_K1, V1_CLS_K2, V1_CLS_K3, V1_CLS_K4, V1_CLS_K4S, V1_CLS_K5, V1_CLS_K6,
    V1_CLS_D1, V1_CLS_D2, V1_CLS_D3, V1_CLS_D4, V1_CLS_D5,
    V1_CLS_EXTRA
};

typedef struct v1_test {
    const char *source;      /* "WP" or "ACVP" */
    uint32_t tcid;
    uint8_t op;              /* V1_OP_* */
    uint8_t cls;             /* V1_CLS_* */
    uint8_t expect_valid;
    const uint8_t *a; uint32_t alen;
    const uint8_t *b; uint32_t blen;
    const uint8_t *c; uint32_t clen;
    const uint8_t *d; uint32_t dlen;
} v1_test_t;

/* Defined by the generated source (orchestrator/v1_vectors.py). */
extern const char v1_alg[];
extern const unsigned v1_image, v1_images, v1_count;
extern const v1_test_t v1_tests[];

/* The first test this image runs (make V1_FIRST=n; the host resumes after a hang or a crash). */
#ifndef V1_FIRST
#define V1_FIRST 0u
#endif

/* Runs tests V1_FIRST .. v1_count-1 of the generated table; returns the number of tests whose outcome was
 * not_expressible or an interface error (0 when every test ran). */
unsigned v1_suite_run(void);

/* The fault hook the boards' default_handler calls (startup.c): prints "#v1_fault,<i>,0x<CFSR>,0x<HFSR>" with the
 * row CRC for the test running when the fault came. */
void bench_platform_fault(void);

#endif /* V1_SUITE_H */
