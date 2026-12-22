/*
 * mldsa_attempts_config.h - mldsa-native configuration of the attempt
 * replay (mldsa_attempts.c): the library's default configuration, plus the
 * signing hook that reports the attempt a signature succeeded on.
 *
 * mldsa-native allows its signing hooks only with MLD_CONFIG_NO_RANDOMIZED_API,
 * so the replay calls keypair_internal / signature_internal with the bytes the
 * randomized API would draw from randombytes(). The board build is untouched.
 */
#ifndef MLDSA_ATTEMPTS_CONFIG_H
#define MLDSA_ATTEMPTS_CONFIG_H

#include "mldsa_native_config.h"

#define MLD_CONFIG_NO_RANDOMIZED_API
#define MLD_CONFIG_SIGN_HOOK_FINISH

#if !defined(__ASSEMBLER__)
#include <stdint.h>
#include "src/sys.h"
/* The 0-based attempt the last signature succeeded on (mldsa_attempts.c). */
extern uint16_t mldsa_attempts_last;
static MLD_INLINE void mld_sign_hook_finish(uint16_t attempt)
{
    mldsa_attempts_last = attempt;
}
#endif

#endif /* MLDSA_ATTEMPTS_CONFIG_H */
