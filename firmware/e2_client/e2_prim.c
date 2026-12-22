/*
 * e2_prim.c - per-primitive timing of the wolfCrypt code the E2 client links.
 *
 * Measures, with the harness's cycle counter, each call alone (no TLS):
 *   x25519_keygen       wc_curve25519_make_key (fixed-base scalar mult)
 *   x25519_shared       wc_curve25519_shared_secret (variable-base)
 *   p256_verify         wc_ecc_verify_hash, SHA-256 digest precomputed
 *   mlkem768_keygen     wc_MlKemKey_MakeKey
 *   mlkem768_encaps     wc_MlKemKey_Encapsulate
 *   mlkem768_decaps     wc_MlKemKey_Decapsulate
 *   mldsa44_verify      wc_MlDsaKey_VerifyCtx, empty context, 32-byte message
 *   mldsa65_verify      likewise
 * Verification vectors come from e2_vectors.h (prim_vectors.py, deterministic
 * signatures by the TEST ONLY keys). Every result is checked: a failed
 * verify, or decaps disagreeing with encaps, makes the row's status "fail".
 *
 * Output lines (bench_emit_line):
 *   #prim_header,crypto,prim,iter,counter,elapsed,rc,status
 *   #prim,<crypto>,<prim>,<iter>,<counter>,<elapsed>,<rc>,ok|fail
 * followed by #end,<rows not ok> in main_board.c.
 */
#include "e2_prim.h"

#include <string.h>

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/wolfcrypt/curve25519.h>
#include <wolfssl/wolfcrypt/ecc.h>
#include <wolfssl/wolfcrypt/random.h>
#include <wolfssl/wolfcrypt/wc_mldsa.h>
#include <wolfssl/wolfcrypt/wc_mlkem.h>

#include "bench.h"
#include "bench_rng.h"

#include "e2_vectors.h"

#ifndef E2_CRYPTO_NAME
#define E2_CRYPTO_NAME "unknown"
#endif

static unsigned not_ok;

typedef struct {
    char buf[160];
    size_t n;
} line_t;

static void put_s(line_t *l, const char *s)
{
    while (*s != '\0' && l->n + 1u < sizeof l->buf) {
        l->buf[l->n++] = *s++;
    }
    l->buf[l->n] = '\0';
}

static void put_u(line_t *l, uint64_t v)
{
    char d[21];
    size_t k = 0;
    do {
        d[k++] = (char)('0' + (int)(v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (k > 0 && l->n + 1u < sizeof l->buf) {
        l->buf[l->n++] = d[--k];
    }
    l->buf[l->n] = '\0';
}

static void emit(const char *prim, unsigned iter, uint64_t elapsed, int rc, int ok)
{
    line_t l;
    l.n = 0;
    put_s(&l, "#prim," E2_CRYPTO_NAME ",");
    put_s(&l, prim);
    put_s(&l, ",");
    put_u(&l, iter);
    put_s(&l, ",");
    put_s(&l, bench_counter_name());
    put_s(&l, ",");
    put_u(&l, elapsed);
    put_s(&l, rc < 0 ? ",-" : ",");
    put_u(&l, (uint64_t)(rc < 0 ? -(int64_t)rc : rc));
    put_s(&l, ok ? ",ok" : ",fail");
    bench_emit_line(l.buf);
    if (!ok) {
        not_ok++;
    }
}

#define TIME(call, out_rc, out_el)            \
    do {                                      \
        uint64_t t0_ = bench_counter_now();   \
        out_rc = (call);                      \
        out_el = bench_counter_now() - t0_;   \
    } while (0)

unsigned e2_prim_run(unsigned iters, uint64_t seed)
{
    WC_RNG rng;
    unsigned i;
    int rc;
    uint64_t el;

    not_ok = 0;
    bench_emit_line("#prim_header,crypto,prim,iter,counter,elapsed,rc,status");
    bench_rng_seed(seed);
    if (wc_InitRng(&rng) != 0) {
        emit("rng_init", 0, 0, -1, 0);
        return not_ok;
    }

    for (i = 0; i < iters; i++) { /* X25519 */
        curve25519_key a, b;
        byte ss[32];
        word32 sslen = sizeof ss;
        wc_curve25519_init(&a);
        wc_curve25519_init(&b);
        TIME(wc_curve25519_make_key(&rng, 32, &a), rc, el);
        emit("x25519_keygen", i, el, rc, rc == 0);
        (void)wc_curve25519_make_key(&rng, 32, &b);
        TIME(wc_curve25519_shared_secret(&a, &b, ss, &sslen), rc, el);
        emit("x25519_shared", i, el, rc, rc == 0 && sslen == 32u);
        wc_curve25519_free(&a);
        wc_curve25519_free(&b);
    }

    for (i = 0; i < iters; i++) { /* ECDSA P-256 verify */
        ecc_key k;
        int res = 0;
        wc_ecc_init(&k);
        rc = wc_ecc_import_x963(e2_v_p256_pub, sizeof e2_v_p256_pub, &k);
        if (rc == 0) {
            TIME(wc_ecc_verify_hash(e2_v_p256_sig, sizeof e2_v_p256_sig, e2_v_p256_hash, sizeof e2_v_p256_hash,
                                    &res, &k),
                 rc, el);
        } else {
            el = 0;
        }
        emit("p256_verify", i, el, rc, rc == 0 && res == 1);
        wc_ecc_free(&k);
    }

    for (i = 0; i < iters; i++) { /* ML-KEM-768 */
        static MlKemKey key; /* large: keep it off the stack */
        static byte ct[1088];
        byte ss1[32], ss2[32];
        rc = wc_MlKemKey_Init(&key, WC_ML_KEM_768, NULL, INVALID_DEVID);
        if (rc != 0) {
            emit("mlkem768_init", i, 0, rc, 0);
            break;
        }
        TIME(wc_MlKemKey_MakeKey(&key, &rng), rc, el);
        emit("mlkem768_keygen", i, el, rc, rc == 0);
        TIME(wc_MlKemKey_Encapsulate(&key, ct, ss1, &rng), rc, el);
        emit("mlkem768_encaps", i, el, rc, rc == 0);
        TIME(wc_MlKemKey_Decapsulate(&key, ss2, ct, sizeof ct), rc, el);
        emit("mlkem768_decaps", i, el, rc, rc == 0 && memcmp(ss1, ss2, sizeof ss1) == 0);
        wc_MlKemKey_Free(&key);
    }

    {
        static const struct {
            const char *name;
            byte level;
            const unsigned char *pub, *sig;
            word32 pub_len, sig_len;
        } v[] = {
            {"mldsa44_verify", WC_ML_DSA_44, e2_v_mldsa44_pub, e2_v_mldsa44_sig, sizeof e2_v_mldsa44_pub,
             sizeof e2_v_mldsa44_sig},
            {"mldsa65_verify", WC_ML_DSA_65, e2_v_mldsa65_pub, e2_v_mldsa65_sig, sizeof e2_v_mldsa65_pub,
             sizeof e2_v_mldsa65_sig},
        };
        unsigned j;
        for (j = 0; j < sizeof v / sizeof v[0]; j++) {
            for (i = 0; i < iters; i++) {
                static wc_MlDsaKey key;
                int res = 0;
                rc = wc_MlDsaKey_Init(&key, NULL, INVALID_DEVID);
                if (rc == 0) {
                    rc = wc_MlDsaKey_SetParams(&key, v[j].level);
                }
                if (rc == 0) {
                    rc = wc_MlDsaKey_ImportPubRaw(&key, v[j].pub, v[j].pub_len);
                }
                if (rc == 0) {
                    TIME(wc_MlDsaKey_VerifyCtx(&key, v[j].sig, v[j].sig_len, NULL, 0, e2_v_msg, sizeof e2_v_msg,
                                               &res),
                         rc, el);
                } else {
                    el = 0;
                }
                emit(v[j].name, i, el, rc, rc == 0 && res == 1);
                wc_MlDsaKey_Free(&key);
            }
        }
    }
    wc_FreeRng(&rng);
    return not_ok;
}
