/*
 * user_settings.h - the whole wolfSSL configuration of the E2 client.
 *
 * libs/wolfssl is never modified: wolfSSL is built with
 * -DWOLFSSL_USER_SETTINGS and this directory on the include path, for the
 * L552 and for the host build alike (the host build only adds E2_HOST, for
 * the clock). Every choice below that changes what is measured is listed
 * in firmware/e2_client/README.md.
 *
 * Feature set (stage 8): DTLS 1.3 client only, TLS 1.3 key shares
 * X25519MLKEM768 (hybrid), pure ML-KEM-768 and X25519; ECDSA P-256 and
 * ML-DSA-44/65 certificate verification; PSK (psk_dhe_ke); no filesystem,
 * no OS, custom I/O callbacks (e2_client.c on link_iface.h), allocator
 * hooks with a high-water mark (e2_alloc.c), seed from the harness's
 * deterministic RNG (TEST ONLY, never for real keys).
 *
 * Two crypto variants, chosen by the Makefile (CRYPTO=, the `crypto` column
 * of the E2 rows):
 *   generic  (E2_CRYPTO_GENERIC) the configuration of the first spike:
 *            portable C everywhere. CURVE25519_SMALL (byte-wise field
 *            arithmetic), WOLFSSL_SP_MATH_ALL + WOLFSSL_SP_SMALL for P-256,
 *            wolfCrypt's C ML-KEM (wc_mlkem.c, wc_mlkem_poly.c) and C
 *            Keccak (sha3.c), C AES and SHA-2.
 *   asm      (E2_CRYPTO_ASM) wolfSSL's assembly for this core: single-
 *            precision math with the Cortex-M assembly for P-256
 *            (WOLFSSL_HAVE_SP_ECC + WOLFSSL_SP_ARM_CORTEX_M_ASM, sp_cortexm.c),
 *            and WOLFSSL_ARMASM + WOLFSSL_ARMASM_THUMB2 for Curve25519
 *            (thumb2-curve25519.S), ML-KEM (thumb2-mlkem-asm.S), Keccak
 *            (thumb2-sha3-asm.S), SHA-256/512 and AES (thumb2-*.S). No small
 *            variants. The ML-KEM algorithm code stays wc_mlkem.c; only its
 *            polynomial arithmetic and Keccak run in assembly.






 */
#ifndef E2_USER_SETTINGS_H
#define E2_USER_SETTINGS_H








/* ---- platform ----------------------------------------------------------- */
#define SINGLE_THREADED
#define NO_FILESYSTEM
#define NO_WRITEV
#define WOLFSSL_NO_SOCK
#define WOLFSSL_USER_IO        /* I/O callbacks only (e2_client.c) */
#define WOLFSSL_IGNORE_FILE_WARN
#define NO_DEV_RANDOM
#define NO_MAIN_DRIVER
#define BENCH_EMBEDDED
#define WOLFSSL_SMALL_STACK    /* large temporaries on the heap: counted by e2_alloc.c */
#define NO_ERROR_STRINGS
#define WOLFSSL_NO_ATOMICS

/* Seed for the Hash DRBG: e2_seed() draws from the harness's seeded
 * xoshiro256** (bench_rng.c), so the client's side of every handshake is a
 * function of (seed, trial). NOT A CRYPTOGRAPHIC SEED. */
#ifndef __ASSEMBLER__ /* also included by wolfSSL's .S files (CRYPTO=asm) */
extern int e2_seed(unsigned char *out, unsigned int sz);
#endif
#define CUSTOM_RAND_GENERATE_SEED e2_seed
#define HAVE_HASHDRBG

/* Time: USER_TICKS makes wolfSSL call LowResTimer() (seconds, DTLS
 * timeouts) and TimeNowInMilliseconds() (DTLS 1.3 retransmission, PSK
 * ticket age), both from the cycle counter (e2_client.c), which SysTick
 * keeps extended to 64 bits (bench_counter_poll). No wall clock, so
 * certificate validity dates are never checked. Makefile THROTTLE sets
 * E2_THROTTLE:
 *   0 (off; every E2 run before 2026-10-25): NO_ASN_TIME, no
 *     ASN time at all. It also compiles out wolfSSL's only DTLS 1.3 resend
 *     throttle (DTLS13_MIN_RTX_INTERVAL, 1000 ms, in Dtls13RtxSendBuffered,
 *     src/dtls13.c, under #ifndef NO_ASN_TIME).
 *   1 (on, the default since 2026-10-25): ASN time from the same counter, XTIME() = e2_time() (seconds
 *     from E2_TIME_EPOCH) and XGMTIME = e2_gmtime(); NO_ASN_TIME_CHECK
 *     skips only the date checks (ASN_BEFORE/AFTER_DATE_E; no OCSP or CRL
 *     here), and the throttle is compiled in as wolfSSL ships it. */
#define USER_TICKS
#define WOLFSSL_32BIT_MILLI_TIME
#ifndef E2_THROTTLE
#define E2_THROTTLE 1
#endif
#if E2_THROTTLE
#ifndef __ASSEMBLER__  /* the Thumb-2 .S files include this file too */
#include <time.h>     /* time_t, struct tm (HAVE_TIME_T_TYPE, HAVE_TM_TYPE) */
#endif
#define TIME_OVERRIDES
#define XTIME e2_time
#define XGMTIME e2_gmtime
#define HAVE_TIME_T_TYPE
#define HAVE_TM_TYPE
#define NO_ASN_TIME_CHECK
#else
#define NO_ASN_TIME
#endif

/* ---- protocol ----------------------------------------------------------- */
#define NO_WOLFSSL_SERVER
#define WOLFSSL_TLS13
#define WOLFSSL_NO_TLS12
#define NO_OLD_TLS
#define WOLFSSL_DTLS
#define WOLFSSL_DTLS13
#define WOLFSSL_DTLS_MTU       /* wolfSSL_dtls_set_mtu() for small-MTU links */
#define WOLFSSL_DTLS_CH_FRAG   /* an ML-KEM ClientHello exceeds one datagram */
/* Record numbers remembered per retransmitted DTLS 1.3 message (wolfSSL's
 * internal.h default, as shipped, is 3; stage 8c, docs/wolfssl_ack_loop.md).
 * Makefile RETRANS_RN=3|16|255 sets E2_RETRANS_RN for every unit, wolfSSL's too:
 * the value sizes a struct (8 B per entry per buffered message; 255 is the
 * largest the byte-wide Dtls13RtxRecord.rnIdx handles as written). */
#ifndef E2_RETRANS_RN
#define E2_RETRANS_RN 3
#endif
#ifndef DTLS13_RETRANS_RN_SIZE
#define DTLS13_RETRANS_RN_SIZE E2_RETRANS_RN
#endif
#define HAVE_TLS_EXTENSIONS
#define HAVE_SUPPORTED_CURVES
#define HAVE_HKDF
#define NO_SESSION_CACHE
#define WOLFSSL_NO_DEF_TICKET_ENC_CB

/* PSK, cell (e): psk_dhe_ke with the key share (TLS 1.3 PSK needs it on). */
/* (NO_PSK is not defined.) */

/* ---- key exchange ------------------------------------------------------- */
#define WOLFSSL_HAVE_MLKEM
#define WOLFSSL_WC_MLKEM
#define WOLFSSL_NO_ML_KEM_512
#define WOLFSSL_NO_ML_KEM_1024
#define WOLFSSL_PQC_HYBRIDS    /* X25519MLKEM768 (4588) */
/* WOLFSSL_TLS_NO_MLKEM_STANDALONE stays undefined: cell (d) offers pure
 * ML-KEM-768 (group 513). */
#define HAVE_CURVE25519
#if !defined(E2_CRYPTO_ASM)
#define CURVE25519_SMALL
#endif
#define WOLFSSL_SHA3
#define WOLFSSL_SHAKE128
#define WOLFSSL_SHAKE256

/* ---- authentication ----------------------------------------------------- */
#define HAVE_ECC
#define ECC_USER_CURVES        /* P-256 only */
#define ECC_SHAMIR
#define ECC_TIMING_RESISTANT
#define TFM_TIMING_RESISTANT
#if defined(E2_CRYPTO_ASM)
#define WOLFSSL_SP_MATH_ALL
#define WOLFSSL_HAVE_SP_ECC
#define WOLFSSL_SP_ARM_CORTEX_M_ASM
#define WOLFSSL_SP_NO_3072
#define WOLFSSL_SP_NO_2048
#define WOLFSSL_ARMASM
#define WOLFSSL_ARMASM_THUMB2
#define WOLFSSL_ARMASM_NO_HW_CRYPTO
#define WOLFSSL_ARMASM_NO_NEON
#else
#define WOLFSSL_SP_MATH_ALL
#define WOLFSSL_SP_SMALL
#endif
#define WOLFSSL_HAVE_MLDSA
#define WOLFSSL_WC_MLDSA
#define WOLFSSL_MLDSA_VERIFY_ONLY
#define WOLFSSL_NO_ML_DSA_87
#define WOLFSSL_ASN_TEMPLATE
#define NO_RSA
#define NO_DH
#define NO_DSA

/* ---- record protection ---------------------------------------------------- */
/* One suite in every cell: TLS13-AES256-GCM-SHA384, the example server's
 * default PSK suite (wolfssl/test.h) and its first choice with certificates. */
#define HAVE_AESGCM
#define GCM_SMALL
#define WOLFSSL_AES_256
#define WOLFSSL_AES_DIRECT     /* DTLS 1.3 record-number encryption */
#define WOLFSSL_SHA384
#define WOLFSSL_SHA512
#define NO_AES_CBC

/* ---- removed -------------------------------------------------------------- */
#define NO_MD4
#define NO_MD5
#define NO_SHA
#define NO_DES3
#define NO_DES3_TLS_SUITES
#define NO_RC4
#define NO_PWDBASED
#define NO_PKCS12
#define NO_PKCS8

#endif /* E2_USER_SETTINGS_H */
