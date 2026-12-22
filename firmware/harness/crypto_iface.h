/*
 * crypto_iface.h - the one C interface between the benchmark harness and the
 * crypto libraries under test.
 *
 * Every library is wrapped by exactly one adapter (adapter_<lib>.c). A build
 * links exactly one adapter, chosen with `make LIB=<lib>`; the adapter
 * defines the global `crypto_adapter`, which lists the algorithms it
 * provides. The harness never calls a library directly, so swapping
 * libraries is a rebuild, not a code change.
 *
 * Each algorithm is described by a `crypto_alg_t`: name, NIST security
 * level, object sizes and function pointers. KEM descriptors fill the kem_*
 * pointers, signature descriptors fill the sig_* pointers; the others are
 * NULL. Callers use the wrapper functions below, which check the kind.
 *
 * Conventions (shared by all adapters):
 *   - Names follow FIPS 203/204/205: "ML-KEM-768", "ML-DSA-65", ...
 *   - Signatures are detached. ML-DSA is the pure variant with an empty
 *     context string.
 *   - External mu (FIPS 204 Algorithm 2, external-mu variant) is optional:
 *     an adapter that provides it fills sig_mu and sig_sign_mu. sig_mu
 *     computes mu = SHAKE256(tr || 0x00 || 0x00 || msg, 64) from the secret
 *     key's tr, i.e. the mu that sig_sign uses for the same message; it is
 *     preparation and is not measured. sig_sign_mu signs a precomputed mu
 *     and draws the same randomness as sig_sign, so with the same RNG state
 *     both return the same signature.
 *   - Randomness comes from `randombytes()` (see bench_rng.h); adapters must
 *     not open their own entropy source.
 *   - Derandomised ML-KEM is optional: an adapter that provides it fills
 *     kem_keypair_derand (coins = d || z, FIPS 203 Algorithm 16) and
 *     kem_encaps_derand (coins = m, Algorithm 17); kem_keypair and
 *     kem_encaps are then the same calls on coins drawn from randombytes().
 *     A caller with its own random source passes the coins itself.
 *
 *   - Return values: 0 on success. A non-zero value from the library is
 *     passed through unchanged (e.g. -1 for a failed verification).
 *     Interface errors use the CRYPTO_ERR_* codes, which no wrapped library
 *     returns.
 */
#ifndef CRYPTO_IFACE_H
#define CRYPTO_IFACE_H

#include <stddef.h>
#include <stdint.h>

#define CRYPTO_IFACE_VERSION 4 /* 2: optional external-mu signing; 3: optional derandomised ML-KEM;
                                 4: optional V1 entries (inputs with lengths, separate checks) */

/* Interface errors (library return codes are passed through as they are). */
#define CRYPTO_OK 0
#define CRYPTO_ERR_KIND (-1000)        /* operation does not exist for this algorithm */
#define CRYPTO_ERR_SIG_LENGTH (-1001)  /* signature longer than sig_bytes */

#define CRYPTO_MU_BYTES 64u            /* FIPS 204 mu (CRH output) */
#define CRYPTO_KEM_KEYGEN_COINS 64u    /* FIPS 203 d || z */
#define CRYPTO_KEM_ENCAPS_COINS 32u    /* FIPS 203 m */

typedef enum {
    CRYPTO_KIND_KEM = 1,
    CRYPTO_KIND_SIG = 2
} crypto_kind_t;

typedef struct crypto_alg {
    const char *name;        /* "ML-KEM-768", "ML-DSA-65", ... */
    const char *impl;        /* variant inside the library: "clean", "c", "m4f", ... */
    crypto_kind_t kind;
    uint8_t security_level;  /* NIST category, 1..5 */

    size_t pk_bytes;
    size_t sk_bytes;
    size_t ct_bytes;         /* KEM: ciphertext; 0 for signatures */
    size_t ss_bytes;         /* KEM: shared secret; 0 for signatures */
    size_t sig_bytes;        /* SIG: maximum signature length; 0 for KEMs */

    /* KEM operations (NULL for signatures). */
    int (*kem_keypair)(uint8_t *pk, uint8_t *sk);
    int (*kem_encaps)(uint8_t *ct, uint8_t *ss, const uint8_t *pk);
    int (*kem_decaps)(uint8_t *ss, const uint8_t *ct, const uint8_t *sk);

    /* Signature operations (NULL for KEMs). sig_sign writes *siglen <= sig_bytes. */
    int (*sig_keypair)(uint8_t *pk, uint8_t *sk);
    int (*sig_sign)(uint8_t *sig, size_t *siglen, const uint8_t *msg, size_t msglen, const uint8_t *sk);
    int (*sig_verify)(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen, const uint8_t *pk);

    /* Optional external-mu signing (NULL if the adapter does not provide it). */
    int (*sig_mu)(uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *msg, size_t msglen, const uint8_t *sk);
    int (*sig_sign_mu)(uint8_t *sig, size_t *siglen, const uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *sk);

    /* Optional derandomised ML-KEM (NULL if the adapter does not provide it). */
    int (*kem_keypair_derand)(uint8_t *pk, uint8_t *sk, const uint8_t coins[CRYPTO_KEM_KEYGEN_COINS]);
    int (*kem_encaps_derand)(uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                             const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS]);

    /* Optional V1 entries (input validation). An adapter fills an entry, and
     * sets a bit in v1_caps, only where its library's own public API offers it: lengths it passes through unchanged,
     * checks the library performs. A test that needs an entry or a capability the adapter does not declare is
     * reported "not expressible" without a call; no adapter checks a length or a value itself. Each returns the
     * library's own return value. */
    uint32_t v1_caps;  /* CRYPTO_V1_CAP_* */
    int (*v1_kem_encaps)(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,
                         const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS]);
    int (*v1_kem_decaps)(uint8_t *ss, const uint8_t *ct, size_t ctlen, const uint8_t *sk, size_t sklen);
    int (*v1_kem_keypair_seed)(uint8_t *pk, uint8_t *sk, const uint8_t *seed, size_t seedlen);
    int (*v1_kem_check_pk)(const uint8_t *pk, size_t pklen);
    int (*v1_kem_check_sk)(const uint8_t *sk, size_t sklen);
    int (*v1_sig_verify)(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,
                         const uint8_t *ctx, size_t ctxlen, const uint8_t *pk, size_t pklen);
    /* The name the V1 rows give v1_kem_encaps when it is not the library's own derandomised call (NULL: "v1_encaps"). */


    const char *v1_kem_encaps_name;
} crypto_alg_t;

/* An adapter's own refusal of a V1 call it could not make faithfully. The suite reports "harness_error", and the
 * host fails the run. */
#define CRYPTO_V1_RC_HARNESS (-0x7fff)

/* What a library's API can express (v1_caps). Without the bit, an input of another length than the parameter set's
 * (or a non-empty context) cannot be given to the library, and the test is reported "not expressible". */
#define CRYPTO_V1_CAP_PKLEN   (1u << 0)  /* the public / encapsulation key's length is an argument */
#define CRYPTO_V1_CAP_SKLEN   (1u << 1)  /* the expanded decapsulation key's length is an argument */
#define CRYPTO_V1_CAP_CTLEN   (1u << 2)  /* the ciphertext's length is an argument */
#define CRYPTO_V1_CAP_SEEDLEN (1u << 3)  /* the key-generation seed's length is an argument */
#define CRYPTO_V1_CAP_SIGLEN  (1u << 4)  /* the signature's length is an argument */
#define CRYPTO_V1_CAP_CTX     (1u << 5)  /* a context string is an argument (FIPS 204 ctx) */
#define CRYPTO_V1_CAP_CTX_LONG (1u << 6) /* ... and its length can exceed 255 bytes (FIPS 204's limit):
                                          * without it a longer context is not
                                          * expressible and is never truncated by an adapter */

typedef struct crypto_adapter {
    const char *name;        /* LIB value: "pqclean", "mlkem_native", ... */
    const char *lib_commit;  /* pinned submodule commit, set by the Makefile */
    const crypto_alg_t *const *algs;
    size_t n_algs;
} crypto_adapter_t;

/* Defined by the single adapter linked into this build. */
extern const crypto_adapter_t crypto_adapter;

/* Optional adapter trailer: '#' lines the adapter prints after the last row and before the "#end,"
 * line (measurement and KAT images), e.g. figures the rows cannot carry. The default, a weak no-op in
 * crypto_iface.c, prints nothing; an adapter that has something to report defines it. */
void crypto_adapter_trailer(void);

/* Algorithm lookup by name; NULL if this adapter does not provide it. */
const crypto_alg_t *crypto_find(const char *name);

/* Wrappers: check the kind, then call the adapter. */
int kem_keypair(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk);
int kem_encaps(const crypto_alg_t *alg, uint8_t *ct, uint8_t *ss, const uint8_t *pk);
int kem_decaps(const crypto_alg_t *alg, uint8_t *ss, const uint8_t *ct, const uint8_t *sk);
int sig_keypair(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk);
int sig_sign(const crypto_alg_t *alg, uint8_t *sig, size_t *siglen,
             const uint8_t *msg, size_t msglen, const uint8_t *sk);
int sig_verify(const crypto_alg_t *alg, const uint8_t *sig, size_t siglen,
               const uint8_t *msg, size_t msglen, const uint8_t *pk);
int sig_mu(const crypto_alg_t *alg, uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *msg, size_t msglen,
           const uint8_t *sk);
int sig_sign_mu(const crypto_alg_t *alg, uint8_t *sig, size_t *siglen, const uint8_t mu[CRYPTO_MU_BYTES],
                const uint8_t *sk);
int kem_keypair_derand(const crypto_alg_t *alg, uint8_t *pk, uint8_t *sk,
                       const uint8_t coins[CRYPTO_KEM_KEYGEN_COINS]);
int kem_encaps_derand(const crypto_alg_t *alg, uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                      const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS]);

#endif /* CRYPTO_IFACE_H */
