/*
 * test_bench.c - stack meter calibration, trigger edges, CSV formatting.
 */
#include <stdio.h>
#include <string.h>

#include "bench.h"
#include "slip.h"
#include <stdlib.h>
#include "bench_platform.h"

extern unsigned long bench_host_trigger_rises;
extern unsigned long bench_host_trigger_falls;

static int failures;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                                 \
        }                                                               \
    } while (0)

/* Uses at least `*(size_t *)ctx` bytes of stack. */
static int use_stack(void *ctx)
{
    size_t n = *(size_t *)ctx;
    volatile uint8_t buf[40000];
    size_t i;
    if (n > sizeof buf) {
        n = sizeof buf;
    }
    for (i = 0; i < n; i++) {
        buf[sizeof buf - 1 - i] = (uint8_t)i; /* touch from the top down, n bytes deep */
    }
    return (int)buf[sizeof buf - 1];
}

static int too_deep(void *ctx)
{
    volatile uint8_t buf[70000]; /* deeper than the 64 KiB painted in this test build */
    size_t i;
    (void)ctx;
    for (i = 0; i < sizeof buf; i++) {
        buf[i] = 1;
    }
    return 0;
}

static void test_stack_meter_calibration(void)
{
    const size_t depths[] = {1000, 10000, 30000};
    size_t k;
    for (k = 0; k < sizeof depths / sizeof depths[0]; k++) {
        bench_result_t r;
        size_t n = depths[k];
        memset(&r, 0, sizeof r);
        bench_measure(use_stack, &n, &r);
        /* At least the touched depth; at most the whole local buffer plus frame overhead. */
        if (!(r.stack_bytes >= n && r.stack_bytes <= 40000 + 256)) {
            fprintf(stderr, "depth %zu: measured %u\n", n, (unsigned)r.stack_bytes);
        }
        CHECK(r.stack_bytes >= n);
        CHECK(r.stack_bytes <= 40000 + 256);
        CHECK(!r.stack_saturated);
        CHECK(strcmp(r.status, "ok") == 0);
    }
}

static void test_stack_saturation_flagged(void)
{
    bench_result_t r;
    memset(&r, 0, sizeof r);
    bench_measure(too_deep, NULL, &r);
    CHECK(r.stack_saturated);
    CHECK(strcmp(r.status, "stack_saturated") == 0);
}

static int ret_minus_one(void *ctx)
{
    (void)ctx;
    return -1;
}

static void test_rc_and_trigger_edges(void)
{
    bench_result_t r;
    unsigned long rises = bench_host_trigger_rises, falls = bench_host_trigger_falls;
    memset(&r, 0, sizeof r);
    bench_measure(ret_minus_one, NULL, &r);
    CHECK(r.rc == -1);
    CHECK(strcmp(r.status, "fail") == 0);
    CHECK(bench_host_trigger_rises == rises + 1);
    CHECK(bench_host_trigger_falls == falls + 1);
}

/* #bench_overhead (2026-12-02): the window around an empty operation; ordered statistics, no trigger edge, and the
 * trigger state as it was (an energy image must see no extra pulse). */
static void test_bench_overhead(void)
{
    unsigned long rises = bench_host_trigger_rises, falls = bench_host_trigger_falls;
    uint64_t mn = 0, md = 0, mx = 0;
    bench_overhead(31u, &mn, &md, &mx);
    CHECK(mn <= md && md <= mx);
    CHECK(bench_host_trigger_rises == rises && bench_host_trigger_falls == falls);
    bench_overhead(0u, &mn, &md, &mx);  /* out of range: BENCH_OVERHEAD_MAX */
    CHECK(mn <= md && md <= mx);
    {
        bench_result_t r;
        bench_measure(ret_minus_one, NULL, &r);  /* the trigger is still on afterwards */
        CHECK(bench_host_trigger_rises == rises + 1);
    }
}

static void test_csv_line(void)
{
    bench_result_t r;
    char line[BENCH_CSV_MAX + 1];
    const char *want =
        "5,host," BENCH_FW_COMMIT ",pqclean,0586a824fc0d,clean,ML-KEM-768,3,encaps,7,18446744073709551615,"
        "clock_monotonic_ns,123456789,2,4242,1184,2400,1088,0,0,-1001,fail,,,";
    memset(&r, 0, sizeof r);
    r.lib = "pqclean";
    r.lib_commit = "0586a824fc0d";
    r.impl = "clean";
    r.alg = "ML-KEM-768";
    r.security_level = 3;
    r.op = "encaps";
    r.iter = 7;
    r.seed = 18446744073709551615ULL;
    r.elapsed = 123456789;
    r.counter_wraps = 2;
    r.stack_bytes = 4242;
    r.pk_bytes = 1184;
    r.sk_bytes = 2400;
    r.ct_bytes = 1088;
    r.rc = -1001;
    r.status = "fail";
    /* schema 5: the body as before, then ",0x<crc16 of the body>" (7 characters) */
    CHECK(bench_format_csv(line, sizeof line, &r) == (int)strlen(want) + 7);
    CHECK(strncmp(line, want, strlen(want)) == 0);
    CHECK(strncmp(line + strlen(want), ",0x", 3) == 0);
    CHECK(strtoul(line + strlen(want) + 3, NULL, 16) == slip_crc16((const uint8_t *)want, strlen(want)));
    CHECK(bench_format_csv(line, 10, &r) == -1);          /* too small */
    r.out_fnv64 = 0x00ab00000000cd01ULL;                  /* a signature digest: 16 hex digits, leading zeros kept */
    CHECK(bench_format_csv(line, sizeof line, &r) == (int)strlen(want) + 16 + 7);
    CHECK(strncmp(line + strlen(want), "00ab00000000cd01,0x", 19) == 0);
    {
        char body[512];
        memcpy(body, line, strlen(want) + 16);
        CHECK(strtoul(line + strlen(want) + 19, NULL, 16) == slip_crc16((const uint8_t *)body, strlen(want) + 16));
    }
    {
        static const uint8_t abc[3] = {'a', 'b', 'c'}; /* FNV-1a 64 test vector */
        CHECK(bench_fnv1a64(abc, 3) == 0xe71fa2190541574bULL);
        CHECK(bench_fnv1a64(abc, 0) == 0xcbf29ce484222325ULL);
    }
    r.out_fnv64 = 0;
    r.alg = "bad,name";
    CHECK(bench_format_csv(line, sizeof line, &r) == -1); /* would need quoting */
}

static void test_header_column_count(void)
{
    const char *h = bench_csv_header();
    int commas = 0;
    for (; *h; h++) {
        commas += (*h == ',');
    }
    CHECK(commas + 1 == 26);  /* schema 5: crc, the last column (2026-11-20) */
}

int main(void)
{
    bench_platform_init();
    bench_init();
    test_stack_meter_calibration();
    test_stack_saturation_flagged();
    test_rc_and_trigger_edges();
    test_bench_overhead();
    test_csv_line();
    test_header_column_count();
    printf("test_bench: %s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures != 0;
}
