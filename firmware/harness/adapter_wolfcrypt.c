/*
 * adapter_wolfcrypt.c - wolfCrypt (libs/wolfssl, v5.9.4-stable), ML-KEM and ML-DSA.
 *
 * The same wolfSSL tree and configuration as the E2 client (stage 12a):
 * wolfcrypt/user_settings.h includes firmware/e2_client/user_settings.h and
 * only re-enables what the client compiles out (ML-KEM-512/1024, ML-DSA-87,
 * ML-DSA key generation and signing). CRYPTO=asm|generic in the Makefile is
 * the client's CRYPTO= (E2_CRYPTO_ASM: wolfSSL's Thumb-2 assembly for
 * ML-KEM's polynomial arithmetic and Keccak; generic: its portable C), so the
 * impl labels are wolfcrypt_asm and wolfcrypt_generic. Compiled only with
 * LIB=wolfcrypt (-DCRYPTO_ADAPTER_WOLFCRYPT). All six sets in one image.
 *
 * Randomness: wolfCrypt's explicit-randomness entry points, fed from
 * randombytes() (bench_rng.c) in PQClean's order and sizes, so kat.c's
 * digests compare with the host PQClean reference:
 *   ML-KEM keygen  wc_MlKemKey_MakeKeyWithRandom(d || z, 64 B, one call)
 *   ML-KEM encaps  wc_MlKemKey_EncapsulateWithRandom(m, 32 B)
 *   ML-DSA keygen  wc_MlDsaKey_MakeKeyFromSeed(xi, 32 B)
 *   ML-DSA sign    wc_MlDsaKey_SignCtxWithSeed(rnd, 32 B; hedged, empty context)
 *   ML-DSA sign_mu wc_MlDsaKey_SignMuWithSeed(mu, rnd): same rnd draw as sign,
 *                  so with the same RNG state both give the same signature.
 * wolfSSL's DRBG is never used here; its seed hook e2_seed (user_settings.h)
 * is defined below so the image links, and does not touch randombytes().
 *
 * Every operation creates its key object (wc_MlKemKey_New / wc_MlDsaKey_New,
 * on wolfSSL's heap), decodes or imports the byte-string keys, runs, and
 * frees the key: no context lives across calls, as with the other adapters.
 * The decode / import is inside the timed operation.
 *
 * Heap: WOLFSSL_SMALL_STACK (the E2 setting) puts wolfCrypt's large
 * temporaries on the heap, which the painted stack does not see. The E2
 * client's counting allocator (firmware/e2_client/e2_alloc.c) is installed,
 * as in E2, and each operation's heap peak (bytes requested by wolfSSL, as
 * peak_heap in the E2 rows) is kept per set and operation. After the last
 * row, before #end, crypto_adapter_trailer() prints
 *   #heap,<alg>,<impl>,<op>,<peak bytes>,<most allocations in one call>
 * which e1_summary adds to the stack for the RAM figure. The bookkeeping in
 * the timed path is the allocator's counting (also in every E2 run) and one
 * reset and read per operation.
 *
 * Return values: wolfCrypt's codes (negative) are passed through; a verify
 * that runs but rejects returns -1, as the other adapters do.
 */
#if defined(CRYPTO_ADAPTER_WOLFCRYPT)

#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#include "bench.h"
#include "bench_rng.h"
#include "crypto_iface.h"
#include "../e2_client/e2_alloc.h" /* not via -I: that directory also holds E2's user_settings.h */

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/wolfcrypt/sha3.h>
#include <wolfssl/wolfcrypt/wc_mldsa.h>
#include <wolfssl/wolfcrypt/wc_mlkem.h>

#ifndef CRYPTO_LIB_COMMIT
#define CRYPTO_LIB_COMMIT "unknown"
#endif
#ifndef WOLFCRYPT_IMPL
#define WOLFCRYPT_IMPL "wolfcrypt_unknown"
#endif

/* ---- wolfSSL's platform hooks (user_settings.h) ----------------------------------------------- */

int e2_seed(unsigned char *out, unsigned int sz);
time_t e2_time(time_t *t);
struct tm *e2_gmtime(const time_t *t, struct tm *tmp);

/* The DRBG seed: a fixed counter pattern (TEST ONLY), not randombytes(), so a DRBG that wolfSSL might
 * instantiate cannot shift the random stream kat.c compares. No path here instantiates one. */
int e2_seed(unsigned char *out, unsigned int sz)
{
    static unsigned char ctr;
    unsigned int i;
    for (i = 0; i < sz; i++) {
        out[i] = ctr++;
    }
    return 0;
}

time_t e2_time(time_t *t)
{
    if (t != NULL) {
        *t = 0;
    }
    return 0;
}

struct tm *e2_gmtime(const time_t *t, struct tm *tmp)
{
    (void)t;
    memset(tmp, 0, sizeof *tmp);
    return tmp;
}

/* ---- bounded heap (boards) -------------------------------------------------------------------- */

#if defined(BENCH_BOARD_HZ)
/* newlib's nosys _sbrk grows the heap from `end` without a limit, into the stack. Here it stops at
 * the board linker script's _heap_limit (below the stack reserve when the stack sits above the heap;
 * the end of RAM when it sits below, the L552's STACK_REGION=sram1 layout), so a set whose heap does
 * not fit fails with wolfCrypt's MEMORY_E instead of overwriting the painted stack. */
extern char end;
extern char _heap_limit;
void *_sbrk(ptrdiff_t incr);

void *_sbrk(ptrdiff_t incr)
{
    static char *brk;
    char *limit = &_heap_limit;
    char *prev;
    if (brk == NULL) {
        brk = &end;
    }
    if (incr > 0 && (uintptr_t)(limit - brk) < (uintptr_t)incr) {
        return (void *)-1;
    }
    prev = brk;
    brk += incr;
    return prev;
}
#endif

/* ---- heap bookkeeping ------------------------------------------------------------------------- */

enum { OP_KEYPAIR, OP_ENC_SIGN, OP_DEC_VERIFY, OP_SIGN_MU, N_OPS };
enum { A_KEM512, A_KEM768, A_KEM1024, A_DSA44, A_DSA65, A_DSA87, N_ALGS };

static const char *const alg_name[N_ALGS] = {"ML-KEM-512", "ML-KEM-768", "ML-KEM-1024",
                                             "ML-DSA-44", "ML-DSA-65", "ML-DSA-87"};
static const char *const kem_op[N_OPS] = {"keypair", "encaps", "decaps", ""};
static const char *const sig_op[N_OPS] = {"keypair", "sign", "verify", "sign_mu"};

static size_t heap_peak[N_ALGS][N_OPS];
static uint32_t heap_allocs[N_ALGS][N_OPS];
static uint8_t heap_seen[N_ALGS][N_OPS];
static int alloc_installed;

static void heap_begin(void)
{
    if (!alloc_installed) {
        (void)e2_alloc_install();
        alloc_installed = 1;
    }
    e2_alloc_reset_peak();
}

static void heap_end(int alg, int op)
{
    e2_alloc_stats_t s;
    e2_alloc_get_stats(&s);
    if (s.peak > heap_peak[alg][op]) {
        heap_peak[alg][op] = s.peak;
    }
    if (s.allocs > heap_allocs[alg][op]) {
        heap_allocs[alg][op] = s.allocs;
    }
    heap_seen[alg][op] = 1;
}

static size_t put_s(char *b, size_t n, size_t cap, const char *s)
{
    while (*s != '\0' && n + 1u < cap) {
        b[n++] = *s++;
    }
    b[n] = '\0';
    return n;
}

static size_t put_u(char *b, size_t n, size_t cap, unsigned long v)
{
    char d[21];
    size_t k = 0;
    do {
        d[k++] = (char)('0' + (int)(v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (k > 0 && n + 1u < cap) {
        b[n++] = d[--k];
    }
    b[n] = '\0';
    return n;
}

void crypto_adapter_trailer(void)
{
    int a, o;
    for (a = 0; a < N_ALGS; a++) {
        for (o = 0; o < N_OPS; o++) {
            char line[96];
            size_t n = 0;
            if (!heap_seen[a][o]) {
                continue;
            }
            n = put_s(line, n, sizeof line, "#heap,");
            n = put_s(line, n, sizeof line, alg_name[a]);
            n = put_s(line, n, sizeof line, "," WOLFCRYPT_IMPL ",");
            n = put_s(line, n, sizeof line, a <= A_KEM1024 ? kem_op[o] : sig_op[o]);
            n = put_s(line, n, sizeof line, ",");
            n = put_u(line, n, sizeof line, (unsigned long)heap_peak[a][o]);
            n = put_s(line, n, sizeof line, ",");
            (void)put_u(line, n, sizeof line, (unsigned long)heap_allocs[a][o]);
            bench_emit_line(line);
        }
    }
}

/* ---- ML-KEM ----------------------------------------------------------------------------------- */

static int kem_keypair_t(int alg, int type, uint8_t *pk, size_t pk_len, uint8_t *sk, size_t sk_len)
{
    uint8_t coins[2 * WC_ML_KEM_SYM_SZ];
    MlKemKey *key;
    int rc;
    heap_begin();
    randombytes(coins, sizeof coins);
    key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    if (key == NULL) {
        heap_end(alg, OP_KEYPAIR);
        return MEMORY_E;
    }
    rc = wc_MlKemKey_MakeKeyWithRandom(key, coins, (int)sizeof coins);
    if (rc == 0) {
        rc = wc_MlKemKey_EncodePublicKey(key, pk, (word32)pk_len);
    }
    if (rc == 0) {
        rc = wc_MlKemKey_EncodePrivateKey(key, sk, (word32)sk_len);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    heap_end(alg, OP_KEYPAIR);
    return rc;
}

static int kem_encaps_t(int alg, int type, uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pk_len)
{
    uint8_t m[WC_ML_KEM_ENC_RAND_SZ];
    MlKemKey *key;
    int rc;
    heap_begin();
    randombytes(m, sizeof m);
    key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    if (key == NULL) {
        heap_end(alg, OP_ENC_SIGN);
        return MEMORY_E;
    }
    rc = wc_MlKemKey_DecodePublicKey(key, pk, (word32)pk_len);
    if (rc == 0) {
        rc = wc_MlKemKey_EncapsulateWithRandom(key, ct, ss, m, (int)sizeof m);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    heap_end(alg, OP_ENC_SIGN);
    return rc;
}

static int kem_decaps_t(int alg, int type, uint8_t *ss, const uint8_t *ct, size_t ct_len, const uint8_t *sk,
                        size_t sk_len)
{
    MlKemKey *key;
    int rc;
    heap_begin();
    key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    if (key == NULL) {
        heap_end(alg, OP_DEC_VERIFY);
        return MEMORY_E;
    }
    rc = wc_MlKemKey_DecodePrivateKey(key, sk, (word32)sk_len);
    if (rc == 0) {
        rc = wc_MlKemKey_Decapsulate(key, ss, ct, (word32)ct_len);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    heap_end(alg, OP_DEC_VERIFY);
    return rc;
}



static int v1_encaps_t(int type, uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,
                       const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    MlKemKey *key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    int rc;
    if (key == NULL) {
        return MEMORY_E;
    }
    rc = wc_MlKemKey_DecodePublicKey(key, pk, (word32)pklen);
    if (rc == 0) {
        rc = wc_MlKemKey_EncapsulateWithRandom(key, ct, ss, coins, (int)CRYPTO_KEM_ENCAPS_COINS);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    return rc;
}

static int v1_decaps_t(int type, uint8_t *ss, const uint8_t *ct, size_t ctlen, const uint8_t *sk, size_t sklen)
{
    MlKemKey *key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    int rc;
    if (key == NULL) {
        return MEMORY_E;
    }
    rc = wc_MlKemKey_DecodePrivateKey(key, sk, (word32)sklen);
    if (rc == 0) {
        rc = wc_MlKemKey_Decapsulate(key, ss, ct, (word32)ctlen);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    return rc;
}

static int v1_keypair_seed_t(int type, uint8_t *pk, size_t pk_len, uint8_t *sk, size_t sk_len, const uint8_t *seed,
                             size_t seedlen)
{
    MlKemKey *key = wc_MlKemKey_New(type, NULL, INVALID_DEVID);
    int rc;
    if (key == NULL) {
        return MEMORY_E;
    }
    rc = wc_MlKemKey_MakeKeyWithRandom(key, seed, (int)seedlen);
    if (rc == 0) {
        rc = wc_MlKemKey_EncodePublicKey(key, pk, (word32)pk_len);
    }
    if (rc == 0) {
        rc = wc_MlKemKey_EncodePrivateKey(key, sk, (word32)sk_len);
    }
    (void)wc_MlKemKey_Delete(key, NULL);
    return rc;
}

#define KEM(set, A, TYPE, LEVEL)                                                                         \
    static int kem##set##_v1_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,          \
                                    const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])                       \
    {                                                                                                    \
        return v1_encaps_t(TYPE, ct, ss, pk, pklen, coins);                                              \
    }                                                                                                    \
    static int kem##set##_v1_decaps(uint8_t *ss, const uint8_t *ct, size_t ctlen, const uint8_t *sk,    \
                                    size_t sklen)                                                        \
    {                                                                                                    \
        return v1_decaps_t(TYPE, ss, ct, ctlen, sk, sklen);                                              \
    }                                                                                                    \
    static int kem##set##_v1_keypair_seed(uint8_t *pk, uint8_t *sk, const uint8_t *seed, size_t seedlen)\
    {                                                                                                    \
        return v1_keypair_seed_t(TYPE, pk, WC_ML_KEM_##set##_PUBLIC_KEY_SIZE, sk,                       \
                                 WC_ML_KEM_##set##_PRIVATE_KEY_SIZE, seed, seedlen);                     \
    }                                                                                                    \
    static int kem##set##_keypair(uint8_t *pk, uint8_t *sk)                                             \
    {                                                                                                    \
        return kem_keypair_t(A, TYPE, pk, WC_ML_KEM_##set##_PUBLIC_KEY_SIZE, sk,                        \
                             WC_ML_KEM_##set##_PRIVATE_KEY_SIZE);                                        \
    }                                                                                                    \
    static int kem##set##_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk)                           \
    {                                                                                                    \
        return kem_encaps_t(A, TYPE, ct, ss, pk, WC_ML_KEM_##set##_PUBLIC_KEY_SIZE);                    \
    }                                                                                                    \
    static int kem##set##_decaps(uint8_t *ss, const uint8_t *ct, const uint8_t *sk)                     \
    {                                                                                                    \
        return kem_decaps_t(A, TYPE, ss, ct, WC_ML_KEM_##set##_CIPHER_TEXT_SIZE, sk,                    \
                            WC_ML_KEM_##set##_PRIVATE_KEY_SIZE);                                         \
    }                                                                                                    \
    static const crypto_alg_t ml_kem_##set = {                                                           \
        .name = "ML-KEM-" #set,                                                                          \
        .impl = WOLFCRYPT_IMPL,                                                                          \
        .kind = CRYPTO_KIND_KEM,                                                                         \
        .security_level = LEVEL,                                                                         \
        .pk_bytes = WC_ML_KEM_##set##_PUBLIC_KEY_SIZE,                                                   \
        .sk_bytes = WC_ML_KEM_##set##_PRIVATE_KEY_SIZE,                                                  \
        .ct_bytes = WC_ML_KEM_##set##_CIPHER_TEXT_SIZE,                                                  \
        .ss_bytes = WC_ML_KEM_SS_SZ,                                                                     \
        .kem_keypair = kem##set##_keypair,                                                               \
        .kem_encaps = kem##set##_encaps,                                                                 \
        .kem_decaps = kem##set##_decaps,                                                                 \
        .v1_caps = CRYPTO_V1_CAP_PKLEN | CRYPTO_V1_CAP_SKLEN | CRYPTO_V1_CAP_CTLEN | CRYPTO_V1_CAP_SEEDLEN, \
        .v1_kem_encaps = kem##set##_v1_encaps,                                                           \
        .v1_kem_decaps = kem##set##_v1_decaps,                                                           \
        .v1_kem_keypair_seed = kem##set##_v1_keypair_seed,                                               \
    };

KEM(512, A_KEM512, WC_ML_KEM_512, 1)
KEM(768, A_KEM768, WC_ML_KEM_768, 3)
KEM(1024, A_KEM1024, WC_ML_KEM_1024, 5)

/* ---- ML-DSA ----------------------------------------------------------------------------------- */

#define SEED_BYTES 32u
#define TR_BYTES 64u

static wc_MlDsaKey *dsa_new(byte level)
{
    wc_MlDsaKey *key = wc_MlDsaKey_New(NULL, INVALID_DEVID);
    if (key != NULL && wc_MlDsaKey_SetParams(key, level) != 0) {
        (void)wc_MlDsaKey_Delete(key, NULL);
        key = NULL;
    }
    return key;
}

static int dsa_keypair_t(int alg, byte level, uint8_t *pk, size_t pk_len, uint8_t *sk, size_t sk_len)
{
    uint8_t xi[SEED_BYTES];
    wc_MlDsaKey *key;
    word32 n;
    int rc;
    heap_begin();
    randombytes(xi, sizeof xi);
    key = dsa_new(level);
    if (key == NULL) {
        heap_end(alg, OP_KEYPAIR);
        return MEMORY_E;
    }
    rc = wc_MlDsaKey_MakeKeyFromSeed(key, xi);
    n = (word32)pk_len;
    if (rc == 0) {
        rc = wc_MlDsaKey_ExportPubRaw(key, pk, &n);
    }
    n = (word32)sk_len;
    if (rc == 0) {
        rc = wc_MlDsaKey_ExportPrivRaw(key, sk, &n);
    }
    (void)wc_MlDsaKey_Delete(key, NULL);
    heap_end(alg, OP_KEYPAIR);
    return rc;
}

static int dsa_sign_t(int alg, byte level, uint8_t *sig, size_t *siglen, size_t sig_max, const uint8_t *msg,
                      size_t msglen, const uint8_t *sk, size_t sk_len)
{
    uint8_t rnd[SEED_BYTES];
    wc_MlDsaKey *key;
    word32 n = (word32)sig_max;
    int rc;
    heap_begin();
    randombytes(rnd, sizeof rnd);
    key = dsa_new(level);
    if (key == NULL) {
        heap_end(alg, OP_ENC_SIGN);
        return MEMORY_E;
    }
    rc = wc_MlDsaKey_ImportPrivRaw(key, sk, (word32)sk_len);
    if (rc == 0) {
        rc = wc_MlDsaKey_SignCtxWithSeed(key, NULL, 0, sig, &n, msg, (word32)msglen, rnd);
    }
    (void)wc_MlDsaKey_Delete(key, NULL);
    heap_end(alg, OP_ENC_SIGN);
    *siglen = (rc == 0) ? n : 0;
    return rc;
}

static int dsa_sign_mu_t(int alg, byte level, uint8_t *sig, size_t *siglen, size_t sig_max,
                         const uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *sk, size_t sk_len)
{
    uint8_t rnd[SEED_BYTES];
    wc_MlDsaKey *key;
    word32 n = (word32)sig_max;
    int rc;
    heap_begin();
    randombytes(rnd, sizeof rnd);
    key = dsa_new(level);
    if (key == NULL) {
        heap_end(alg, OP_SIGN_MU);
        return MEMORY_E;
    }
    rc = wc_MlDsaKey_ImportPrivRaw(key, sk, (word32)sk_len);
    if (rc == 0) {
        rc = wc_MlDsaKey_SignMuWithSeed(key, sig, &n, mu, CRYPTO_MU_BYTES, rnd);
    }
    (void)wc_MlDsaKey_Delete(key, NULL);
    heap_end(alg, OP_SIGN_MU);
    *siglen = (rc == 0) ? n : 0;
    return rc;
}

static int dsa_verify_t(int alg, byte level, const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,
                        const uint8_t *pk, size_t pk_len)
{
    wc_MlDsaKey *key;
    int res = 0;
    int rc;
    heap_begin();
    key = dsa_new(level);
    if (key == NULL) {
        heap_end(alg, OP_DEC_VERIFY);
        return MEMORY_E;
    }
    rc = wc_MlDsaKey_ImportPubRaw(key, pk, (word32)pk_len);
    if (rc == 0) {
        rc = wc_MlDsaKey_VerifyCtx(key, sig, (word32)siglen, NULL, 0, msg, (word32)msglen, &res);
    }
    (void)wc_MlDsaKey_Delete(key, NULL);
    heap_end(alg, OP_DEC_VERIFY);
    if (rc == 0 && res != 1) {
        rc = -1;
    }
    return rc;
}




static int v1_verify_t(byte level, const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,
                       const uint8_t *ctx, size_t ctxlen, const uint8_t *pk, size_t pklen)
{
    wc_MlDsaKey *key = dsa_new(level);
    int res = 0;
    int rc;
    if (key == NULL) {
        return MEMORY_E;
    }
    rc = wc_MlDsaKey_ImportPubRaw(key, pk, (word32)pklen);
    if (rc == 0) {


        rc = wc_MlDsaKey_VerifyCtx(key, sig, (word32)siglen, ctx, (byte)ctxlen, msg, (word32)msglen, &res);
    }
    (void)wc_MlDsaKey_Delete(key, NULL);
    return rc != 0 ? rc : (res == 1 ? 0 : 1);
}

/* Unmeasured preparation for sign_mu: mu = SHAKE256(tr || 0x00 || 0x00 || msg, 64), tr from the secret
 * key (FIPS 204 skEncode: rho, K, tr), with wolfCrypt's SHAKE256. */
static int dsa_mu(uint8_t mu[CRYPTO_MU_BYTES], const uint8_t *msg, size_t msglen, const uint8_t *sk)
{
    static const uint8_t prefix[2] = {0x00u, 0x00u};
    wc_Shake shake;
    int rc = wc_InitShake256(&shake, NULL, INVALID_DEVID);
    if (rc == 0) {
        rc = wc_Shake256_Update(&shake, sk + 2u * SEED_BYTES, TR_BYTES);
    }
    if (rc == 0) {
        rc = wc_Shake256_Update(&shake, prefix, sizeof prefix);
    }
    if (rc == 0) {
        rc = wc_Shake256_Update(&shake, msg, (word32)msglen);
    }
    if (rc == 0) {
        rc = wc_Shake256_Final(&shake, mu, CRYPTO_MU_BYTES);
    }
    wc_Shake256_Free(&shake);
    return rc;
}

#define DSA(set, A, LEVEL, NIST)                                                                         \
    static int dsa##set##_v1_verify(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,  \
                                    const uint8_t *ctx, size_t ctxlen, const uint8_t *pk, size_t pklen)  \
    {                                                                                                    \
        return v1_verify_t(LEVEL, sig, siglen, msg, msglen, ctx, ctxlen, pk, pklen);                     \
    }                                                                                                    \
    static int dsa##set##_keypair(uint8_t *pk, uint8_t *sk)                                             \
    {                                                                                                    \
        return dsa_keypair_t(A, LEVEL, pk, WC_MLDSA_##set##_PUB_KEY_SIZE, sk, WC_MLDSA_##set##_KEY_SIZE); \
    }                                                                                                    \
    static int dsa##set##_sign(uint8_t *sig, size_t *siglen, const uint8_t *msg, size_t msglen,         \
                               const uint8_t *sk)                                                        \
    {                                                                                                    \
        return dsa_sign_t(A, LEVEL, sig, siglen, WC_MLDSA_##set##_SIG_SIZE, msg, msglen, sk,            \
                          WC_MLDSA_##set##_KEY_SIZE);                                                \
    }                                                                                                    \
    static int dsa##set##_sign_mu(uint8_t *sig, size_t *siglen, const uint8_t mu[CRYPTO_MU_BYTES],      \
                                  const uint8_t *sk)                                                     \
    {                                                                                                    \
        return dsa_sign_mu_t(A, LEVEL, sig, siglen, WC_MLDSA_##set##_SIG_SIZE, mu, sk,                  \
                             WC_MLDSA_##set##_KEY_SIZE);                                             \
    }                                                                                                    \
    static int dsa##set##_verify(const uint8_t *sig, size_t siglen, const uint8_t *msg, size_t msglen,  \
                                 const uint8_t *pk)                                                      \
    {                                                                                                    \
        return dsa_verify_t(A, LEVEL, sig, siglen, msg, msglen, pk, WC_MLDSA_##set##_PUB_KEY_SIZE);     \
    }                                                                                                    \
    static const crypto_alg_t ml_dsa_##set = {                                                           \
        .name = "ML-DSA-" #set,                                                                          \
        .impl = WOLFCRYPT_IMPL,                                                                          \
        .kind = CRYPTO_KIND_SIG,                                                                         \
        .security_level = NIST,                                                                          \
        .pk_bytes = WC_MLDSA_##set##_PUB_KEY_SIZE,                                                       \
        .sk_bytes = WC_MLDSA_##set##_KEY_SIZE,                                                       \
        .sig_bytes = WC_MLDSA_##set##_SIG_SIZE,                                                          \
        .sig_keypair = dsa##set##_keypair,                                                               \
        .sig_sign = dsa##set##_sign,                                                                     \
        .sig_verify = dsa##set##_verify,                                                                 \
        .sig_mu = dsa_mu,                                                                                \
        .sig_sign_mu = dsa##set##_sign_mu,                                                               \
        .v1_caps = CRYPTO_V1_CAP_PKLEN | CRYPTO_V1_CAP_SIGLEN | CRYPTO_V1_CAP_CTX,                       \
        .v1_sig_verify = dsa##set##_v1_verify,                                                           \
    };

DSA(44, A_DSA44, WC_ML_DSA_44, 2)
DSA(65, A_DSA65, WC_ML_DSA_65, 3)
DSA(87, A_DSA87, WC_ML_DSA_87, 5)

static const crypto_alg_t *const algs[] = {&ml_kem_512, &ml_kem_768, &ml_kem_1024,
                                           &ml_dsa_44, &ml_dsa_65, &ml_dsa_87};

const crypto_adapter_t crypto_adapter = {
    .name = "wolfcrypt",
    .lib_commit = CRYPTO_LIB_COMMIT,
    .algs = algs,
    .n_algs = sizeof algs / sizeof algs[0],
};

#else
typedef int adapter_wolfcrypt_not_selected; /* ISO C forbids an empty translation unit */
#endif
