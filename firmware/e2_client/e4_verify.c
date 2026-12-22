/*
 * e4_verify.c - E4's firmware-signature verifier (stage 17, 2026-11-02): one scheme per image (Makefile E4=...).
 *
 *   e4_begin()                   before the first chunk
 *   e4_update(chunk, len)        each chunk of the 64 KiB image, in order, as it arrives
 *   e4_finish(sig, siglen)       after the last: 1 valid, 0 invalid, < 0 error
 *
 * What the board does with the image, per scheme:
 *   mldsa44        stages it (64 KiB buffer); finish: mldsa-native verify over the staged image (mu inside verify)
 *   mldsa44_extmu  streams mu = SHAKE256(tr || 0x00 0x00 || image) as it arrives (tr = SHAKE256(pk) at begin), and
 *                  stages nothing; finish: mldsa-native verify_extmu (the lattice part only)
 *   slhdsa128s     stages it; finish: slhdsa-c slh_verify (SLH-DSA-SHAKE-128s, empty context)
 *   lms            stages it; finish: wolfCrypt wc_LmsKey_Verify (L1 H10 W8, verify-only build)
 *   ecdsa          streams SHA-256 as it arrives, stages nothing; finish: wolfCrypt ECDSA P-256 over the digest
 * Every scheme also streams SHA-256 of the image (e4_image_sha256), so a run records which image it verified.
 *
 * The public key is the device's trust anchor, compiled in from ground/e4_vectors (e4_vectors.h).
 *
 * With E4_SELFTEST (on-target self-test, docs/qualification/e4_verifiers.md item 4) the image and signature are
 * compiled in: e4_selftest() verifies them (expect valid) and the signature with one bit flipped (expect invalid),
 * each under bench_measure (cycles and peak stack of the update pass and of finish, E1 style), and prints
 *   #e4test,<scheme>,<case valid|corrupt>,<op update|finish>,<result>,<cycles>,<stack bytes>
 */
#include <stdint.h>
#include <string.h>

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/wolfcrypt/sha256.h>
#include <wolfssl/wolfcrypt/sha3.h>
#if defined(E4_SCHEME_ECDSA)
#include <wolfssl/wolfcrypt/ecc.h>
#endif
#if defined(E4_SCHEME_LMS)
#include <wolfssl/wolfcrypt/wc_lms.h>
#endif
#if defined(E4_SCHEME_MLDSA44) || defined(E4_SCHEME_MLDSA44_EXTMU)
#include "mldsa_native.h"
#endif
#if defined(E4_SCHEME_SLHDSA128S)
#include "slh_dsa.h"
#endif

#include "bench.h"
#include "e4_verify.h"
#include "e4_vectors.h"

#if defined(E4_SCHEME_MLDSA44) || defined(E4_SCHEME_SLHDSA128S) || defined(E4_SCHEME_LMS)
#define E4_STAGES 1
static uint8_t stage[E4_IMAGE_BYTES];
#else
#define E4_STAGES 0
#endif

static size_t got;
static wc_Sha256 img_sha;
uint8_t e4_image_sha256[32];
#if defined(E4_SCHEME_MLDSA44_EXTMU)
static wc_Shake mu_shake;
#endif

int e4_begin(void)
{
    got = 0;
    if (wc_InitSha256(&img_sha) != 0) {
        return -1;
    }
#if defined(E4_SCHEME_MLDSA44_EXTMU)
    {
        static const uint8_t pre[2] = {0x00, 0x00}; /* pure ML-DSA, empty context: M' = 0x00 0x00 || M */
        uint8_t tr[MLDSA_TRBYTES];
        wc_Shake t;
        if (wc_InitShake256(&t, NULL, INVALID_DEVID) != 0 || wc_Shake256_Update(&t, e4_pk, sizeof e4_pk) != 0 ||
            wc_Shake256_Final(&t, tr, sizeof tr) != 0) {
            return -1;
        }
        wc_Shake256_Free(&t);
        if (wc_InitShake256(&mu_shake, NULL, INVALID_DEVID) != 0 ||
            wc_Shake256_Update(&mu_shake, tr, sizeof tr) != 0 || wc_Shake256_Update(&mu_shake, pre, sizeof pre) != 0) {
            return -1;
        }
    }
#endif
    return 0;
}

int e4_update(const uint8_t *chunk, size_t len)
{
    if (got + len > E4_IMAGE_BYTES || wc_Sha256Update(&img_sha, chunk, (word32)len) != 0) {
        return -1;
    }
#if E4_STAGES
    memcpy(stage + got, chunk, len);
#endif
#if defined(E4_SCHEME_MLDSA44_EXTMU)
    if (wc_Shake256_Update(&mu_shake, chunk, (word32)len) != 0) {
        return -1;
    }
#endif
    got += len;
    return 0;
}

int e4_finish(const uint8_t *sig, size_t siglen)
{
    if (got != E4_IMAGE_BYTES || wc_Sha256Final(&img_sha, e4_image_sha256) != 0) {
        return -1;
    }
#if defined(E4_SCHEME_MLDSA44)
    if (siglen != MLDSA44_BYTES) {
        return 0;
    }
    return mldsa44_verify(sig, stage, got, NULL, 0, e4_pk) == 0 ? 1 : 0;
#elif defined(E4_SCHEME_MLDSA44_EXTMU)
    {
        uint8_t mu[MLDSA_CRHBYTES];
        if (wc_Shake256_Final(&mu_shake, mu, sizeof mu) != 0) {
            return -1;
        }
        wc_Shake256_Free(&mu_shake);
        if (siglen != MLDSA44_BYTES) {
            return 0;
        }
        return mldsa44_verify_extmu(sig, mu, e4_pk) == 0 ? 1 : 0;
    }
#elif defined(E4_SCHEME_SLHDSA128S)
    return slh_verify(stage, got, sig, siglen, NULL, 0, e4_pk, &slh_dsa_shake_128s) == 1 ? 1 : 0;
#elif defined(E4_SCHEME_LMS)
    {
        LmsKey key;
        int ok;
        if (wc_LmsKey_Init(&key, NULL, INVALID_DEVID) != 0 || wc_LmsKey_SetLmsParm(&key, WC_LMS_PARM_L1_H10_W8) != 0 ||
            wc_LmsKey_ImportPubRaw(&key, e4_pk, sizeof e4_pk) != 0) {
            return -1;
        }
        ok = wc_LmsKey_Verify(&key, sig, (word32)siglen, stage, (word32)got) == 0;
        wc_LmsKey_Free(&key);
        return ok ? 1 : 0;
    }
#elif defined(E4_SCHEME_ECDSA)
    {
        ecc_key key;
        mp_int r, s;
        int ok = 0;
        if (siglen != 64) {
            return 0;
        }
        if (wc_ecc_init(&key) != 0 ||
            wc_ecc_import_unsigned(&key, e4_pk, e4_pk + 32, NULL, ECC_SECP256R1) != 0 ||
            mp_init_multi(&r, &s, NULL, NULL, NULL, NULL) != 0 || mp_read_unsigned_bin(&r, sig, 32) != 0 ||
            mp_read_unsigned_bin(&s, sig + 32, 32) != 0 ||
            wc_ecc_verify_hash_ex(&r, &s, e4_image_sha256, sizeof e4_image_sha256, &ok, &key) != 0) {
            ok = 0;
        }
        mp_clear(&r);
        mp_clear(&s);
        wc_ecc_free(&key);
        return ok == 1 ? 1 : 0;
    }
#else
#error "e4_verify.c: no E4 scheme (Makefile E4=mldsa44|mldsa44_extmu|slhdsa128s|lms|ecdsa)"
#endif
}

#if defined(E4_SELFTEST)
#include <stdio.h>

static const uint8_t *st_sig;
static size_t st_siglen;
static int st_rc;

static int st_update(void *unused)
{
    size_t off;
    (void)unused;
    if (e4_begin() != 0) {
        return -1;
    }
    for (off = 0; off < E4_IMAGE_BYTES; off += 1024u) { /* 1 KiB chunks, as a delivery would bring them */
        if (e4_update(e4_image + off, 1024u) != 0) {
            return -1;
        }
    }
    return 0;
}

static int st_finish(void *unused)
{
    (void)unused;
    st_rc = e4_finish(st_sig, st_siglen);
    return st_rc < 0 ? st_rc : 0;
}

/* Decimal of a 64-bit value: newlib-nano's printf has no %llu (2026-11-02: the first self-test printed "lu" and
 * shifted the next argument). */
static size_t put_dec(char *out, uint64_t v)
{
    char d[21];
    size_t k = 0, n = 0;
    do {
        d[k++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v != 0u);
    while (k > 0) {
        out[n++] = d[--k];
    }
    return n;
}

static void st_line(const char *which, const char *op, const char *result, const bench_result_t *r)
{
    char l[160];
    size_t n = (size_t)snprintf(l, sizeof l, "#e4test,%s,%s,%s,%s,", E4_SCHEME_NAME, which, op, result);
    n += put_dec(l + n, r->elapsed);
    l[n++] = ',';
    n += put_dec(l + n, r->stack_bytes);
    l[n] = '\0';
    bench_emit_line(l);
}

unsigned e4_selftest(void)
{
    static uint8_t bad[sizeof e4_sig];
    unsigned failures = 0, k;
    for (k = 0; k < 2; k++) {
        bench_result_t ru, rf;
        const char *which = k == 0 ? "valid" : "corrupt";
        memset(&ru, 0, sizeof ru);
        memset(&rf, 0, sizeof rf);
        memcpy(bad, e4_sig, sizeof bad);
        bad[sizeof bad / 2] ^= 0x01; /* one bit in the middle of the signature */
        st_sig = k == 0 ? e4_sig : bad;
        st_siglen = sizeof e4_sig;
        bench_measure(st_update, NULL, &ru);
        bench_measure(st_finish, NULL, &rf);
        st_line(which, "update", ru.rc == 0 ? "ok" : "fail", &ru);
        st_line(which, "finish", st_rc == 1 ? "valid" : st_rc == 0 ? "invalid" : "error", &rf);
        if ((k == 0 && st_rc != 1) || (k == 1 && st_rc != 0) || ru.rc != 0) {
            failures++;
        }
    }
    {
        char l[100];
        unsigned i, n = 0;
        n += (unsigned)snprintf(l + n, sizeof l - n, "#e4test_image_sha256,");
        for (i = 0; i < 32; i++) {
            n += (unsigned)snprintf(l + n, sizeof l - n, "%02x", e4_image_sha256[i]);
        }
        bench_emit_line(l);
    }
    return failures;
}
#endif
