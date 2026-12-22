/*
 * mldsa_attempts.c - ML-DSA signing attempts of a harness run, by replay.
 *
 * The harness signs inside one timed call and cannot count the rejection
 * loop's attempts without changing the measured code. The attempts are a
 * pure function of the seed (bench_rng.h), so this host program redraws
 * every byte bench_suite.c's run_sig() draws, in the same order:
 *
 *   per iteration: keypair (32 B seed), message (msg_bytes), sign (32 B rnd);
 *   verify draws nothing; sign_mu restores the stream after itself.
 *
 * It signs with mldsa-native's deterministic internal API and its FINISH hook
 * (mldsa_attempts_config.h), and prints per iteration the attempts and the
 * FNV-1a 64 of the signature. orchestrator/e1_attempts.py accepts an
 * iteration's attempts only if that digest equals the board row's out_fnv64.
 * PQClean ML-DSA draws the same bytes and signs identically (FIPS 204 hedged
 * signing), so one replay serves both libraries; the check is what proves it.
 *
 * Output: "iter,attempts,sig_fnv64" with a header line.
 *
 *
 *
 *
 *
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bench.h"
#include "bench_rng.h"
#include "mldsa_native.h"

#define STR_(x) #x
#define STR(x) STR_(x)
#define FN_(set, f) mldsa##set##_##f
#define FN2(set, f) FN_(set, f)
#define FN(f) FN2(MLD_CONFIG_PARAMETER_SET, f)

#define PK_BYTES MLDSA_PUBLICKEYBYTES(MLD_CONFIG_PARAMETER_SET)
#define SK_BYTES MLDSA_SECRETKEYBYTES(MLD_CONFIG_PARAMETER_SET)
#define SIG_BYTES MLDSA_BYTES(MLD_CONFIG_PARAMETER_SET)
#define MAX_MSG 1024u

uint16_t mldsa_attempts_last;

static uint8_t pk[PK_BYTES], sk[SK_BYTES], sig[SIG_BYTES], msg[MAX_MSG];

static uint64_t parse_u64(const char *s)
{
    char *end;
    unsigned long long v = strtoull(s, &end, 0);
    if (*s == '\0' || *end != '\0') {
        fprintf(stderr, "mldsa_attempts: not a number: %s\n", s);
        exit(2);
    }
    return (uint64_t)v;
}

int main(int argc, char **argv)
{
    uint64_t seed = 1, iterations = 1000, msg_bytes = 59, i;
    static const uint8_t pre[2] = {0x00u, 0x00u}; /* pure ML-DSA, empty context */
    int a;
    if (argc == 3 && strcmp(argv[1], "--t1-seed") == 0) {
        uint8_t rnd[MLDSA_RNDBYTES], xi[MLDSA_SEEDBYTES], m[32];
        char line[256];
        bench_rng_seed(parse_u64(argv[2]) ^ 0x54315431u);
        randombytes(rnd, sizeof rnd);
        while (fgets(line, sizeof line, stdin)) {
            unsigned v, k;
            const char *q = line;
            for (k = 0; k < 32u && sscanf(q, "%2x", &v) == 1; k++, q += 2) {
                xi[k] = (uint8_t)v;
            }
            if (k != 32u || *q != ' ') {
                fprintf(stderr, "mldsa_attempts --t1-seed: bad line: %s", line);
                return 2;
            }
            q++;
            for (k = 0; k < 32u && sscanf(q, "%2x", &v) == 1; k++, q += 2) {
                m[k] = (uint8_t)v;
            }
            if (k != 32u) {
                fprintf(stderr, "mldsa_attempts --t1-seed: bad message: %s", line);
                return 2;
            }
            if (FN(keypair_internal)(pk, sk, xi) != 0 ||
                FN(signature_internal)(sig, m, sizeof m, pre, sizeof pre, rnd, sk, 0) != 0) {
                fprintf(stderr, "mldsa_attempts --t1-seed: keypair or sign failed\n");
                return 1;
            }
            printf("%u,%016llx\n", (unsigned)mldsa_attempts_last + 1u,
                   (unsigned long long)bench_fnv1a64(sig, SIG_BYTES));
        }
        return 0;
    }
    for (a = 1; a + 1 < argc; a += 2) {
        if (strcmp(argv[a], "--seed") == 0) {
            seed = parse_u64(argv[a + 1]);
        } else if (strcmp(argv[a], "--iterations") == 0) {
            iterations = parse_u64(argv[a + 1]);
        } else if (strcmp(argv[a], "--msg-bytes") == 0) {
            msg_bytes = parse_u64(argv[a + 1]);
        } else {
            break;
        }
    }
    if (a != argc || msg_bytes > MAX_MSG) {
        fprintf(stderr, "usage: mldsa_attempts [--seed N] [--iterations N] [--msg-bytes N<=%u]  (ML-DSA-%s)\n",
                MAX_MSG, STR(MLD_CONFIG_PARAMETER_SET));
        return 2;
    }
    bench_rng_seed(seed);
    printf("iter,attempts,sig_fnv64\n");
    for (i = 0; i < iterations; i++) {
        uint8_t kseed[MLDSA_SEEDBYTES], rnd[MLDSA_RNDBYTES];
        randombytes(kseed, sizeof kseed);
        if (FN(keypair_internal)(pk, sk, kseed) != 0) {
            fprintf(stderr, "mldsa_attempts: keypair failed at iteration %llu\n", (unsigned long long)i);
            return 1;
        }
        randombytes(msg, (size_t)msg_bytes);
        randombytes(rnd, sizeof rnd);
        if (FN(signature_internal)(sig, msg, (size_t)msg_bytes, pre, sizeof pre, rnd, sk, 0) != 0) {
            fprintf(stderr, "mldsa_attempts: sign failed at iteration %llu\n", (unsigned long long)i);
            return 1;
        }
        printf("%llu,%u,%016llx\n", (unsigned long long)i, (unsigned)mldsa_attempts_last + 1u,
               (unsigned long long)bench_fnv1a64(sig, SIG_BYTES));
    }
    return 0;
}
