/*
 * adapter_mldsa_native.c - mldsa-native (libs/mldsa-native), ML-DSA only.
 *
 * Built as one compilation unit (mldsa/mldsa_native.c) with the portable C
 * backend, one parameter set per build, configured from the Makefile with
 *   -DMLD_CONFIG_PARAMETER_SET=<44|65|87> -DMLD_CONFIG_NAMESPACE_PREFIX=mldsa<set>
 * (the set is the ML-DSA entry of ALGS, default 65). Compiled only with
 * LIB=mldsa_native (-DCRYPTO_ADAPTER_MLDSA_NATIVE). This library has no KEM.
 *
 * mldsa-native signatures have a fixed length and take the FIPS 204 context
 * string explicitly; the wrappers below use an empty context, matching the
 * other adapters.
 *
 * External mu (all three sets; ML-DSA-65 only until stage 9e): sig_sign_mu wraps
 * signature_extmu. sig_mu computes mu = SHAKE256(tr || 0x00 || 0x00 || msg)
 * with tr read from the secret key (FIPS 204 skEncode: rho, K, tr) and
 * mldsa-native's own SHAKE256. That function is internal API (src/fips202,
 * not in mldsa_native.h) with external linkage in the unity build; it is
 * declared here and used only for this unmeasured preparation.
 */
#if defined(CRYPTO_ADAPTER_MLDSA_NATIVE)

#include <string.h>

#include "crypto_iface.h"

#include "mldsa_native.h"

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif

#define MLD_ADAPTER_STR_(x) #x
#define MLD_ADAPTER_STR(x) MLD_ADAPTER_STR_(x)
#define MLD_ADAPTER_FN_(set, f) mldsa##set##_##f
#define MLD_ADAPTER_FN(set, f) MLD_ADAPTER_FN_(set, f)
#define FN(f) MLD_ADAPTER_FN(MLD_CONFIG_PARAMETER_SET, f)

#if MLD_CONFIG_PARAMETER_SET == 44
#define MLD_ADAPTER_LEVEL 2
#elif MLD_CONFIG_PARAMETER_SET == 65
#define MLD_ADAPTER_LEVEL 3
#elif MLD_CONFIG_PARAMETER_SET == 87
#define MLD_ADAPTER_LEVEL 5
#else
#error "adapter_mldsa_native.c: MLD_CONFIG_PARAMETER_SET must be 44, 65 or 87"
#endif

#define SIG_BYTES MLDSA_BYTES(MLD_CONFIG_PARAMETER_SET)

static int sign_detached(uint8_t *sig, size_t *siglen, const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    int rc = FN(signature)(sig, msg, msglen, NULL, 0, sk);
    *siglen = (rc == 0) ? SIG_BYTES : 0;
    return rc;
}




static int v1_verify(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen, const uint8_t *ctx,
                     size_t ctxlen, const uint8_t *pk, size_t pklen)
{
    (void)siglen;
    (void)pklen;
    return FN(verify)(sig, msg, msglen, ctx, ctxlen, pk);
}

static int verify_detached(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,
                           const uint8_t *pk)
{
    if (siglen != SIG_BYTES) {
        return -1;
    }
    return FN(verify)(sig, msg, msglen, NULL, 0, pk);
}

/* mldsa-native internal SHAKE256 (src/fips202/fips202.h, mld_shake256). */
void FN(shake256)(uint8_t *out, size_t outlen, const uint8_t *in, size_t inlen);

#define MU_MAX_MSG 1024u
static uint8_t mu_input[MLDSA_TRBYTES + 2u + MU_MAX_MSG];

static int compute_mu(uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    if (msglen > MU_MAX_MSG) {
        return -1;
    }
    /* M' = 0x00 (pure) || ctxlen = 0 || msg; tr follows rho and K in sk. */
    memcpy(mu_input, sk + 2u * MLDSA_SEEDBYTES, MLDSA_TRBYTES);
    mu_input[MLDSA_TRBYTES] = 0x00u;
    mu_input[MLDSA_TRBYTES + 1u] = 0x00u;
    memcpy(mu_input + MLDSA_TRBYTES + 2u, msg, msglen);
    FN(shake256)(mu, CRYPTO_MU_BYTES, mu_input, MLDSA_TRBYTES + 2u + msglen);
    return 0;
}

static int sign_mu_detached(uint8_t *sig, size_t *siglen, const uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *sk)
{
    int rc = FN(signature_extmu)(sig, mu, sk);
    *siglen = (rc == 0) ? SIG_BYTES : 0;
    return rc;
}

static const crypto_alg_t ml_dsa = {
    .name = "ML-DSA-" MLD_ADAPTER_STR(MLD_CONFIG_PARAMETER_SET),
    .impl = "c",
    .kind = CRYPTO_KIND_SIG,
    .security_level = MLD_ADAPTER_LEVEL,
    .pk_bytes = MLDSA_PUBLICKEYBYTES(MLD_CONFIG_PARAMETER_SET),
    .sk_bytes = MLDSA_SECRETKEYBYTES(MLD_CONFIG_PARAMETER_SET),
    .sig_bytes = SIG_BYTES,
    .sig_keypair = FN(keypair),
    .sig_sign = sign_detached,
    .sig_verify = verify_detached,
    .sig_mu = compute_mu,
    .sig_sign_mu = sign_mu_detached,
    .v1_caps = CRYPTO_V1_CAP_CTX | CRYPTO_V1_CAP_CTX_LONG,
    .v1_sig_verify = v1_verify,
};

static const crypto_alg_t *const algs[] = {&ml_dsa};

const crypto_adapter_t crypto_adapter = {
    .name = "mldsa_native",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = algs,
    .n_algs = sizeof algs / sizeof algs[0],
};

#else
typedef int adapter_mldsa_native_not_selected; /* ISO C forbids an empty translation unit */
#endif
