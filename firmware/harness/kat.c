/*
 * kat.c - known-answer self-test through crypto_iface.h (2026-10-25).
 *
 * Not a measurement: nothing here is timed. For each requested algorithm
 * and each vector k = 0..n-1, the RNG is seeded with seed + k and the
 * library's own operations run in the suite's order (keypair, encaps,
 * decaps; or keypair, sign, verify). Every output is reduced to its
 * FNV-1a 64 digest and printed:
 *
 *   #kat,<alg>,<impl>,<k>,<item>,<16 hex digits | ok | fail>
 *
 * items: KEM pk, sk, ct, ss, decaps (ss_dec == ss_enc), reject (an invalid
 * ciphertext does not give ss_enc); SIG pk, sk, sig, verify, reject (a
 * corrupted signature is refused). The message is bytes 0, 1, 2, ... of
 * msg_bytes length, independent of the RNG. Two conforming libraries fed
 * the same random bytes give the same digests, so orchestrator/kat_check.py
 * compares a board's lines with the host build of a reference library whose
 * official KATs pass (scripts/build_host.sh). An algorithm the adapter lacks
 * gives "#kat,<alg>,,0,setup,unsupported".
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "bench.h"
#include "bench_rng.h"
#include "bench_suite.h"
#include "crypto_iface.h"
#include "kat.h"

static uint8_t k_pk[BENCH_MAX_PK];
static uint8_t k_sk[BENCH_MAX_SK];
static uint8_t k_ct[BENCH_MAX_CT];
static uint8_t k_ss[BENCH_MAX_SS];
static uint8_t k_ss2[BENCH_MAX_SS];
static uint8_t k_sig[BENCH_MAX_SIG];
static uint8_t k_msg[BENCH_MAX_MSG];

static size_t put(char *buf, size_t i, size_t cap, const char *s)
{
    while (*s != '\0' && i + 1 < cap) {
        buf[i++] = *s++;
    }
    buf[i] = '\0';
    return i;
}

static void emit(const crypto_alg_t *alg, const char *name, uint32_t k, const char *item, const char *value)
{
    char buf[160];
    char num[11];
    size_t i = 0, n = 0;
    uint32_t x = k;
    do {
        num[n++] = (char)('0' + x % 10u);
        x /= 10u;
    } while (x != 0u);
    i = put(buf, i, sizeof buf, "#kat,");
    i = put(buf, i, sizeof buf, name);
    i = put(buf, i, sizeof buf, ",");
    i = put(buf, i, sizeof buf, alg != NULL ? alg->impl : "");
    i = put(buf, i, sizeof buf, ",");
    while (n > 0 && i + 1 < sizeof buf) {
        buf[i++] = num[--n];
    }
    buf[i] = '\0';
    i = put(buf, i, sizeof buf, ",");
    i = put(buf, i, sizeof buf, item);
    i = put(buf, i, sizeof buf, ",");
    (void)put(buf, i, sizeof buf, value);
    bench_emit_line(buf);
}

static void emit_digest(const crypto_alg_t *alg, uint32_t k, const char *item, const uint8_t *p, size_t len)
{
    static const char hex[] = "0123456789abcdef";
    char v[17];
    uint64_t h = bench_fnv1a64(p, len);
    int j;
    for (j = 15; j >= 0; j--) {
        v[j] = hex[h & 0xfu];
        h >>= 4;
    }
    v[16] = '\0';
    emit(alg, alg->name, k, item, v);
}

static unsigned kat_kem(const crypto_alg_t *a, uint32_t k)
{
    unsigned bad = 0;
    int ok;
    if (kem_keypair(a, k_pk, k_sk) != 0 || kem_encaps(a, k_ct, k_ss, k_pk) != 0) {
        emit(a, a->name, k, "keypair_encaps", "fail");
        return 1;
    }
    emit_digest(a, k, "pk", k_pk, a->pk_bytes);
    emit_digest(a, k, "sk", k_sk, a->sk_bytes);
    emit_digest(a, k, "ct", k_ct, a->ct_bytes);
    emit_digest(a, k, "ss", k_ss, a->ss_bytes);
    ok = kem_decaps(a, k_ss2, k_ct, k_sk) == 0 && memcmp(k_ss, k_ss2, a->ss_bytes) == 0;
    emit(a, a->name, k, "decaps", ok ? "ok" : "fail");
    bad += !ok;
    k_ct[a->ct_bytes - 1u] ^= 0x01u;
    ok = kem_decaps(a, k_ss2, k_ct, k_sk) == 0 && memcmp(k_ss, k_ss2, a->ss_bytes) != 0;
    k_ct[a->ct_bytes - 1u] ^= 0x01u;
    emit(a, a->name, k, "reject", ok ? "ok" : "fail");
    return bad + !ok;
}

static unsigned kat_sig(const crypto_alg_t *a, uint32_t k, size_t msg_bytes)
{
    size_t siglen = 0;
    unsigned bad = 0;
    int ok;
    if (sig_keypair(a, k_pk, k_sk) != 0 || sig_sign(a, k_sig, &siglen, k_msg, msg_bytes, k_sk) != 0) {
        emit(a, a->name, k, "keypair_sign", "fail");
        return 1;
    }
    emit_digest(a, k, "pk", k_pk, a->pk_bytes);
    emit_digest(a, k, "sk", k_sk, a->sk_bytes);
    emit_digest(a, k, "sig", k_sig, siglen);
    ok = sig_verify(a, k_sig, siglen, k_msg, msg_bytes, k_pk) == 0;
    emit(a, a->name, k, "verify", ok ? "ok" : "fail");
    bad += !ok;
    k_sig[0] ^= 0x01u;
    ok = sig_verify(a, k_sig, siglen, k_msg, msg_bytes, k_pk) != 0;
    k_sig[0] ^= 0x01u;
    emit(a, a->name, k, "reject", ok ? "ok" : "fail");
    return bad + !ok;
}

unsigned kat_run(const char *const *algs, size_t n_algs, uint32_t vectors, uint64_t seed, size_t msg_bytes)
{
    unsigned bad = 0;
    size_t i;
    uint32_t k;
    if (msg_bytes > BENCH_MAX_MSG) {
        msg_bytes = BENCH_MAX_MSG;
    }
    for (i = 0; i < msg_bytes; i++) {
        k_msg[i] = (uint8_t)i;
    }
    for (i = 0; i < n_algs; i++) {
        const crypto_alg_t *a = crypto_find(algs[i]);
        if (a == NULL) {
            emit(NULL, algs[i], 0, "setup", "unsupported");
            continue;
        }
        for (k = 0; k < vectors; k++) {
            bench_rng_seed(seed + k);
            bad += a->kind == CRYPTO_KIND_KEM ? kat_kem(a, k) : kat_sig(a, k, msg_bytes);
        }
    }
    return bad;
}
