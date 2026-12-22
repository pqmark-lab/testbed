/*
 * wolfcrypt/user_settings.h - wolfSSL configuration of the E1 impl `wolfcrypt`.
 *
 * The E2 client's file, unchanged, then the smallest overlay that lets E1
 * measure every set and operation (stage 12a): the E2 client needs only
 * ML-KEM-768 and ML-DSA-44/65 verification, E1 needs ML-KEM-512/768/1024 and
 * ML-DSA-44/65/87 key generation, signing and verification. Everything that
 * selects code or timing (CRYPTO=asm|generic via E2_CRYPTO_ASM, SP math,
 * WOLFSSL_SMALL_STACK, Keccak, the Thumb-2 assembly) comes from the E2 file
 * as it is. docs/qualification/wolfcrypt.md lists the four undefs.
 */
#ifndef E1_WOLFCRYPT_USER_SETTINGS_H
#define E1_WOLFCRYPT_USER_SETTINGS_H

#include "../../e2_client/user_settings.h"

#undef WOLFSSL_NO_ML_KEM_512
#undef WOLFSSL_NO_ML_KEM_1024
#undef WOLFSSL_NO_ML_DSA_87
#undef WOLFSSL_MLDSA_VERIFY_ONLY

#endif /* E1_WOLFCRYPT_USER_SETTINGS_H */
