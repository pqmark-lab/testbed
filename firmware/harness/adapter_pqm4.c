/*
 * adapter_pqm4.c - pqm4 (libs/pqm4), Cortex-M4 optimised implementations.
 * STUB: provides no algorithms yet.
 *
 * Compiled only with LIB=pqm4 (-DCRYPTO_ADAPTER_PQM4). The stub builds on
 * every target, so the selection plumbing can be tested now; on the host it
 * produces an empty run.
 *
 * Plan for the real adapter (Cortex-M4/M33 only; the m4f code is Thumb-2
 * assembly and does not build for the host):
 *   - pqm4 builds each scheme with unprefixed NIST names (crypto_kem_keypair,
 *     crypto_sign_signature, ...), one scheme per binary. Either build one
 *     firmware per scheme, or compile each scheme with
 *     -Dcrypto_kem_keypair=pqm4_mlkem768_m4f_keypair (etc.) to namespace it.
 *   - Schemes: crypto_kem/ml-kem-768/m4fspeed (and m4fstack),
 *     crypto_sign/ml-dsa-65/m4f; impl strings "m4fspeed" / "m4fstack" / "m4f".
 *   - Sources and flags: mirror mupq's per-scheme build (common/fips202.c with
 *     keccakf1600.S, and the C files in mupq/common), but take randombytes() from
 *     bench_rng.c instead of the pqm4 hal RNG, so runs stay seed-reproducible.
 */
#if defined(CRYPTO_ADAPTER_PQM4)

#include "crypto_iface.h"

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif

const crypto_adapter_t crypto_adapter = {
    .name = "pqm4",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = NULL,
    .n_algs = 0,
};

#else
typedef int adapter_pqm4_not_selected; /* ISO C forbids an empty translation unit */
#endif
