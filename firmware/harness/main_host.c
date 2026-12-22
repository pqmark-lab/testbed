/*
 * main_host.c - hosted entry point: run the suite once and print CSV.
 *
 *   harness_host [--seed N] [--iterations N] [--msg-bytes N] [--slip] [--no-header] [--kat N] [ALG...]
 *
 * Default algorithms: ML-KEM-768 ML-DSA-65. --slip writes every line as a
 * SLIP frame (exactly what a board sends over the FTDI link) instead of
 * text. --kat N runs the known-answer self-test (kat.c) for N seeds from
 * --seed instead of the suite, as a KAT=1 board image does. Exit status: 0 if every row has status "ok", 1 otherwise, 2 on a
 * usage error.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_suite.h"
#include "crypto_iface.h"
#include "kat.h"
#include "t1_suite.h"

static const char *const default_algs[] = {"ML-KEM-768", "ML-DSA-65"};

static int parse_u64(const char *s, uint64_t *out)
{
    char *end;
    unsigned long long v;
    if (s == NULL || *s == '\0' || *s == '-') {
        return -1;
    }
    v = strtoull(s, &end, 10);
    if (*end != '\0') {
        return -1;
    }
    *out = (uint64_t)v;
    return 0;
}

static int usage(void)
{
    fprintf(stderr, "usage: harness_host [--seed N] [--iterations N] [--msg-bytes N] [--slip] [--no-header] [--kat N] [ALG...]\n"
                    "       harness_host --t1 kem_ct|kem_key|kem_rej|kem_null_ff|kem_null_rr|kem_ct_f2|kem_rej_b0|kem_rej_bl|kem_rej_otherkey|kem_rej_b0_f2|dsa_msg_f2|dsa_key_f2|dsa_null_ff|dsa_null_rr|dsa_msg|dsa_key --t1-n N [--seed N] ALG\n");
    return 2;
}

int main(int argc, char **argv)
{
    bench_suite_cfg_t cfg;
    uint64_t v;
    int header = 1;
    uint64_t kat = 0;
    const char *t1 = NULL;
    uint64_t t1_n = 0;
    int i;

    cfg.algs = default_algs;
    cfg.n_algs = sizeof default_algs / sizeof default_algs[0];
    cfg.iterations = 1;
    cfg.seed = 1;
    cfg.msg_bytes = 32;

    for (i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (strcmp(a, "--seed") == 0 && i + 1 < argc && parse_u64(argv[i + 1], &v) == 0) {
            cfg.seed = v;
            i++;
        } else if (strcmp(a, "--iterations") == 0 && i + 1 < argc && parse_u64(argv[i + 1], &v) == 0 &&
                   v >= 1 && v <= 0xFFFFFFFFu) {
            cfg.iterations = (uint32_t)v;
            i++;
        } else if (strcmp(a, "--msg-bytes") == 0 && i + 1 < argc && parse_u64(argv[i + 1], &v) == 0) {
            cfg.msg_bytes = (size_t)v;
            i++;
        } else if (strcmp(a, "--slip") == 0) {
            bench_set_output(BENCH_OUT_SLIP);
        } else if (strcmp(a, "--kat") == 0 && i + 1 < argc && parse_u64(argv[i + 1], &v) == 0 && v >= 1 &&
                   v <= 0xFFFFFFFFu) {
            kat = v;
            i++;
        } else if (strcmp(a, "--t1") == 0 && i + 1 < argc) {
            t1 = argv[++i];
        } else if (strcmp(a, "--t1-n") == 0 && i + 1 < argc && parse_u64(argv[i + 1], &v) == 0 && v >= 1 &&
                   v <= 0xFFFFFFFFu) {
            t1_n = v;
            i++;
        } else if (strcmp(a, "--no-header") == 0) {
            header = 0;
        } else if (a[0] == '-') {
            return usage();
        } else {
            cfg.algs = (const char *const *)&argv[i];
            cfg.n_algs = (size_t)(argc - i);
            break;
        }
    }

    bench_platform_init();
    bench_init();
    if (t1 != NULL) {  /* T1 (t1_suite.h): one test of one parameter set, host timing (not a measurement) */
        t1_cfg_t tc;
        if (t1_test_from_name(t1, &tc.test) != 0 || t1_n == 0 || cfg.n_algs != 1) {
            return usage();
        }
        tc.alg = cfg.algs[0];
        tc.n = (uint32_t)t1_n;
        tc.seed = cfg.seed;
        bench_emit_line("#start,host");
        {
            unsigned failed = t1_suite_run(&tc);
            char end[32];
            snprintf(end, sizeof end, "#end,%u", failed);
            bench_emit_line(end);
            crypto_adapter_trailer();
            return failed == 0 ? 0 : 1;
        }
    }
    if (kat != 0) {
        bench_emit_line("#kat_header,alg,impl,vector,item,value");
        unsigned failed = kat_run(cfg.algs, cfg.n_algs, (uint32_t)kat, cfg.seed, cfg.msg_bytes);
        crypto_adapter_trailer();
        return failed == 0 ? 0 : 1;
    }
    if (header) {
        bench_emit_line(bench_csv_header());
    }
    {
        unsigned not_ok = bench_suite_run(&cfg);
        crypto_adapter_trailer();
        return not_ok == 0 ? 0 : 1;
    }
}
