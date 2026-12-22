/*
 * adapter_pqclean.c - PQClean (libs/PQClean), portable "clean" implementations.
 *
 * Provides ML-KEM-512/768/1024 and ML-DSA-44/65/87, each compiled in only
 * when the Makefile's ALGS lists it (-DPQCLEAN_ML_KEM_768 etc.; the default
 * ALGS is ML-KEM-768 ML-DSA-65). Compiled only with LIB=pqclean
 * (-DCRYPTO_ADAPTER_PQCLEAN). PQClean's own common/randombytes.c is not
 * linked: its randombytes.h renames the call to PQCLEAN_randombytes, which
 * is defined below on top of the harness RNG (bench_rng.c).
 *
 * To add a parameter set: include its api.h, add a descriptor, list it in
 * `algs[]`, and add it to PQCLEAN_ALGS in the Makefile.
 */
#if defined(CRYPTO_ADAPTER_PQCLEAN)

#include "bench_rng.h"
#include <string.h>

#include "crypto_iface.h"

#if defined(PQCLEAN_ML_KEM_512)
#include "crypto_kem/ml-kem-512/clean/api.h"
#endif
#if defined(PQCLEAN_ML_KEM_768)
#include "crypto_kem/ml-kem-768/clean/api.h"
#endif
#if defined(PQCLEAN_ML_KEM_1024)
#include "crypto_kem/ml-kem-1024/clean/api.h"
#endif
#if defined(PQCLEAN_ML_DSA_44)
#include "crypto_sign/ml-dsa-44/clean/api.h"
#endif
#if defined(PQCLEAN_ML_DSA_65)
#include "crypto_sign/ml-dsa-65/clean/api.h"
#endif
#if defined(PQCLEAN_ML_DSA_87)
#include "crypto_sign/ml-dsa-87/clean/api.h"
#endif

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif

/* CSV `impl` label: "pqclean_c" is PQClean as shipped (portable C Keccak).
 * The Makefile sets "pqclean_m4keccak" when the build swaps in pqm4's
 * assembly Keccak (FIPS202=pqm4), so the two can never be mixed up. */
#ifndef PQCLEAN_IMPL_TAG
#define PQCLEAN_IMPL_TAG "pqclean_c"
#endif

int PQCLEAN_randombytes(uint8_t *output, size_t n);




static const uint8_t *v1_coins;
static unsigned v1_coin_calls, v1_coin_bad;

int PQCLEAN_randombytes(uint8_t *output, size_t n)
{
    if (v1_coins != NULL) {
        v1_coin_calls++;
        if (n != CRYPTO_KEM_ENCAPS_COINS || v1_coin_calls != 1u) {
            v1_coin_bad++;
            memset(output, 0, n);
            return 0;
        }
        memcpy(output, v1_coins, n);
        return 0;
    }
    return randombytes(output, n);
}

typedef int (*pqclean_enc_fn)(uint8_t *ct, uint8_t *ss, const uint8_t *pk);

__attribute__((unused)) /* unused in an ML-DSA-only build */
static int v1_enc_coins(pqclean_enc_fn enc, uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                        const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    int rc;
    v1_coins = coins;
    v1_coin_calls = 0u;
    v1_coin_bad = 0u;
    rc = enc(ct, ss, pk);
    v1_coins = NULL;
    return (v1_coin_calls != 1u || v1_coin_bad != 0u) ? CRYPTO_V1_RC_HARNESS : rc;
}

/* One descriptor per parameter set; NS is PQClean's namespace (MLKEM768). */
#define PQCLEAN_KEM(var, NAME, NS, LEVEL)                    \
    static int var##_v1_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen, \
                               const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS]) \
    {                                                        \
        (void)pklen; /* fixed-size key: no PKLEN cap, the suite passes only the parameter set's length */ \
        return v1_enc_coins(PQCLEAN_##NS##_CLEAN_crypto_kem_enc, ct, ss, pk, coins); \
    }                                                        \
    static const crypto_alg_t var = {                        \
        .name = NAME,                                        \
        .impl = PQCLEAN_IMPL_TAG,                            \
        .kind = CRYPTO_KIND_KEM,                             \
        .security_level = LEVEL,                             \
        .pk_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_PUBLICKEYBYTES, \
        .sk_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_SECRETKEYBYTES, \
        .ct_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_CIPHERTEXTBYTES, \
        .ss_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_BYTES,       \
        .kem_keypair = PQCLEAN_##NS##_CLEAN_crypto_kem_keypair, \
        .kem_encaps = PQCLEAN_##NS##_CLEAN_crypto_kem_enc,   \
        .kem_decaps = PQCLEAN_##NS##_CLEAN_crypto_kem_dec,   \
        .v1_kem_encaps = var##_v1_encaps,                    \
        .v1_kem_encaps_name = "enc_coins_rb",                \
    }

/* The non-_ctx entry points are pure ML-DSA with an empty context. */


#define PQCLEAN_SIG(var, NAME, NS, LEVEL)                    \
    static int var##_v1_verify(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen, \
                               const uint8_t *ctx, size_t ctxlen, const uint8_t *pk, size_t pklen) \
    {                                                        \
        (void)pklen;                                         \
        return PQCLEAN_##NS##_CLEAN_crypto_sign_verify_ctx(sig, siglen, msg, msglen, ctx, ctxlen, pk); \
    }                                                        \
    static const crypto_alg_t var = {                        \
        .name = NAME,                                        \
        .impl = PQCLEAN_IMPL_TAG,                            \
        .kind = CRYPTO_KIND_SIG,                             \
        .security_level = LEVEL,                             \
        .pk_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_PUBLICKEYBYTES, \
        .sk_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_SECRETKEYBYTES, \
        .sig_bytes = PQCLEAN_##NS##_CLEAN_CRYPTO_BYTES,      \
        .sig_keypair = PQCLEAN_##NS##_CLEAN_crypto_sign_keypair, \
        .sig_sign = PQCLEAN_##NS##_CLEAN_crypto_sign_signature, \
        .sig_verify = PQCLEAN_##NS##_CLEAN_crypto_sign_verify, \
        .v1_caps = CRYPTO_V1_CAP_SIGLEN | CRYPTO_V1_CAP_CTX | CRYPTO_V1_CAP_CTX_LONG, \
        .v1_sig_verify = var##_v1_verify,                    \
    }

#if defined(PQCLEAN_ML_KEM_512)
PQCLEAN_KEM(ml_kem_512, "ML-KEM-512", MLKEM512, 1);
#endif
#if defined(PQCLEAN_ML_KEM_768)
PQCLEAN_KEM(ml_kem_768, "ML-KEM-768", MLKEM768, 3);
#endif
#if defined(PQCLEAN_ML_KEM_1024)
PQCLEAN_KEM(ml_kem_1024, "ML-KEM-1024", MLKEM1024, 5);
#endif
#if defined(PQCLEAN_ML_DSA_44)
PQCLEAN_SIG(ml_dsa_44, "ML-DSA-44", MLDSA44, 2);
#endif
#if defined(PQCLEAN_ML_DSA_65)
PQCLEAN_SIG(ml_dsa_65, "ML-DSA-65", MLDSA65, 3);
#endif
#if defined(PQCLEAN_ML_DSA_87)
PQCLEAN_SIG(ml_dsa_87, "ML-DSA-87", MLDSA87, 5);
#endif

static const crypto_alg_t *const algs[] = {
#if defined(PQCLEAN_ML_KEM_512)
    &ml_kem_512,
#endif
#if defined(PQCLEAN_ML_KEM_768)
    &ml_kem_768,
#endif
#if defined(PQCLEAN_ML_KEM_1024)
    &ml_kem_1024,
#endif
#if defined(PQCLEAN_ML_DSA_44)
    &ml_dsa_44,
#endif
#if defined(PQCLEAN_ML_DSA_65)
    &ml_dsa_65,
#endif
#if defined(PQCLEAN_ML_DSA_87)
    &ml_dsa_87,
#endif
};

const crypto_adapter_t crypto_adapter = {
    .name = "pqclean",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = algs,
    .n_algs = sizeof algs / sizeof algs[0],
};

#else
typedef int adapter_pqclean_not_selected; /* ISO C forbids an empty translation unit */
#endif
