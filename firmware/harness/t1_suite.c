/*
 * t1_suite.c - T1's fixed-against-random timing test (t1_suite.h).
 */
#include "t1_suite.h"

#include <stddef.h>
#include <string.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_rng.h"
#include "slip.h"

/* the largest ML-KEM / ML-DSA sizes (ML-KEM-1024, ML-DSA-87) */
#define T1_MAX_PK 2592u
#define T1_MAX_SK 4896u
#define T1_MAX_CT 1568u
#define T1_MAX_SIG 4627u
#define T1_MSG 32u

static const char *const NAMES[] = {"kem_ct", "kem_key", "dsa_msg", "dsa_key", "kem_rej", "kem_null_ff", "kem_null_rr",
                                    "kem_ct_f2", "kem_rej_b0", "kem_rej_bl", "kem_rej_otherkey",
                                    "kem_rej_b0_f2", "dsa_msg_f2", "dsa_key_f2", "dsa_null_ff", "dsa_null_rr"};

int t1_test_from_name(const char *name, t1_test_t *out)
{
    for (unsigned k = 0; k < sizeof NAMES / sizeof NAMES[0]; k++) {
        if (strcmp(name, NAMES[k]) == 0) {
            *out = (t1_test_t)k;
            return 0;
        }
    }
    return -1;
}

const char *t1_test_name(t1_test_t t)
{
    return (unsigned)t < sizeof NAMES / sizeof NAMES[0] ? NAMES[t] : "?";
}

/* ---- lines, as v1_suite's ---- */
typedef struct {
    char b[200];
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

static void emit(line_t *l)
{
    static const char hx[] = "0123456789abcdef";
    uint16_t crc = slip_crc16((const uint8_t *)l->b, l->n);
    char t[8] = {',', '0', 'x', hx[(crc >> 12) & 0xfu], hx[(crc >> 8) & 0xfu], hx[(crc >> 4) & 0xfu], hx[crc & 0xfu],
                 '\0'};
    put(l, t);
    bench_emit_line(l->b);
}

/* ---- the suite's own generator (class sequence, messages): splitmix64, independent of randombytes ---- */
static uint64_t sm_state;

static uint64_t sm_next(void)
{
    uint64_t z = (sm_state += 0x9e3779b97f4a7c15ull);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
    return z ^ (z >> 31);
}

static void sm_bytes(uint8_t *p, size_t n)
{
    while (n > 0u) {
        uint64_t r = sm_next();
        for (unsigned i = 0; i < 8u && n > 0u; i++, n--) {
            *p++ = (uint8_t)(r >> (8u * i));
        }
    }
}

/* ---- buffers: the fixed inputs and the random class's (static: no stack for kilobyte keys) ---- */
static uint8_t pk_f[T1_MAX_PK], sk_f[T1_MAX_SK], ct_f[T1_MAX_CT];
static uint8_t pk_r[T1_MAX_PK], sk_r[T1_MAX_SK], ct_r[T1_MAX_CT];
static uint8_t ss[64], sig[T1_MAX_SIG], msg_f[T1_MSG], msg_r[T1_MSG];
static uint8_t ct_r2[T1_MAX_CT];  /* null B's class-0 ciphertext */

/* ---- the fixed settling sequence before every timed call (the same whichever class): both classes' inputs read in
 * one order, then T1_SETTLE_SPIN counted iterations ---- */
#ifndef T1_SETTLE_SPIN
#define T1_SETTLE_SPIN 256u
#endif
static volatile uint64_t settle_sink;

static void settle(const crypto_alg_t *a, int kem, const uint8_t **ct_sel, const uint8_t **sk_sel, const uint8_t **msg_sel)
{
    uint64_t h = 0u;
    for (unsigned i = 0; i < 2u; i++) {
        if (kem) {
            h ^= bench_fnv1a64(ct_sel[i], a->ct_bytes);
        } else {
            h ^= bench_fnv1a64(msg_sel[i], T1_MSG);
        }
        h ^= bench_fnv1a64(sk_sel[i], a->sk_bytes);
    }
    settle_sink = h;
}

static void settle_spin(void)
{
    for (volatile uint32_t i = 0; i < T1_SETTLE_SPIN; i++) {
    }
}

static int sizes_ok(const crypto_alg_t *a)
{
    return a->pk_bytes <= T1_MAX_PK && a->sk_bytes <= T1_MAX_SK && a->ct_bytes <= T1_MAX_CT &&
           a->ss_bytes <= sizeof ss && a->sig_bytes <= T1_MAX_SIG;
}

static void info(const crypto_alg_t *a, const t1_cfg_t *cfg, uint64_t overhead)
{
    line_t l = {{0}, 0u};
    put(&l, "#t1_info,");
    put(&l, cfg->alg);
    put(&l, ",");
    put(&l, a != NULL ? a->impl : "-");
    put(&l, ",");
    put(&l, t1_test_name(cfg->test));
    put(&l, ",");
    putu(&l, cfg->n);
    put(&l, ",");
    putu(&l, cfg->seed);
    put(&l, ",");
    putu(&l, overhead);
    put(&l, ",pair");  /* the pair preparation and the settling sequence (2026-11-25) */
    emit(&l);
}

/* sig_fnv: the signature's FNV-1a 64 for a signing test (the host checks it against its replay), NULL otherwise */
static void row(uint32_t k, unsigned cls, uint64_t cycles, int rc, const uint64_t *sig_fnv)
{
    static const char hx[] = "0123456789abcdef";
    line_t l = {{0}, 0u};
    put(&l, "#t1,");
    putu(&l, k);
    put(&l, ",");
    putu(&l, cls);
    put(&l, ",");
    putu(&l, cycles);
    put(&l, ",");
    puti(&l, rc);
    if (sig_fnv != NULL) {
        char t[18];
        t[0] = ',';
        for (unsigned d = 0; d < 16u; d++) {
            t[1u + d] = hx[(*sig_fnv >> (4u * (15u - d))) & 0xfu];
        }
        t[17] = '\0';
        put(&l, t);
    }
    emit(&l);
}

#if defined(T1_TABLE)
/* The signing tests' inputs screened on the host (orchestrator/t1_inputs.py: first-attempt signatures only, by the
 * replay's attempt count; the decision of 2026-11-21): the fixed key's seed, the fixed message, and the
 * random class's inputs in order (dsa_msg: messages; dsa_key: key seeds). */
extern const uint8_t t1_tab_key_xi[32];
extern const uint8_t t1_tab_msg[32];
extern const uint8_t t1_tab_random[][32];
extern const uint32_t t1_tab_count;
/* kem_key's screened keys (orchestrator/t1_inputs.py screen_kem; the decision of 2026-11-22: the random class's
 * keys to the fixed key's SampleNTT blocks per entry and total bytes): 64-byte seeds d || z, fed to the key pair */
extern const uint8_t t1_kem_fixed_seed[64];
extern const uint8_t t1_kem_seeds[][64];
extern const uint32_t t1_kem_count;
#endif

#define T1_RC_HARNESS (-0x7fff)  /* the table ran out, or a key pair did not draw exactly its 32-byte seed */

__attribute__((unused)) /* used in the table mode only */
static int keypair_from(const crypto_alg_t *a, uint8_t *pk, uint8_t *sk, const uint8_t xi[32])
{
    int rc;
    bench_rng_feed(xi, 32u);
    rc = a->sig_keypair(pk, sk);
    if (!bench_rng_feed_end()) {
        return T1_RC_HARNESS;
    }
    return rc;
}

__attribute__((unused)) /* the KEM table mode only */
static int kem_keypair_from(const crypto_alg_t *a, uint8_t *pk, uint8_t *sk, const uint8_t seed[64])
{
    int rc;
    bench_rng_feed(seed, 64u);
    rc = a->kem_keypair(pk, sk);
    if (!bench_rng_feed_end()) {
        return T1_RC_HARNESS;
    }
    return rc;
}

unsigned t1_suite_run(const t1_cfg_t *cfg)
{
    const crypto_alg_t *a = crypto_find(cfg->alg);
    const int kem = (cfg->test == T1_KEM_CT || cfg->test == T1_KEM_KEY || cfg->test == T1_KEM_REJ ||
                     cfg->test == T1_KEM_NULL_FF || cfg->test == T1_KEM_NULL_RR || cfg->test == T1_KEM_CT_F2 ||
                     cfg->test == T1_KEM_REJ_B0 || cfg->test == T1_KEM_REJ_BL || cfg->test == T1_KEM_REJ_OTHERKEY ||
                     cfg->test == T1_KEM_REJ_B0_F2);
    bench_rng_state_t timed, prep;
    unsigned failed = 0u;
    uint32_t have[2] = {0u, 0u};
    uint64_t t0, overhead;
    size_t siglen;
    int rc;

    t0 = bench_counter_now();
    overhead = bench_counter_now() - t0;
    if (a == NULL || (kem && a->kind != CRYPTO_KIND_KEM) || (!kem && a->kind != CRYPTO_KIND_SIG) || !sizes_ok(a) ||
        (unsigned)cfg->test > T1_DSA_NULL_RR) {
        info(a, cfg, overhead);
        return 1u;  /* not runnable: nothing measured */
    }
    info(a, cfg, overhead);

    sm_state = cfg->seed;
    bench_rng_seed(cfg->seed ^ 0x5431u);  /* the library's randomness: "T1" */

    /* the fixed inputs */
    if (kem) {
#if defined(T1_TABLE)
        rc = (cfg->test == T1_KEM_KEY) ? kem_keypair_from(a, pk_f, sk_f, t1_kem_fixed_seed) : a->kem_keypair(pk_f, sk_f);
#else
        rc = a->kem_keypair(pk_f, sk_f);
#endif
        if (rc == 0) {
            rc = a->kem_encaps(ct_f, ss, pk_f);
        }
        if (rc == 0 && cfg->test == T1_KEM_REJ_OTHERKEY) {  /* the unrelated key pair, made once (pk_r holds its ek) */
            rc = a->kem_keypair(pk_r, sk_r);
        }
        if (rc == 0 && (cfg->test == T1_KEM_CT_F2 || cfg->test == T1_KEM_REJ_B0_F2)) {  /* the second fixed
                                                                * ciphertext: the next encapsulation */
            rc = a->kem_encaps(ct_f, ss, pk_f);
        }
    } else {
#if defined(T1_TABLE)
        rc = keypair_from(a, pk_f, sk_f, t1_tab_key_xi);
        memcpy(msg_f, t1_tab_msg, sizeof msg_f);
#else
        rc = a->sig_keypair(pk_f, sk_f);
        sm_bytes(msg_f, sizeof msg_f);
#endif
    }
    if (rc != 0) {
        return 1u;
    }
    /* two randombytes states from here: "prep" advances (the random class's fresh inputs), "timed" is restored before
     * every timed call */
    bench_rng_save(&prep);
    bench_rng_seed(cfg->seed ^ 0x54315431u);
    bench_rng_save(&timed);

    uint32_t next_in = 0u;  /* the table's next random-class input */
    (void)next_in;
    /* the class selects only these addresses (the fixed class's entry 0, the random class's entry 1) */
    const uint8_t *ct_sel[2] = {ct_f, ct_r}, *sk_sel[2] = {sk_f, sk_f}, *pk_sel[2] = {pk_f, pk_f},
                  *msg_sel[2] = {msg_f, msg_r};
    if (cfg->test == T1_KEM_NULL_FF) {  /* null A: both classes the fixed ciphertext */
        ct_sel[1] = ct_f;
    } else if (cfg->test == T1_KEM_NULL_RR) {  /* null B: both classes a fresh ciphertext, each its own buffer */
        ct_sel[0] = ct_r2;
    } else if (cfg->test == T1_KEM_KEY) {
        sk_sel[1] = sk_r;
        pk_sel[1] = pk_r;
    } else if (cfg->test == T1_DSA_KEY || cfg->test == T1_DSA_KEY_F2) {
        sk_sel[1] = sk_r;
    }
    if (cfg->test == T1_DSA_NULL_RR) {  /* null B: both classes the fresh message */
        msg_sel[0] = msg_r;
    } else if (cfg->test != T1_DSA_MSG && cfg->test != T1_DSA_MSG_F2) {  /* null A and the others: the fixed message */
        msg_sel[1] = msg_f;
    }
    for (uint32_t k = 0; have[0] < cfg->n || have[1] < cfg->n; k++) {
        unsigned cls = (unsigned)(sm_next() & 1u);
        if (have[cls] >= cfg->n) {
            cls ^= 1u;  /* that class is full: the other one */
        }
        /* the pair preparation: the random class's next input, prepared the same way whichever class this is. It
         * consumes (keeps the advanced preparation state, the class sequence's state and the table index) only for
         * the random class, and for null B, where both classes take a fresh input; the fixed class puts them back,
         * so the random class's inputs are the sequence the earlier harness gave. */
        const unsigned consume = cls == 1u || cfg->test == T1_KEM_NULL_RR || cfg->test == T1_DSA_NULL_RR;
        const uint64_t sm_before = sm_state;
        bench_rng_state_t prep_sel[2];
        prep_sel[0] = prep;
        bench_rng_restore(&prep);
        if (cfg->test == T1_KEM_NULL_RR) {
            rc = a->kem_encaps(ct_r2, ss, pk_f);  /* null B's class-0 buffer, made in every iteration */
        } else {
            rc = 0;
        }
        if (rc == 0) {
            switch (cfg->test) {
            case T1_KEM_CT:
            case T1_KEM_CT_F2:
            case T1_KEM_NULL_RR:
            case T1_KEM_NULL_FF:  /* null A: kem_ct's random-class work, discarded by the selection */
                rc = a->kem_encaps(ct_r, ss, pk_f);
                break;
            case T1_KEM_REJ_OTHERKEY:  /* a fresh valid ciphertext for the other key: rejected under ours */
                rc = a->kem_encaps(ct_r, ss, pk_r);
                break;
            case T1_KEM_REJ_B0:  /* a fresh valid ciphertext, then one bit flipped: rejected, shaped like a real one */
            case T1_KEM_REJ_B0_F2:
            case T1_KEM_REJ_BL:
                rc = a->kem_encaps(ct_r, ss, pk_f);
                ct_r[cfg->test == T1_KEM_REJ_BL ? a->ct_bytes - 1u : 0u] ^= 0x01u;
                break;
            case T1_KEM_KEY:
#if defined(T1_TABLE)
                rc = kem_keypair_from(a, pk_r, sk_r, t1_kem_seeds[next_in < t1_kem_count ? next_in : t1_kem_count - 1u]);
#else
                rc = a->kem_keypair(pk_r, sk_r);
#endif
                if (rc == 0) {
                    rc = a->kem_encaps(ct_r, ss, pk_r);
                }
                break;
            case T1_KEM_REJ:  /* random bytes: an invalid ciphertext, the implicit-rejection path */
                sm_bytes(ct_r, a->ct_bytes);
                break;
            case T1_DSA_MSG:
            case T1_DSA_MSG_F2:
            case T1_DSA_NULL_FF:
            case T1_DSA_NULL_RR:
#if defined(T1_TABLE)
                memcpy(msg_r, t1_tab_random[next_in < t1_tab_count ? next_in : t1_tab_count - 1u], sizeof msg_r);
#else
                sm_bytes(msg_r, sizeof msg_r);
#endif
                break;
            default: /* T1_DSA_KEY, T1_DSA_KEY_F2 */
#if defined(T1_TABLE)
                rc = keypair_from(a, pk_r, sk_r, t1_tab_random[next_in < t1_tab_count ? next_in : t1_tab_count - 1u]);
#else
                rc = a->sig_keypair(pk_r, sk_r);
#endif
                break;
            }
        }
#if defined(T1_TABLE)
        if (consume && cfg->test != T1_KEM_NULL_RR &&
            next_in >= (cfg->test == T1_KEM_KEY ? t1_kem_count : t1_tab_count) &&
            (cfg->test == T1_KEM_KEY || !kem)) {
            rc = T1_RC_HARNESS;  /* the table is shorter than the run */
        }
#endif
        bench_rng_save(&prep_sel[1]);
        {
            const uint64_t sm_sel[2] = {sm_before, sm_state};
            prep = prep_sel[consume];
            sm_state = sm_sel[consume];
            next_in += consume;
        }
        if (rc != 0) {
            row(k, cls, 0u, rc, NULL);
            failed++;
            have[cls]++;
            continue;
        }
        const uint8_t *sk_use = sk_sel[cls], *ct_use = ct_sel[cls], *msg_use = msg_sel[cls], *pk_use = pk_sel[cls];
        settle(a, kem, ct_sel, sk_sel, msg_sel);
        bench_rng_restore(&timed);  /* the library's randomness for the timed call, the same every time */
        settle_spin();
        if (kem) {
            t0 = bench_counter_now();
            rc = a->kem_decaps(ss, ct_use, sk_use);
            t0 = bench_counter_now() - t0;
        } else {
            siglen = a->sig_bytes;
            t0 = bench_counter_now();
            rc = a->sig_sign(sig, &siglen, msg_use, T1_MSG, sk_use);
            t0 = bench_counter_now() - t0;
        }
        if (kem) {
#if defined(T1_TABLE)
            if (cfg->test == T1_KEM_KEY) {  /* the encapsulation key's digest: the host checks it against its key pair */
                uint64_t f = bench_fnv1a64(pk_use, a->pk_bytes);
                row(k, cls, t0, rc, &f);
            } else {
                row(k, cls, t0, rc, NULL);
            }
#else
            row(k, cls, t0, rc, NULL);
#endif
            (void)pk_use;
        } else {
            uint64_t f = bench_fnv1a64(sig, a->sig_bytes);
            row(k, cls, t0, rc, &f);
        }
        if (rc != 0) {
            failed++;
        }
        have[cls]++;
    }
    return failed;
}
