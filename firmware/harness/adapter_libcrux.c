/*
 * adapter_libcrux.c - libcrux (Cryspen; libs/libcrux at the libcrux-ml-kem-v0.0.11 / libcrux-ml-dsa-v0.0.11
 * release commit), the C code its repository ships, portable implementations only.
 *
 * What the release ships as C (stage 12b), and so what this adapter can offer:
 *   ML-KEM-768, ML-KEM-1024  libcrux-ml-kem/extracts/c/generated (C, Eurydice extraction from libcrux
 *                            commit 517c2c29; code_gen.txt): libcrux_mlkem{768,1024}_portable
 *   ML-DSA-65                libcrux-ml-dsa/cg (header-only, Eurydice extraction from 348c2c1d), which
 *                            uses C++ syntax: wrapped by libcrux/mldsa65_glue.cc (C++17)
 * ML-KEM-512, ML-DSA-44 and ML-DSA-87 have no C in the release (the Rust crates implement them);
 * the harness reports them as unsupported. One family per build (LIBCRUX_FAMILY=kem|dsa, from ALGS):
 * the two extractions each carry their own SHA-3 code.
 *
 * Randomness: libcrux takes it as arguments; it comes from randombytes() (bench_rng.c) in PQClean's
 * order and sizes, so kat.c's digests compare with the host PQClean reference: ML-KEM keygen d || z
 * (64 B), encaps m (32 B); ML-DSA keygen xi (32 B), sign rnd (32 B, hedged; empty context).
 *
 *
 *
 * ML-DSA has no external-mu entry point in this extraction: no sign_mu.
 *
 * Return values: 0 on success; a failed ML-DSA sign or verify returns -1 (libcrux returns a Result).
 */
#if defined(CRYPTO_ADAPTER_LIBCRUX)

#include <stdint.h>
#include <string.h>

#include "bench_rng.h"
#include "crypto_iface.h"

#ifndef LIBCRUX_IMPL
#define LIBCRUX_IMPL "libcrux" /* "libcrux_os" for the size build (LCX_OPT=Os) */
#endif

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif

#if defined(LIBCRUX_FAMILY_KEM)

#include "libcrux_mlkem1024_portable.h"
#include "libcrux_mlkem768_portable.h"

/* Only the sets in ALGS are referenced (-DLIBCRUX_ML_KEM_<n>), so --gc-sections drops the other set's code:
 * at -O3 the two together are 1.34 MB of text, more than the L552's 512 KiB flash. */
#if defined(LIBCRUX_ML_KEM_768)
static int kem768_keypair(uint8_t *pk, uint8_t *sk)
{
    Eurydice_arr_c7 coins;
    libcrux_ml_kem_mlkem768_MlKem768KeyPair kp;
    randombytes(coins.data, sizeof coins.data);
    kp = libcrux_ml_kem_mlkem768_portable_generate_key_pair(coins);
    memcpy(pk, kp.pk.data, sizeof kp.pk.data);
    memcpy(sk, kp.sk.data, sizeof kp.sk.data);
    return 0;
}

static int kem768_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk)
{
    Eurydice_arr_ec m;
    tuple_f4 r;
    randombytes(m.data, sizeof m.data);
    r = libcrux_ml_kem_mlkem768_portable_encapsulate((const Eurydice_arr_5f *)(const void *)pk, m);
    memcpy(ct, r.fst.data, sizeof r.fst.data);
    memcpy(ss, r.snd.data, sizeof r.snd.data);
    return 0;
}

static int kem768_decaps(uint8_t *ss, const uint8_t *ct, const uint8_t *sk)
{
    Eurydice_arr_ec k = libcrux_ml_kem_mlkem768_portable_decapsulate((const Eurydice_arr_7d *)(const void *)sk,
                                                                    (const Eurydice_arr_2b *)(const void *)ct);
    memcpy(ss, k.data, sizeof k.data);
    return 0;
}




static int kem768_keypair_derand(uint8_t *pk, uint8_t *sk, const uint8_t coins[CRYPTO_KEM_KEYGEN_COINS])
{
    Eurydice_arr_c7 seed;
    libcrux_ml_kem_mlkem768_MlKem768KeyPair k;
    memcpy(seed.data, coins, sizeof seed.data);
    k = libcrux_ml_kem_mlkem768_portable_generate_key_pair(seed);
    memcpy(pk, k.pk.data, sizeof k.pk.data);
    memcpy(sk, k.sk.data, sizeof k.sk.data);
    return 0;
}

static int kem768_encaps_derand(uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                                 const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    Eurydice_arr_ec m;
    tuple_f4 r;
    memcpy(m.data, coins, sizeof m.data);
    r = libcrux_ml_kem_mlkem768_portable_encapsulate((const Eurydice_arr_5f *)(const void *)pk, m);
    memcpy(ct, r.fst.data, sizeof r.fst.data);
    memcpy(ss, r.snd.data, sizeof r.snd.data);
    return 0;
}

static int kem768_v1_check_pk(const uint8_t *pk, size_t pklen)
{
    (void)pklen;
    return libcrux_ml_kem_mlkem768_portable_validate_public_key((const Eurydice_arr_5f *)(const void *)pk) ? 0 : 1;
}

static int kem768_v1_check_sk(const uint8_t *sk, size_t sklen)
{
    (void)sklen;
    return libcrux_ml_kem_mlkem768_portable_validate_private_key_only((const Eurydice_arr_7d *)(const void *)sk) ? 0 : 1;
}

#endif

#if defined(LIBCRUX_ML_KEM_1024)
static int kem1024_keypair(uint8_t *pk, uint8_t *sk)
{
    Eurydice_arr_c7 coins;
    libcrux_ml_kem_mlkem1024_MlKem1024KeyPair kp;
    randombytes(coins.data, sizeof coins.data);
    kp = libcrux_ml_kem_mlkem1024_portable_generate_key_pair(coins);
    memcpy(pk, kp.pk.data, sizeof kp.pk.data);
    memcpy(sk, kp.sk.data, sizeof kp.sk.data);
    return 0;
}

static int kem1024_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk)
{
    Eurydice_arr_ec m;
    tuple_25 r;
    randombytes(m.data, sizeof m.data);
    r = libcrux_ml_kem_mlkem1024_portable_encapsulate((const Eurydice_arr_d1 *)(const void *)pk, m);
    memcpy(ct, r.fst.data, sizeof r.fst.data);
    memcpy(ss, r.snd.data, sizeof r.snd.data);
    return 0;
}

static int kem1024_decaps(uint8_t *ss, const uint8_t *ct, const uint8_t *sk)
{
    Eurydice_arr_ec k = libcrux_ml_kem_mlkem1024_portable_decapsulate((const Eurydice_arr_a8 *)(const void *)sk,
                                                                     (const Eurydice_arr_d1 *)(const void *)ct);
    memcpy(ss, k.data, sizeof k.data);
    return 0;
}




static int kem1024_keypair_derand(uint8_t *pk, uint8_t *sk, const uint8_t coins[CRYPTO_KEM_KEYGEN_COINS])
{
    Eurydice_arr_c7 seed;
    libcrux_ml_kem_mlkem1024_MlKem1024KeyPair k;
    memcpy(seed.data, coins, sizeof seed.data);
    k = libcrux_ml_kem_mlkem1024_portable_generate_key_pair(seed);
    memcpy(pk, k.pk.data, sizeof k.pk.data);
    memcpy(sk, k.sk.data, sizeof k.sk.data);
    return 0;
}

static int kem1024_encaps_derand(uint8_t *ct, uint8_t *ss, const uint8_t *pk,
                                 const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    Eurydice_arr_ec m;
    tuple_25 r;
    memcpy(m.data, coins, sizeof m.data);
    r = libcrux_ml_kem_mlkem1024_portable_encapsulate((const Eurydice_arr_d1 *)(const void *)pk, m);
    memcpy(ct, r.fst.data, sizeof r.fst.data);
    memcpy(ss, r.snd.data, sizeof r.snd.data);
    return 0;
}

static int kem1024_v1_check_pk(const uint8_t *pk, size_t pklen)
{
    (void)pklen;
    return libcrux_ml_kem_mlkem1024_portable_validate_public_key((const Eurydice_arr_d1 *)(const void *)pk) ? 0 : 1;
}

static int kem1024_v1_check_sk(const uint8_t *sk, size_t sklen)
{
    (void)sklen;
    return libcrux_ml_kem_mlkem1024_portable_validate_private_key_only((const Eurydice_arr_a8 *)(const void *)sk) ? 0 : 1;
}

#endif

#if defined(LIBCRUX_ML_KEM_768)
static const crypto_alg_t ml_kem_768 = {
    .name = "ML-KEM-768",
    .impl = LIBCRUX_IMPL,
    .kind = CRYPTO_KIND_KEM,
    .security_level = 3,
    .pk_bytes = 1184,
    .sk_bytes = 2400,
    .ct_bytes = 1088,
    .ss_bytes = 32,
    .kem_keypair = kem768_keypair,
    .kem_encaps = kem768_encaps,
    .kem_decaps = kem768_decaps,
    .kem_keypair_derand = kem768_keypair_derand,
    .kem_encaps_derand = kem768_encaps_derand,
    .v1_caps = 0u,
    .v1_kem_check_pk = kem768_v1_check_pk,
    .v1_kem_check_sk = kem768_v1_check_sk,
};

#endif

#if defined(LIBCRUX_ML_KEM_1024)
static const crypto_alg_t ml_kem_1024 = {
    .name = "ML-KEM-1024",
    .impl = LIBCRUX_IMPL,
    .kind = CRYPTO_KIND_KEM,
    .security_level = 5,
    .pk_bytes = 1568,
    .sk_bytes = 3168,
    .ct_bytes = 1568,
    .ss_bytes = 32,
    .kem_keypair = kem1024_keypair,
    .kem_encaps = kem1024_encaps,
    .kem_decaps = kem1024_decaps,
    .kem_keypair_derand = kem1024_keypair_derand,
    .kem_encaps_derand = kem1024_encaps_derand,
    .v1_caps = 0u,
    .v1_kem_check_pk = kem1024_v1_check_pk,
    .v1_kem_check_sk = kem1024_v1_check_sk,
};

#endif

static const crypto_alg_t *const algs[] = {
#if defined(LIBCRUX_ML_KEM_768)
    &ml_kem_768,
#endif
#if defined(LIBCRUX_ML_KEM_1024)
    &ml_kem_1024,
#endif
};

#elif defined(LIBCRUX_FAMILY_DSA)

#include "libcrux/lcx_mldsa65_glue.h"

#define MLDSA65_SIG_BYTES 3309u

static int dsa65_keypair(uint8_t *pk, uint8_t *sk)
{
    uint8_t xi[32];
    randombytes(xi, sizeof xi);
    return lcx_mldsa65_keypair(pk, sk, xi);
}

static int dsa65_sign(uint8_t *sig, size_t *siglen, const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    uint8_t rnd[32];
    int rc;
    randombytes(rnd, sizeof rnd);
    rc = lcx_mldsa65_sign(sig, msg, msglen, sk, rnd);
    *siglen = (rc == 0) ? MLDSA65_SIG_BYTES : 0;
    return rc;
}

static int dsa65_verify(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen, const uint8_t *pk)
{
    if (siglen != MLDSA65_SIG_BYTES) {
        return -1;
    }
    return lcx_mldsa65_verify(sig, msg, msglen, pk);
}

static const crypto_alg_t ml_dsa_65 = {
    .name = "ML-DSA-65",
    .impl = LIBCRUX_IMPL,
    .kind = CRYPTO_KIND_SIG,
    .security_level = 3,
    .pk_bytes = 1952,
    .sk_bytes = 4032,
    .sig_bytes = MLDSA65_SIG_BYTES,
    .sig_keypair = dsa65_keypair,
    .sig_sign = dsa65_sign,
    .sig_verify = dsa65_verify,
};

static const crypto_alg_t *const algs[] = {&ml_dsa_65};

#else
#error "adapter_libcrux.c: LIBCRUX_FAMILY_KEM or LIBCRUX_FAMILY_DSA (Makefile, from ALGS)"
#endif

const crypto_adapter_t crypto_adapter = {
    .name = "libcrux",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = algs,
    .n_algs = sizeof algs / sizeof algs[0],
};

#else
typedef int adapter_libcrux_not_selected; /* ISO C forbids an empty translation unit */
#endif
