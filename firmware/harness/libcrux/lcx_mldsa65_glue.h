/* libcrux/lcx_mldsa65_glue.h - C declarations of mldsa65_glue.cc (libcrux ML-DSA-65). */
#ifndef LCX_MLDSA65_GLUE_H
#define LCX_MLDSA65_GLUE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int lcx_mldsa65_keypair(uint8_t *pk, uint8_t *sk, const uint8_t xi[32]);
int lcx_mldsa65_sign(uint8_t *sig, const uint8_t *msg, size_t msglen, const uint8_t *sk, const uint8_t rnd[32]);
int lcx_mldsa65_verify(const uint8_t *sig, const uint8_t *msg, size_t msglen, const uint8_t *pk);

#ifdef __cplusplus
}
#endif

#endif /* LCX_MLDSA65_GLUE_H */
