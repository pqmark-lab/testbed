/* e4_verify.h - E4's firmware-signature verifier (e4_verify.c). */
#ifndef E4_VERIFY_H
#define E4_VERIFY_H

#include <stddef.h>
#include <stdint.h>

#define E4_IMAGE_BYTES 65536u

int e4_begin(void);
int e4_update(const uint8_t *chunk, size_t len);
/* 1 valid, 0 invalid, < 0 error */
int e4_finish(const uint8_t *sig, size_t siglen);
/* SHA-256 of the image e4_finish() saw */
extern uint8_t e4_image_sha256[32];
/* E4_SELFTEST: the on-target self-test; returns the number of failed checks */
unsigned e4_selftest(void);

#endif
