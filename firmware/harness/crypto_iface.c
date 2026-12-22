/*
 * crypto_iface.c - adapter-independent part of the crypto interface:
 * lookup and kind-checked wrappers.
 */
#include "crypto_iface.h"

#include <string.h>

__attribute__((weak)) void crypto_adapter_trailer(void)
{
}

const crypto_alg_t *crypto_find(const char *name)
{
    size_t i;
    for (i = 0; i < crypto_adapter.n_algs; i++) {
        if (strcmp(crypto_adapter.algs[i]->name, name) == 0) {
            return crypto_adapter.algs[i];
        }
    }
    return NULL;
}

int kem_keypair(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk)
{
    if (alg->kind != CRYPTO_KIND_KEM || alg->kem_keypair == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->kem_keypair(pk, sk);
}

int kem_encaps(const crypto_alg_t *alg, uint8_t *ct, uint8_t *ss, const uint8_t *pk)
{
    if (alg->kind != CRYPTO_KIND_KEM || alg->kem_encaps == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->kem_encaps(ct, ss, pk);
}

int kem_decaps(const crypto_alg_t *alg, uint8_t *ss, const uint8_t *ct, const uint8_t *sk)
{
    if (alg->kind != CRYPTO_KIND_KEM || alg->kem_decaps == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->kem_decaps(ss, ct, sk);
}

int sig_keypair(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk)
{
    if (alg->kind != CRYPTO_KIND_SIG || alg->sig_keypair == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->sig_keypair(pk, sk);
}

int sig_sign(const crypto_alg_t *alg, uint8_t *sig, size_t *siglen,
             const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    int rc;
    if (alg->kind != CRYPTO_KIND_SIG || alg->sig_sign == NULL) {
        return CRYPTO_ERR_KIND;
    }
    rc = alg->sig_sign(sig, siglen, msg, msglen, sk);
    if (rc == 0 && *siglen > alg->sig_bytes) {
        return CRYPTO_ERR_SIG_LENGTH;
    }
    return rc;
}

int sig_verify(const crypto_alg_t *alg, const uint8_t *sig, size_t siglen,
               const uint8_t *msg, size_t msglen, const uint8_t *pk)
{
    if (alg->kind != CRYPTO_KIND_SIG || alg->sig_verify == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->sig_verify(sig, siglen, msg, msglen, pk);
}

int sig_mu(const crypto_alg_t *alg, uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *msg, size_t msglen,
           const uint8_t *sk)
{
    if (alg->kind != CRYPTO_KIND_SIG || alg->sig_mu == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->sig_mu(mu, msg, msglen, sk);
}

int sig_sign_mu(const crypto_alg_t *alg, uint8_t *sig, size_t *siglen, const uint8_t mu[CRYPTO_MU_BYTES],
                const uint8_t *sk)
{
    int rc;
    if (alg->kind != CRYPTO_KIND_SIG || alg->sig_sign_mu == NULL) {
        return CRYPTO_ERR_KIND;
    }
    rc = alg->sig_sign_mu(sig, siglen, mu, sk);
    if (rc == 0 && *siglen > alg->sig_bytes) {
        return CRYPTO_ERR_SIG_LENGTH;
    }
    return rc;
}

int kem_keypair_derand(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk,
                       const uint8_t coins[CRYPTO_KEM_KEYGEN_COINS])
{
    if (alg->kind != CRYPTO_KIND_KEM || alg->kem_keypair_derand == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->kem_keypair_derand(pk, sk, coins);
}

int kem_encaps_derand(const crypto_alg_t *alg, uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                      const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    if (alg->kind != CRYPTO_KIND_KEM || alg->kem_encaps_derand == NULL) {
        return CRYPTO_ERR_KIND;
    }
    return alg->kem_encaps_derand(ct, ss, pk, coins);
}
