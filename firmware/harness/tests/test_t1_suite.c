/*
 * test_t1_suite.c - T1's suite (t1_suite.c) against scripted algorithms on the host: n measurements per class,
 * interleaved; every fixed-class call sees the same input and the same library randomness, every random-class call a
 * fresh input with that same randomness (the timed call's randombytes state is restored each time); the inputs are
 * made outside the timed call; each line carries the row CRC; the sequence is reproducible from the seed.
 */
#define _POSIX_C_SOURCE 200809L  /* fileno, dup, dup2: the output capture */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_rng.h"
#include "slip.h"
#include "t1_suite.h"

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

#define MAXCALLS 512
/* what each timed call saw: its input (message or ciphertext), its key, and 8 bytes of library randomness */
static uint64_t seen_in[MAXCALLS], seen_key[MAXCALLS], seen_rnd[MAXCALLS];
static unsigned ncalls, in_timed;
/* the preparation before each timed call (the pair preparation, 2026-11-25): the library calls made since the previous
 * timed call, as a code per call (1 keypair, 2 encaps), so both classes' paths can be compared */
static uint32_t prep_code, seen_prep[MAXCALLS];

static void record(const uint8_t *in, size_t inlen, const uint8_t *key, size_t keylen)
{
    uint8_t r[8];
    randombytes(r, sizeof r);
    if (ncalls < MAXCALLS) {
        seen_in[ncalls] = bench_fnv1a64(in, inlen);
        seen_key[ncalls] = bench_fnv1a64(key, keylen);
        seen_rnd[ncalls] = bench_fnv1a64(r, sizeof r);
        seen_prep[ncalls] = prep_code;
    }
    prep_code = 0u;
    ncalls++;
}

/* scripted signature scheme: the keys are 16 random bytes; sign records what it saw */
static int s_keypair(uint8_t *pk, uint8_t *sk)
{
    prep_code = prep_code * 4u + 1u;
    randombytes(sk, 16);
    memcpy(pk, sk, 16);
    return 0;
}
static int s_sign(uint8_t *sig, size_t *siglen, const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    record(msg, msglen, sk, 16);
    memset(sig, 0, 16);
    *siglen = 16;
    return 0;
}

/* scripted KEM: encaps writes a random ciphertext; decaps records what it saw */
static int k_keypair(uint8_t *pk, uint8_t *sk)
{
    prep_code = prep_code * 4u + 1u;
    randombytes(sk, 16);
    memcpy(pk, sk, 16);
    return 0;
}
static int k_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk)
{
    prep_code = prep_code * 4u + 2u;
    randombytes(ct, 16);
    memcpy(ss, pk, 4);
    return 0;
}
static int k_decaps(uint8_t *ss, const uint8_t *ct, const uint8_t *sk)
{
    record(ct, 16, sk, 16);
    memset(ss, 0, 4);
    return 0;
}

static crypto_alg_t sig_alg = {
    .name = "TEST-SIG", .impl = "scripted", .kind = CRYPTO_KIND_SIG, .security_level = 1,
    .pk_bytes = 16, .sk_bytes = 16, .sig_bytes = 16,
    .sig_keypair = s_keypair, .sig_sign = s_sign,
};
static crypto_alg_t kem_alg = {
    .name = "TEST-KEM", .impl = "scripted", .kind = CRYPTO_KIND_KEM, .security_level = 1,
    .pk_bytes = 16, .sk_bytes = 16, .ct_bytes = 16, .ss_bytes = 4,
    .kem_keypair = k_keypair, .kem_encaps = k_encaps, .kem_decaps = k_decaps,
};
static const crypto_alg_t *const algs[] = {&sig_alg, &kem_alg};
const crypto_adapter_t crypto_adapter = {"scripted", "0000000", algs, 2};

static char out[65536];

static unsigned run_captured(const char *alg, t1_test_t test, uint32_t n, uint64_t seed)
{
    t1_cfg_t cfg = {alg, test, n, seed};
    FILE *cap = tmpfile();
    int saved = dup(1);
    unsigned r;
    ncalls = 0;
    prep_code = 0u;
    (void)in_timed;
    fflush(stdout);
    dup2(fileno(cap), 1);
    r = t1_suite_run(&cfg);
    fflush(stdout);
    dup2(saved, 1);
    close(saved);
    rewind(cap);
    size_t got = fread(out, 1, sizeof out - 1u, cap);
    out[got] = '\0';
    fclose(cap);
    return r;
}

/* the classes of the #t1 rows, in order; the count of rows; every line's CRC checked */
static unsigned classes(unsigned *cls, unsigned max, int *crc_ok)
{
    static char copy[sizeof out];
    unsigned n = 0;
    memcpy(copy, out, sizeof out);
    *crc_ok = 1;
    for (char *line = strtok(copy, "\n"); line != NULL; line = strtok(NULL, "\n")) {
        char *c = strrchr(line, ',');
        if (c == NULL || strncmp(c, ",0x", 3) != 0 ||
            strtoul(c + 3, NULL, 16) != slip_crc16((const uint8_t *)line, (size_t)(c - line))) {
            *crc_ok = 0;
        }
        unsigned k, cl;
        if (sscanf(line, "#t1,%u,%u,", &k, &cl) == 2 && n < max) {
            CHECK(k == n);
            cls[n++] = cl;
        }
    }
    return n;
}

static void check_test(const char *alg, t1_test_t test, int key_varies, int in_varies)
{
    enum { N = 40 };
    unsigned cls[2 * N + 8], n, n0 = 0, n1 = 0;
    int crc_ok;
    uint64_t f_in = 0, f_key = 0, f_rnd = 0;
    int f_set = 0, r_in_differs = 0, r_key_differs = 0, rnd_same = 1;

    CHECK(run_captured(alg, test, N, 99u) == 0u);
    n = classes(cls, sizeof cls / sizeof cls[0], &crc_ok);
    CHECK(crc_ok);
    CHECK(n == 2u * N && ncalls == 2u * N);
    CHECK(strstr(out, "#t1_info,") != NULL && strstr(out, t1_test_name(test)) != NULL);
    for (unsigned k = 0; k < n && k < MAXCALLS; k++) {
        if (k > 0 && seen_rnd[k] != seen_rnd[0]) {
            rnd_same = 0;
        }
        if (cls[k] == 0u) {
            n0++;
            if (!f_set) {
                f_in = seen_in[k];
                f_key = seen_key[k];
                f_rnd = seen_rnd[k];
                f_set = 1;
            }
            CHECK(seen_in[k] == f_in && seen_key[k] == f_key && seen_rnd[k] == f_rnd);
        } else {
            n1++;
            if (f_set && seen_in[k] != f_in) {
                r_in_differs++;
            }
            if (f_set && seen_key[k] != f_key) {
                r_key_differs++;
            }
        }
    }
    CHECK(n0 == N && n1 == N);
    /* the same preparation before every timed call, either class (rows 1 on: row 0 follows the fixed inputs' set-up) */
    for (unsigned k = 2; k < n && k < MAXCALLS; k++) {
        CHECK(seen_prep[k] == seen_prep[1]);
    }
    /* every random-class input fresh: no two random-class calls saw the same input (or key, for the key tests) */
    if (in_varies || key_varies) {
        for (unsigned i = 0; i < n && i < MAXCALLS; i++) {
            for (unsigned j = i + 1u; j < n && j < MAXCALLS; j++) {
                if (cls[i] == 1u && cls[j] == 1u) {
                    CHECK(in_varies ? seen_in[i] != seen_in[j] : seen_key[i] != seen_key[j]);
                }
            }
        }
    }
    CHECK(rnd_same);  /* every timed call drew the same library randomness */
    if (in_varies) {
        CHECK(r_in_differs > 0);
    } else {
        CHECK(r_in_differs == 0);
    }
    if (key_varies) {
        CHECK(r_key_differs > 0);
    } else {
        CHECK(r_key_differs == 0);
    }
    /* interleaved: neither class comes as one block */
    {
        unsigned switches = 0;
        for (unsigned k = 1; k < n; k++) {
            switches += cls[k] != cls[k - 1];
        }
        CHECK(switches > 10u);
    }
}

int main(void)
{
    bench_platform_init();
    bench_init();

    check_test("TEST-SIG", T1_DSA_MSG, 0, 1);
    check_test("TEST-SIG", T1_DSA_KEY, 1, 0);
    check_test("TEST-KEM", T1_KEM_CT, 0, 1);
    check_test("TEST-KEM", T1_KEM_KEY, 1, 1);
    check_test("TEST-KEM", T1_KEM_REJ, 0, 1);
    check_test("TEST-KEM", T1_KEM_CT_F2, 0, 1);
    check_test("TEST-KEM", T1_KEM_REJ_B0, 0, 1);
    check_test("TEST-KEM", T1_KEM_REJ_BL, 0, 1);
    check_test("TEST-KEM", T1_KEM_REJ_OTHERKEY, 0, 1);
    check_test("TEST-KEM", T1_KEM_REJ_B0_F2, 0, 1);
    check_test("TEST-SIG", T1_DSA_MSG_F2, 0, 1);
    check_test("TEST-SIG", T1_DSA_KEY_F2, 1, 0);
    {   /* signing null A: both classes the fixed message and key; null B: every call a fresh message */
        enum { N = 40 };
        unsigned cls[2 * N + 8], n, same = 0;
        int crc_ok;
        CHECK(run_captured("TEST-SIG", T1_DSA_NULL_FF, N, 7u) == 0u);
        n = classes(cls, sizeof cls / sizeof cls[0], &crc_ok);
        CHECK(crc_ok && n == 2u * N);
        for (unsigned k = 1; k < n; k++) {
            CHECK(seen_in[k] == seen_in[0] && seen_key[k] == seen_key[0]);
            CHECK(k < 2u || seen_prep[k] == seen_prep[1]);
        }
        CHECK(run_captured("TEST-SIG", T1_DSA_NULL_RR, N, 7u) == 0u);
        n = classes(cls, sizeof cls / sizeof cls[0], &crc_ok);
        CHECK(crc_ok && n == 2u * N);
        for (unsigned i = 0; i < n; i++) {
            CHECK(seen_key[i] == seen_key[0]);
            for (unsigned j = i + 1u; j < n; j++) {
                same += seen_in[i] == seen_in[j];
            }
        }
        CHECK(same == 0u);
    }
    {   /* null A: both classes see the fixed input (and the same key); class 1 still ran an encapsulation */
        enum { N = 40 };
        unsigned cls[2 * N + 8], n;
        int crc_ok;
        CHECK(run_captured("TEST-KEM", T1_KEM_NULL_FF, N, 7u) == 0u);
        n = classes(cls, sizeof cls / sizeof cls[0], &crc_ok);
        CHECK(crc_ok && n == 2u * N);
        for (unsigned k = 1; k < n; k++) {
            CHECK(seen_in[k] == seen_in[0] && seen_key[k] == seen_key[0]);
            CHECK(k < 2u || seen_prep[k] == seen_prep[1]);
        }
    }
    {   /* null B: every call, either class, a fresh ciphertext */
        enum { N = 40 };
        unsigned cls[2 * N + 8], n, same = 0;
        int crc_ok;
        CHECK(run_captured("TEST-KEM", T1_KEM_NULL_RR, N, 7u) == 0u);
        n = classes(cls, sizeof cls / sizeof cls[0], &crc_ok);
        CHECK(crc_ok && n == 2u * N);
        for (unsigned k = 1; k < n; k++) {
            same += seen_in[k] == seen_in[k - 1];
            CHECK(k < 2u || seen_prep[k] == seen_prep[1]);
        }
        CHECK(same == 0u);
    }
    {   /* the second fixed ciphertext differs from kem_ct's */
        uint64_t f1, f2;
        (void)run_captured("TEST-KEM", T1_KEM_CT, 4, 9u);
        f1 = seen_in[0];
        for (unsigned k = 0; k < 8u; k++) {
            if (strstr(out, "#t1,") != NULL) { break; }
        }
        {
            unsigned cls[16]; int ok; unsigned n = classes(cls, 16, &ok);
            for (unsigned k = 0; k < n; k++) { if (cls[k] == 0u) { f1 = seen_in[k]; break; } }
        }
        (void)run_captured("TEST-KEM", T1_KEM_CT_F2, 4, 9u);
        {
            unsigned cls[16]; int ok; unsigned n = classes(cls, 16, &ok);
            f2 = 0;
            for (unsigned k = 0; k < n; k++) { if (cls[k] == 0u) { f2 = seen_in[k]; break; } }
        }
        CHECK(f1 != f2);
        /* kem_rej_b0_f2's fixed ciphertext is kem_ct_f2's (the second encapsulation), kem_rej_b0's is kem_ct's */
        {
            uint64_t g1 = 0, g2 = 0;
            unsigned cls[16]; int ok; unsigned n;
            (void)run_captured("TEST-KEM", T1_KEM_REJ_B0, 4, 9u);
            n = classes(cls, 16, &ok);
            for (unsigned k = 0; k < n; k++) { if (cls[k] == 0u) { g1 = seen_in[k]; break; } }
            (void)run_captured("TEST-KEM", T1_KEM_REJ_B0_F2, 4, 9u);
            n = classes(cls, 16, &ok);
            for (unsigned k = 0; k < n; k++) { if (cls[k] == 0u) { g2 = seen_in[k]; break; } }
            CHECK(g1 == f1 && g2 == f2);
        }
    }

    /* reproducible from the seed: the same class sequence twice, another with another seed */
    {
        static char first[sizeof out];
        (void)run_captured("TEST-SIG", T1_DSA_MSG, 20, 5u);
        memcpy(first, out, sizeof out);
        (void)run_captured("TEST-SIG", T1_DSA_MSG, 20, 5u);
        unsigned a[64], b[64], na, nb;
        int ok;
        memcpy(out, first, sizeof out);
        na = classes(a, 64, &ok);
        (void)run_captured("TEST-SIG", T1_DSA_MSG, 20, 5u);
        nb = classes(b, 64, &ok);
        CHECK(na == nb && memcmp(a, b, na * sizeof a[0]) == 0);
        (void)run_captured("TEST-SIG", T1_DSA_MSG, 20, 6u);
        nb = classes(b, 64, &ok);
        CHECK(na == nb && memcmp(a, b, na * sizeof a[0]) != 0);
    }

    /* the feed (bench_rng.h): exactly the fed bytes, over one or more calls */
    {
        static const uint8_t seed[64] = {1, 2, 3};
        uint8_t o[96];
        bench_rng_feed(seed, 64u);
        randombytes(o, 32u);
        randombytes(o + 32, 32u);
        CHECK(bench_rng_feed_end() == 1 && memcmp(o, seed, 64u) == 0);
        bench_rng_feed(seed, 64u);
        randombytes(o, 32u);
        CHECK(bench_rng_feed_end() == 0);  /* under-drawn */
        bench_rng_feed(seed, 64u);
        randombytes(o, 96u);
        CHECK(bench_rng_feed_end() == 0);  /* past the end */
    }

    /* a test of the wrong kind for the algorithm: nothing measured, a non-zero return */
    CHECK(run_captured("TEST-KEM", T1_DSA_MSG, 4, 1u) != 0u && strstr(out, "#t1,") == NULL);
    CHECK(t1_test_from_name("dsa_key", &(t1_test_t){T1_KEM_CT}) == 0);

    if (failures) {
        fprintf(stderr, "test_t1_suite: %d failure(s)\n", failures);
        return 1;
    }
    fprintf(stderr, "test_t1_suite: ok\n");
    return 0;
}
