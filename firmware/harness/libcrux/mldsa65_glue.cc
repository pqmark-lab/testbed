/*
 * libcrux/mldsa65_glue.cc - C entry points for libcrux's ML-DSA-65 (libs/libcrux/libcrux-ml-dsa/cg,
 * header-only portable code extracted by Eurydice). That extraction uses C++ syntax (compound
 * literals as Type{...}), so this one unit is C++17, freestanding in use: no exceptions, no RTTI,
 * no libstdc++ symbols (only memcpy / memset and the extraction's panic path, fprintf + exit).
 * The keys and signature are byte arrays in the FIPS 204 encodings; the adapter's buffers are
 * passed straight in (libcrux's types are structs of one uint8_t array).
 */
#include "libcrux_mldsa65_portable.h"
#include "lcx_mldsa65_glue.h"

#include <string.h>

static Eurydice_borrow_slice_u8 slice(const uint8_t *p, size_t n)
{
    Eurydice_borrow_slice_u8 s;
    s.ptr = p;
    s.meta = n;
    return s;
}

extern "C" int lcx_mldsa65_keypair(uint8_t *pk, uint8_t *sk, const uint8_t xi[32])
{
    Eurydice_arr_ec r;
    memcpy(r.data, xi, 32);
    libcrux_ml_dsa_ml_dsa_65_portable_generate_key_pair_mut(r, reinterpret_cast<Eurydice_arr_24 *>(sk),
                                                          reinterpret_cast<Eurydice_arr_29 *>(pk));
    return 0;
}

extern "C" int lcx_mldsa65_sign(uint8_t *sig, const uint8_t *msg, size_t msglen, const uint8_t *sk,
                                const uint8_t rnd[32])
{
    /* libcrux's default signing call (..._portable_sign: the signature comes back in the Result). Not
     * ..._sign_mut: it does not write every byte of the caller's signature buffer, so a reused buffer
     * keeps stale hint bytes and the call returns Ok for a signature that fails verification (found
     * 2026-10-26: KAT vectors 1 and 4 of 10; libcrux's own test passes a zeroed buffer). */
    Eurydice_arr_ec r;
    memcpy(r.data, rnd, 32);
    core_result_Result_8c res = libcrux_ml_dsa_ml_dsa_65_portable_sign(
        reinterpret_cast<const Eurydice_arr_24 *>(sk), slice(msg, msglen), slice(nullptr, 0), r);
    if (res.tag != core_result_Ok) {
        return -1;
    }
    memcpy(sig, res.val.case_Ok.data, sizeof res.val.case_Ok.data);
    return 0;
}

extern "C" int lcx_mldsa65_verify(const uint8_t *sig, const uint8_t *msg, size_t msglen, const uint8_t *pk)
{
    core_result_Result_41 res = libcrux_ml_dsa_ml_dsa_65_portable_verify(
        reinterpret_cast<const Eurydice_arr_29 *>(pk), slice(msg, msglen), slice(nullptr, 0),
        reinterpret_cast<const Eurydice_arr_0c *>(sig));
    return res.tag == core_result_Ok ? 0 : -1;
}
