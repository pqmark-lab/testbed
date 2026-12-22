/*
 * e4_sign.c - the E4 test vectors (stage 17, 2026-11-02): one 64 KiB image and its signatures with the four
 * schemes, host only. Deterministic: the image is SHAKE256 of a seed string, each key comes from its own seed, and
 * every signature is deterministic (ML-DSA with rnd = 0, SLH-DSA without addrnd, LMS and ECDSA from wolfCrypt's Hash
 * DRBG seeded by e4_seed()). NOT CRYPTOGRAPHIC KEYS: test vectors only; the seeds are in the output.
 *
 *   e4_sign <out-dir> [seed]
 *
 * Writes <out-dir>/image.hex (65536 bytes), and per scheme <scheme>_pk.hex, <scheme>_sig.hex: mldsa44, slhdsa128s,
 * lms, ecdsa; mldsa44_mu.hex (mu = SHAKE256(tr || M', 64), M' = 0x00 0x00 || image: what the board computes for
 * verify_extmu); vectors.txt (sizes, SHA-256s, seeds, the library commits). Each signature is verified here before
 * it is written; a failure exits 1 and writes nothing more.
 *
 * Libraries (pinned): mldsa-native (ML-DSA-44), slhdsa-c (SLH-DSA-SHAKE-128s), wolfCrypt in libs/wolfssl (LMS
 * L1 H10 W8, ECDSA P-256, SHA-256, SHAKE256).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/wolfcrypt/ecc.h>
#include <wolfssl/wolfcrypt/random.h>
#include <wolfssl/wolfcrypt/sha256.h>
#include <wolfssl/wolfcrypt/sha3.h>
#include <wolfssl/wolfcrypt/wc_lms.h>

#include "mldsa_native.h"
#include "slh_dsa.h"

#define IMAGE_BYTES 65536u

static uint64_t g_seed = 1;
static uint64_t g_seed_ctr;

/* The DRBG's seed: SHAKE256("pqc-testbed e4 drbg" || seed || counter). Deterministic, NOT a cryptographic seed. */
int e4_seed(unsigned char *out, unsigned int sz)
{
    wc_Shake s;
    char tag[64];
    int n = snprintf(tag, sizeof tag, "pqc-testbed e4 drbg %llu %llu", (unsigned long long)g_seed,
                     (unsigned long long)g_seed_ctr++);
    if (wc_InitShake256(&s, NULL, INVALID_DEVID) != 0 || wc_Shake256_Update(&s, (const byte *)tag, (word32)n) != 0 ||
        wc_Shake256_Final(&s, out, sz) != 0) {
        return -1;
    }
    wc_Shake256_Free(&s);
    return 0;
}

static int shake256(const char *tag, uint8_t *out, size_t outlen)
{
    wc_Shake s;
    char t[96];
    int n = snprintf(t, sizeof t, "%s %llu", tag, (unsigned long long)g_seed);
    if (wc_InitShake256(&s, NULL, INVALID_DEVID) != 0 || wc_Shake256_Update(&s, (const byte *)t, (word32)n) != 0 ||
        wc_Shake256_Final(&s, out, (word32)outlen) != 0) {
        return -1;
    }
    wc_Shake256_Free(&s);
    return 0;
}

static const char *g_dir;
static FILE *g_info;

static int write_hex(const char *name, const uint8_t *b, size_t n)
{
    char path[512];
    FILE *f;
    size_t i;
    snprintf(path, sizeof path, "%s/%s.hex", g_dir, name);
    f = fopen(path, "w");
    if (f == NULL) {
        perror(path);
        return -1;
    }
    for (i = 0; i < n; i++) {
        fprintf(f, "%02x%s", b[i], (i % 32u == 31u || i + 1 == n) ? "\n" : "");
    }
    fclose(f);
    {
        uint8_t h[32];
        wc_Sha256Hash(b, (word32)n, h);
        fprintf(g_info, "%-14s %7zu bytes  sha256 ", name, n);
        for (i = 0; i < 32; i++) {
            fprintf(g_info, "%02x", h[i]);
        }
        fprintf(g_info, "\n");
    }
    return 0;
}

static int fail(const char *what)
{
    fprintf(stderr, "e4_sign: %s\n", what);
    return 1;
}

/* ---- LMS: the private key lives in memory (wolfCrypt's write/read callbacks) ---- */
static uint8_t lms_priv[128];
static word32 lms_priv_len;

static int lms_write(const byte *priv, word32 len, void *ctx)
{
    (void)ctx;
    if (len > sizeof lms_priv) {
        return WC_LMS_RC_WRITE_FAIL;
    }
    memcpy(lms_priv, priv, len);
    lms_priv_len = len;
    return WC_LMS_RC_SAVED_TO_NV_MEMORY;
}

static int lms_read(byte *priv, word32 len, void *ctx)
{
    (void)ctx;
    if (len != lms_priv_len) {
        return WC_LMS_RC_READ_FAIL;
    }
    memcpy(priv, lms_priv, len);
    return WC_LMS_RC_READ_TO_MEMORY;
}

int main(int argc, char **argv)
{
    static uint8_t image[IMAGE_BYTES];
    static uint8_t mpk[MLDSA44_PUBLICKEYBYTES], msk[MLDSA44_SECRETKEYBYTES], msig[MLDSA44_BYTES];
    static uint8_t ssig[7856];
    uint8_t seed32[32], rnd[MLDSA_RNDBYTES] = {0}, pre[MLD_DOMAIN_SEPARATION_MAX_BYTES], mu[MLDSA_CRHBYTES];
    uint8_t spk[32], ssk[64];
    size_t prelen, slen;
    char path[512];
    WC_RNG rng;

    if (argc < 2) {
        fprintf(stderr, "usage: e4_sign <out-dir> [seed]\n");
        return 2;
    }
    g_dir = argv[1];
    if (argc > 2) {
        g_seed = strtoull(argv[2], NULL, 10);
    }
    snprintf(path, sizeof path, "%s/vectors.txt", g_dir);
    g_info = fopen(path, "w");
    if (g_info == NULL) {
        perror(path);
        return 1;
    }
    fprintf(g_info, "E4 vectors (ground/e4_sign), seed %llu. NOT CRYPTOGRAPHIC KEYS: deterministic test vectors.\n"
                    "image = SHAKE256(\"pqc-testbed e4 image <seed>\", 65536)\n",
            (unsigned long long)g_seed);

    /* the image */
    if (shake256("pqc-testbed e4 image", image, sizeof image) != 0 || write_hex("image", image, sizeof image) != 0) {
        return fail("image");
    }

    /* ML-DSA-44 (mldsa-native): keypair_internal from a seed; deterministic sign over M' = 0x00 0x00 || image */
    if (shake256("pqc-testbed e4 mldsa44 keygen", seed32, sizeof seed32) != 0 ||
        mldsa44_keypair_internal(mpk, msk, seed32) != 0) {
        return fail("ML-DSA-44 keygen");
    }
    prelen = mldsa44_prepare_domain_separation_prefix(pre, NULL, 0, NULL, 0, MLD_PREHASH_NONE);
    if (mldsa44_signature_internal(msig, image, sizeof image, pre, prelen, rnd, msk, 0) != 0 ||
        mldsa44_verify(msig, image, sizeof image, NULL, 0, mpk) != 0) {
        return fail("ML-DSA-44 sign/verify");
    }
    {   /* mu = SHAKE256(tr || M', 64), tr = SHAKE256(pk, 64): what the board computes while the image streams in */
        uint8_t tr[MLDSA_TRBYTES];
        wc_Shake s;
        if (wc_Shake256Hash(mpk, sizeof mpk, tr, sizeof tr) != 0 || wc_InitShake256(&s, NULL, INVALID_DEVID) != 0 ||
            wc_Shake256_Update(&s, tr, sizeof tr) != 0 || wc_Shake256_Update(&s, pre, (word32)prelen) != 0 ||
            wc_Shake256_Update(&s, image, sizeof image) != 0 || wc_Shake256_Final(&s, mu, sizeof mu) != 0) {
            return fail("ML-DSA-44 mu");
        }
        wc_Shake256_Free(&s);
        if (mldsa44_verify_extmu(msig, mu, mpk) != 0) {
            return fail("ML-DSA-44 verify_extmu");
        }
    }
    if (write_hex("mldsa44_pk", mpk, sizeof mpk) || write_hex("mldsa44_sig", msig, sizeof msig) ||
        write_hex("mldsa44_mu", mu, sizeof mu)) {
        return 1;
    }

    /* SLH-DSA-SHAKE-128s (slhdsa-c): keygen_internal from seeds; deterministic sign (no addrnd), empty context */
    {
        uint8_t sk_seed[16], sk_prf[16], pk_seed[16];
        if (shake256("pqc-testbed e4 slhdsa sk_seed", sk_seed, 16) || shake256("pqc-testbed e4 slhdsa sk_prf", sk_prf, 16) ||
            shake256("pqc-testbed e4 slhdsa pk_seed", pk_seed, 16) ||
            slh_keygen_internal(ssk, spk, sk_seed, sk_prf, pk_seed, &slh_dsa_shake_128s) != 0) {
            return fail("SLH-DSA keygen");
        }
        slen = slh_sign(ssig, image, sizeof image, NULL, 0, ssk, NULL, &slh_dsa_shake_128s);
        if (slen != sizeof ssig || slh_verify(image, sizeof image, ssig, slen, NULL, 0, spk, &slh_dsa_shake_128s) != 1) {
            return fail("SLH-DSA sign/verify");
        }
        if (write_hex("slhdsa128s_pk", spk, sizeof spk) || write_hex("slhdsa128s_sig", ssig, slen)) {
            return 1;
        }
    }

    if (wc_InitRng(&rng) != 0) {
        return fail("RNG");
    }

    /* LMS L1 H10 W8 (wolfCrypt), signature index 0 */
    {
        LmsKey key, vkey;
        static byte sig[2048];
        byte pub[64];
        word32 siglen = sizeof sig, publen = sizeof pub;
        if (wc_LmsKey_Init(&key, NULL, INVALID_DEVID) || wc_LmsKey_SetLmsParm(&key, WC_LMS_PARM_L1_H10_W8) ||
            wc_LmsKey_SetWriteCb(&key, lms_write) || wc_LmsKey_SetReadCb(&key, lms_read) ||
            wc_LmsKey_SetContext(&key, NULL) || wc_LmsKey_MakeKey(&key, &rng) ||
            wc_LmsKey_Sign(&key, sig, &siglen, image, sizeof image) ||
            wc_LmsKey_ExportPubRaw(&key, pub, &publen) || wc_LmsKey_Init(&vkey, NULL, INVALID_DEVID) ||
            wc_LmsKey_SetLmsParm(&vkey, WC_LMS_PARM_L1_H10_W8) || wc_LmsKey_ImportPubRaw(&vkey, pub, publen) ||
            wc_LmsKey_Verify(&vkey, sig, siglen, image, sizeof image)) {
            return fail("LMS keygen/sign/verify");
        }
        if (write_hex("lms_pk", pub, publen) || write_hex("lms_sig", sig, siglen)) {
            return 1;
        }
        wc_LmsKey_Free(&key);
        wc_LmsKey_Free(&vkey);
    }

    /* ECDSA P-256 over SHA-256(image); the signature as r || s (2 x 32 bytes), the public key as X || Y */
    {
        ecc_key key;
        mp_int r, s;
        byte hash[32], rs[64], pub[65];
        word32 xlen = 32, ylen = 32;
        int ok = 0;
        if (wc_Sha256Hash(image, sizeof image, hash) || wc_ecc_init(&key) || wc_ecc_make_key(&rng, 32, &key) ||
            mp_init_multi(&r, &s, NULL, NULL, NULL, NULL) || wc_ecc_sign_hash_ex(hash, sizeof hash, &rng, &key, &r, &s) ||
            mp_to_unsigned_bin_len(&r, rs, 32) || mp_to_unsigned_bin_len(&s, rs + 32, 32) ||
            wc_ecc_export_public_raw(&key, pub, &xlen, pub + 32, &ylen) ||
            wc_ecc_verify_hash_ex(&r, &s, hash, sizeof hash, &ok, &key) || ok != 1) {
            return fail("ECDSA keygen/sign/verify");
        }
        if (write_hex("ecdsa_pk", pub, 64) || write_hex("ecdsa_sig", rs, 64)) {
            return 1;
        }
        mp_clear(&r);
        mp_clear(&s);
        wc_ecc_free(&key);
    }
    wc_FreeRng(&rng);
    fprintf(g_info, "libs: mldsa-native (ML-DSA-44), slhdsa-c (SLH-DSA-SHAKE-128s), wolfssl/wolfcrypt (LMS L1 H10 W8, "
                    "ECDSA P-256), at the submodule commits of the checkout that built e4_sign (LAB_NOTEBOOK.md)\n");
    fclose(g_info);
    printf("e4_sign: vectors in %s (seed %llu)\n", g_dir, (unsigned long long)g_seed);
    return 0;
}
