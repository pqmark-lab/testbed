/*
 * adapter_mlkem_native.c - mlkem-native (libs/mlkem-native), ML-KEM only.
 *
 * Built as one compilation unit (mlkem/mlkem_native.c) with the portable C
 * backend, one parameter set per build, configured from the Makefile with
 *   -DMLK_CONFIG_PARAMETER_SET=<512|768|1024> -DMLK_CONFIG_NAMESPACE_PREFIX=mlkem<set>
 * (the set is the ML-KEM entry of ALGS, default 768), so the API functions
 * are mlkem<set>_keypair/enc/dec. Compiled only with LIB=mlkem_native
 * (-DCRYPTO_ADAPTER_MLKEM_NATIVE). This library has no signatures.
 */
#if defined(CRYPTO_ADAPTER_MLKEM_NATIVE)

#include "crypto_iface.h"

#include "mlkem_native.h"

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif

#define MLK_ADAPTER_STR_(x) #x
#define MLK_ADAPTER_STR(x) MLK_ADAPTER_STR_(x)
#define MLK_ADAPTER_FN_(set, f) mlkem##set##_##f
#define MLK_ADAPTER_FN(set, f) MLK_ADAPTER_FN_(set, f)
#define FN(f) MLK_ADAPTER_FN(MLK_CONFIG_PARAMETER_SET, f)

#if MLK_CONFIG_PARAMETER_SET == 512
#define MLK_ADAPTER_LEVEL 1
#elif MLK_CONFIG_PARAMETER_SET == 768
#define MLK_ADAPTER_LEVEL 3
#elif MLK_CONFIG_PARAMETER_SET == 1024
#define MLK_ADAPTER_LEVEL 5
#else
#error "adapter_mlkem_native.c: MLK_CONFIG_PARAMETER_SET must be 512, 768 or 1024"
#endif




static int v1_check_pk(const uint8_t *pk, size_t pklen)
{
    (void)pklen;
    return FN(check_pk)(pk);
}

static int v1_check_sk(const uint8_t *sk, size_t sklen)
{
    (void)sklen;
    return FN(check_sk)(sk);
}

static const crypto_alg_t ml_kem = {
    .name = "ML-KEM-" MLK_ADAPTER_STR(MLK_CONFIG_PARAMETER_SET),
    .impl = "c",
    .kind = CRYPTO_KIND_KEM,
    .security_level = MLK_ADAPTER_LEVEL,
    .pk_bytes = MLKEM_PUBLICKEYBYTES(MLK_CONFIG_PARAMETER_SET),
    .sk_bytes = MLKEM_SECRETKEYBYTES(MLK_CONFIG_PARAMETER_SET),
    .ct_bytes = MLKEM_CIPHERTEXTBYTES(MLK_CONFIG_PARAMETER_SET),
    .ss_bytes = MLKEM_BYTES,
    .kem_keypair = FN(keypair),
    .kem_encaps = FN(enc),
    .kem_decaps = FN(dec),

    .kem_keypair_derand = FN(keypair_derand),
    .kem_encaps_derand = FN(enc_derand),
    .v1_caps = 0u,
    .v1_kem_check_pk = v1_check_pk,
    .v1_kem_check_sk = v1_check_sk,
};

static const crypto_alg_t *const algs[] = {&ml_kem};

const crypto_adapter_t crypto_adapter = {
    .name = "mlkem_native",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = algs,
    .n_algs = sizeof algs / sizeof algs[0],
};

#else
typedef int adapter_mlkem_native_not_selected; /* ISO C forbids an empty translation unit */
#endif
