/*
 * user_settings.h - wolfCrypt for the E4 vector generator (ground/e4_sign, host only; stage 17, 2026-11-02):
 * LMS (sign and verify), ECDSA P-256, SHA-256, SHAKE256, the Hash DRBG seeded by e4_seed() (deterministic: the
 * vectors are a function of the seed; NOT A CRYPTOGRAPHIC SEED, test vectors only).
 */
#ifndef E4_SIGN_USER_SETTINGS_H
#define E4_SIGN_USER_SETTINGS_H

#define WOLFCRYPT_ONLY
#define SINGLE_THREADED
#define NO_FILESYSTEM
#define NO_DEV_RANDOM
#define NO_MAIN_DRIVER
#define WOLFSSL_IGNORE_FILE_WARN

#ifndef __ASSEMBLER__
extern int e4_seed(unsigned char *out, unsigned int sz);
#endif
#define CUSTOM_RAND_GENERATE_SEED e4_seed
#define HAVE_HASHDRBG

/* LMS (RFC 8554): one level, height 10, Winternitz 8 (WC_LMS_PARM_L1_H10_W8), SHA-256 with n = m = 32. */
#define WOLFSSL_HAVE_LMS
#define WOLFSSL_WC_LMS

/* ECDSA P-256 over SHA-256. */
#define HAVE_ECC
#define ECC_USER_CURVES
#define ECC_TIMING_RESISTANT
#define WOLFSSL_SP_MATH_ALL
#define WOLFSSL_HAVE_SP_ECC

/* SHAKE256: ML-DSA's mu (tr || M'), for the external-mu check. */
#define WOLFSSL_SHA3
#define WOLFSSL_SHAKE256

#define NO_RSA
#define NO_DH
#define NO_DSA
#define NO_MD4
#define NO_MD5
#define NO_RC4
#define NO_DES3
#define NO_PSK
#define NO_PWDBASED
#define NO_OLD_TLS

#endif /* E4_SIGN_USER_SETTINGS_H */
