/*
 * v1_suite.c - V1, input validation: runs the generated table (v1_suite.h) through the adapter's entry points.
 *
 * The rule: an input of the parameter set's own lengths goes through the
 * library's ordinary call; an input of another length, a non-empty context, a seed or a separate check needs the
 * adapter's optional V1 entry and capability bit (crypto_iface.h). Without them the row says not_expressible and
 * nothing is called. No length or value is checked here: only the library decides.
 */
#include <string.h>

#include "bench.h"
#include "slip.h"
#include "v1_suite.h"

#define V1_BUF 4096u  /* the largest key or ciphertext V1 writes (ML-KEM-1024 sk: 3168); vector inputs (signatures
                       * up to 4627 bytes) are passed from the table, never copied */

static uint8_t buf_pk[V1_BUF], buf_sk[V1_BUF], buf_ct[V1_BUF], buf_ss[64];
static const char *const OPS[] = {"encaps", "decaps_seed", "decaps_dk", "check_ek", "check_dk", "verify",
                                  "test_hang", "test_crash"};

/* the test now running, for the fault hook */
static volatile unsigned v1_current;
static const char *const CLS[] = {"valid", "K1", "K2", "K3", "K4", "K4s", "K5", "K6",
                                  "D1", "D2", "D3", "D4", "D5", "extra"};

typedef struct {
    char b[320];
    size_t n;
} line_t;

static void put(line_t *l, const char *s)
{
    while (*s != '\0' && l->n + 1u < sizeof l->b) {
        l->b[l->n++] = *s++;
    }
    l->b[l->n] = '\0';
}

static void putu(line_t *l, uint64_t v)
{
    char t[24];
    int i = 0;
    do {
        t[i++] = (char)('0' + (v % 10u));
        v /= 10u;
    } while (v != 0u && i < 23);
    while (i > 0 && l->n + 1u < sizeof l->b) {
        l->b[l->n++] = t[--i];
    }
    l->b[l->n] = '\0';
}

static void puti(line_t *l, int v)
{
    if (v < 0) {
        put(l, "-");
        putu(l, (uint64_t)(-(int64_t)v));
    } else {
        putu(l, (uint64_t)v);
    }
}

static void puthex(line_t *l, uint64_t v, unsigned digits)
{
    static const char hx[] = "0123456789abcdef";
    char t[17];
    for (unsigned k = 0; k < digits; k++) {
        t[digits - 1u - k] = hx[(v >> (4u * k)) & 0xfu];
    }
    t[digits] = '\0';
    put(l, t);
}

/* the row CRC (schema 5's), then the line out */
static void emit(line_t *l)
{
    uint16_t crc = slip_crc16((const uint8_t *)l->b, l->n);
    put(l, ",0x");
    puthex(l, crc, 4u);
    bench_emit_line(l->b);
}

static void begin(unsigned i, const v1_test_t *t)
{
    line_t l = {{0}, 0u};
    put(&l, "#v1_begin,");
    putu(&l, i);
    put(&l, ",");
    put(&l, t->source);
    put(&l, ",");
    putu(&l, t->tcid);
    emit(&l);
}

static void row(unsigned i, const v1_test_t *t, const char *entry, const char *outcome, int rc, const uint8_t *out,
                size_t outlen)
{
    line_t l = {{0}, 0u};
    put(&l, "#v1,");
    putu(&l, i);
    put(&l, ",");
    put(&l, t->source);
    put(&l, ",");
    putu(&l, t->tcid);
    put(&l, ",");
    put(&l, OPS[t->op]);
    put(&l, ",");
    put(&l, CLS[t->cls]);
    put(&l, ",");
    put(&l, t->expect_valid ? "valid" : "invalid");
    put(&l, ",");
    put(&l, entry);
    put(&l, ",");
    put(&l, outcome);
    put(&l, ",");
    puti(&l, rc);
    put(&l, ",");
    if (out != NULL && outlen > 0u) {
        puthex(&l, bench_fnv1a64(out, outlen), 16u);
    }
    emit(&l);
}

/* the outcome of a call: rejected (rc != 0), accepted, or, for a valid test with an expected output, wrong_output */
static void outcome(unsigned i, const v1_test_t *t, const char *entry, int rc, const uint8_t *out, size_t outlen,
                    const uint8_t *want, size_t wantlen)
{
    if (rc == CRYPTO_V1_RC_HARNESS) {
        row(i, t, entry, "harness_error", rc, NULL, 0u);
    } else if (rc != 0) {
        row(i, t, entry, "rejected", rc, NULL, 0u);
    } else if (!t->expect_valid) {
        row(i, t, entry, "accepted", rc, out, outlen);  /* a finding: its output is the evidence */
    } else if (wantlen > 0u && (wantlen != outlen || memcmp(out, want, wantlen) != 0)) {
        row(i, t, entry, "wrong_output", rc, out, outlen);
    } else {
        row(i, t, entry, "accepted", rc, NULL, 0u);
    }
}

static unsigned not_expressible(unsigned i, const v1_test_t *t)
{
    row(i, t, "-", "not_expressible", 0, NULL, 0u);
    return 1u;
}

/* encapsulation with the vector's coins: the ordinary derandomised call at the parameter set's length, the V1 entry
 * (with the length) otherwise */
static int encaps(const crypto_alg_t *a, const uint8_t *ek, size_t eklen, const uint8_t *coins, const char **entry)
{
    if (eklen == a->pk_bytes && a->kem_encaps_derand != NULL) {
        *entry = "kem_derand";
        return a->kem_encaps_derand(buf_ct, buf_ss, ek, coins);
    }
    if (a->v1_kem_encaps != NULL && (eklen == a->pk_bytes || (a->v1_caps & CRYPTO_V1_CAP_PKLEN))) {
        *entry = a->v1_kem_encaps_name != NULL ? a->v1_kem_encaps_name : "v1_encaps";
        return a->v1_kem_encaps(buf_ct, buf_ss, ek, eklen, coins);
    }
    *entry = NULL;
    return 0;
}

static int decaps(const crypto_alg_t *a, const uint8_t *ct, size_t ctlen, const uint8_t *sk, size_t sklen,
                  const char **entry)
{
    if (ctlen == a->ct_bytes && sklen == a->sk_bytes && a->kem_decaps != NULL) {
        *entry = "kem";
        return a->kem_decaps(buf_ss, ct, sk);
    }
    if (a->v1_kem_decaps != NULL && (ctlen == a->ct_bytes || (a->v1_caps & CRYPTO_V1_CAP_CTLEN)) &&
        (sklen == a->sk_bytes || (a->v1_caps & CRYPTO_V1_CAP_SKLEN))) {
        *entry = "v1_decaps";
        return a->v1_kem_decaps(buf_ss, ct, ctlen, sk, sklen);
    }
    *entry = NULL;
    return 0;
}

/* The library's separate key checks, where it has them:
 *
 * one more row for the test, under the check's own length rule, as the KEM call's. Called for every operation that
 * takes the key under test: encaps and check_ek (ek), decaps_dk and check_dk (dk).
 */
static void check_pk_row(const crypto_alg_t *a, unsigned i, const v1_test_t *t)
{
    if (a->v1_kem_check_pk != NULL) {
        if (t->alen == a->pk_bytes || (a->v1_caps & CRYPTO_V1_CAP_PKLEN)) {
            int rc = a->v1_kem_check_pk(t->a, t->alen);
            outcome(i, t, "check_pk", rc, t->a, t->alen, NULL, 0u);
        } else {
            row(i, t, "check_pk", "not_expressible", 0, NULL, 0u);
        }
    }
}

static void check_sk_row(const crypto_alg_t *a, unsigned i, const v1_test_t *t)
{
    if (a->v1_kem_check_sk != NULL) {
        if (t->alen == a->sk_bytes || (a->v1_caps & CRYPTO_V1_CAP_SKLEN)) {
            int rc = a->v1_kem_check_sk(t->a, t->alen);
            outcome(i, t, "check_sk", rc, t->a, t->alen, NULL, 0u);
        } else {
            row(i, t, "check_sk", "not_expressible", 0, NULL, 0u);
        }
    }
}

/* An empty field reaches the library as a valid pointer with length 0, as an application passes an empty message or
 * context, never as NULL. */

static const uint8_t v1_empty[1];

static const v1_test_t *nonnull(const v1_test_t *t, v1_test_t *copy)
{
    *copy = *t;
    if (copy->a == NULL) copy->a = v1_empty;
    if (copy->b == NULL) copy->b = v1_empty;
    if (copy->c == NULL) copy->c = v1_empty;
    if (copy->d == NULL) copy->d = v1_empty;
    return copy;
}

static unsigned run_one(const crypto_alg_t *a, unsigned i, const v1_test_t *t)
{
    static const uint8_t zero_coins[CRYPTO_KEM_ENCAPS_COINS] = {0};
    const char *entry = NULL;
    int rc;
    switch (t->op) {
    case V1_OP_ENCAPS:
        if (t->blen != CRYPTO_KEM_ENCAPS_COINS) {
            return not_expressible(i, t);
        }
        rc = encaps(a, t->a, t->alen, t->b, &entry);
        if (entry == NULL) {
            return not_expressible(i, t);
        }
        if (rc == 0 && t->expect_valid && t->clen > 0u && memcmp(buf_ct, t->c, t->clen) != 0) {
            row(i, t, entry, "wrong_output", rc, buf_ct, a->ct_bytes);
        } else {
            outcome(i, t, entry, rc, buf_ss, a->ss_bytes, t->d, t->dlen);
        }
        check_pk_row(a, i, t);
        return 0u;
    case V1_OP_DECAPS_SEED:
        if (t->alen == CRYPTO_KEM_KEYGEN_COINS && a->kem_keypair_derand != NULL) {
            entry = "keygen_derand";
            rc = a->kem_keypair_derand(buf_pk, buf_sk, t->a);
        } else if (a->v1_kem_keypair_seed != NULL &&
                   (t->alen == CRYPTO_KEM_KEYGEN_COINS || (a->v1_caps & CRYPTO_V1_CAP_SEEDLEN))) {
            entry = "keygen_seed";
            rc = a->v1_kem_keypair_seed(buf_pk, buf_sk, t->a, t->alen);
        } else {
            return not_expressible(i, t);
        }
        if (rc != 0) {
            row(i, t, entry, "rejected", rc, NULL, 0u);
            return 0u;
        }
        if (!t->expect_valid && t->blen == a->ct_bytes) {
            /* the invalid part was the seed and the library made a key pair from it: a finding */
            row(i, t, entry, "accepted", rc, buf_pk, a->pk_bytes);
            return 0u;
        }
        rc = decaps(a, t->b, t->blen, buf_sk, a->sk_bytes, &entry);
        if (entry == NULL) {
            return not_expressible(i, t);
        }
        outcome(i, t, entry, rc, buf_ss, a->ss_bytes, t->d, t->dlen);
        return 0u;
    case V1_OP_DECAPS_DK:
        rc = decaps(a, t->b, t->blen, t->a, t->alen, &entry);
        if (entry == NULL) {
            not_expressible(i, t);
        } else {
            outcome(i, t, entry, rc, buf_ss, a->ss_bytes, t->d, t->dlen);
        }
        check_sk_row(a, i, t);
        return 0u;
    case V1_OP_CHECK_EK:
        /* the KEM call (does encapsulation refuse the key?), then the separate check where the library has one */
        rc = encaps(a, t->a, t->alen, zero_coins, &entry);
        if (entry == NULL) {
            not_expressible(i, t);
        } else {
            outcome(i, t, entry, rc, buf_ct, a->ct_bytes, NULL, 0u);
        }
        check_pk_row(a, i, t);
        return 0u;
    case V1_OP_CHECK_DK:
        /* a ciphertext for the matching ek, then decapsulation with the dk under test, then the separate check */
        rc = encaps(a, t->b, t->blen, zero_coins, &entry);
        if (entry == NULL || rc != 0) {
            row(i, t, entry == NULL ? "-" : entry, entry == NULL ? "not_expressible" : "rejected", rc, NULL, 0u);
        } else {
            memcpy(buf_pk, buf_ct, a->ct_bytes);
            rc = decaps(a, buf_pk, a->ct_bytes, t->a, t->alen, &entry);
            if (entry == NULL) {
                not_expressible(i, t);
            } else {
                outcome(i, t, entry, rc, buf_ss, a->ss_bytes, NULL, 0u);
            }
        }
        check_sk_row(a, i, t);
        return 0u;
    case V1_OP_TEST_HANG:
        for (;;) {  /* deliberate: the host's timeout and the probe's PC must name this test */
            __asm volatile("" ::: "memory");
        }
    case V1_OP_TEST_CRASH:
        /* deliberate: an undefined instruction, which faults on every Cortex-M (a write to address 0 need not: on the
         * STM32s it is the flash alias, where a plain write sets an error flag without a fault) */
#if defined(__arm__)
        __asm volatile("udf #0" ::: "memory");
#else
        __builtin_trap();  /* the host build (tests): the same deliberate fault */
#endif
        row(i, t, "-", "no_fault", 0, NULL, 0u);  /* reached only if no fault came */
        return 1u;
    case V1_OP_VERIFY:
        /* the signature's length goes to the library as given: only the capability bit decides whether a length
         * other than the parameter set's can be expressed, never a comparison here */
        if (t->alen == a->pk_bytes && t->clen == 0u && a->sig_verify != NULL &&
            (t->dlen == a->sig_bytes || (a->v1_caps & CRYPTO_V1_CAP_SIGLEN))) {
            rc = a->sig_verify(t->d, t->dlen, t->b, t->blen, t->a);
            outcome(i, t, "verify", rc, NULL, 0u, NULL, 0u);
            return 0u;
        }
        if (a->v1_sig_verify != NULL && (t->alen == a->pk_bytes || (a->v1_caps & CRYPTO_V1_CAP_PKLEN)) &&
            (t->dlen == a->sig_bytes || (a->v1_caps & CRYPTO_V1_CAP_SIGLEN)) &&
            (t->clen == 0u || (a->v1_caps & CRYPTO_V1_CAP_CTX)) &&
            (t->clen <= 255u || (a->v1_caps & CRYPTO_V1_CAP_CTX_LONG))) {
            rc = a->v1_sig_verify(t->d, t->dlen, t->b, t->blen, t->c, t->clen, t->a, t->alen);
            outcome(i, t, "v1_verify", rc, NULL, 0u, NULL, 0u);
            return 0u;
        }
        return not_expressible(i, t);
    default:
        return not_expressible(i, t);
    }
}

unsigned v1_suite_run(void)
{
    const crypto_alg_t *a = crypto_find(v1_alg);
    unsigned n = 0;
    line_t l = {{0}, 0u};
    put(&l, "#v1_info,");
    put(&l, v1_alg);
    put(&l, ",");
    put(&l, crypto_adapter.name);
    put(&l, ",");
    putu(&l, v1_image);
    put(&l, ",");
    putu(&l, v1_images);
    put(&l, ",");
    putu(&l, v1_count);
    put(&l, ",");
    putu(&l, V1_FIRST);
    put(&l, ",");
    putu(&l, a != NULL ? a->v1_caps : 0u);
    emit(&l);
    if (a == NULL) {
        return v1_count;
    }
    v1_test_t cur;
    for (unsigned i = V1_FIRST; i < v1_count; i++) {
        v1_current = i;
        begin(i, &v1_tests[i]);
        n += run_one(a, i, nonnull(&v1_tests[i], &cur));
    }
    return n;
}

/* Cortex-M fault status: CFSR (MMFSR, BFSR, UFSR) and HFSR (ARMv7-M / ARMv8-M SCB) */
#define SCB_CFSR (*(volatile uint32_t *)0xE000ED28u)
#define SCB_HFSR (*(volatile uint32_t *)0xE000ED2Cu)

void bench_platform_fault(void)
{
    line_t l = {{0}, 0u};
    put(&l, "#v1_fault,");
    putu(&l, v1_current);
    put(&l, ",0x");
    puthex(&l, SCB_CFSR, 8u);
    put(&l, ",0x");
    puthex(&l, SCB_HFSR, 8u);
    emit(&l);
}
