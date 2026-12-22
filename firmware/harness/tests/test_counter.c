/*
 * test_counter.c - 64-bit extension of a wrapping 32-bit cycle counter.
 *
 * Built with -DBENCH_COUNTER_SIM: bench.c then reads `bench_sim_cyccnt`
 * instead of DWT->CYCCNT, through the same extension, poll and
 * bench_measure code that a Cortex-M build uses. The tests drive that
 * variable by hand to make the counter wrap during an operation.
 */
#include <stdio.h>
#include <string.h>

#include "bench.h"
#include "bench_platform.h"

extern volatile uint32_t bench_sim_cyccnt;

static int failures;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                                 \
        }                                                               \
    } while (0)

#define TWO32 4294967296ULL

/* The pure update function: no wrap, one wrap, equal readings. */
static void test_cycext_update(void)
{
    bench_cycext_t s = {0xFFFFFFF0u, 0};
    CHECK(bench_cycext_update(&s, 0xFFFFFFFAu) == 0xFFFFFFFAULL);
    CHECK(bench_cycext_update(&s, 0x00000005u) == TWO32 + 5u); /* wrapped */
    CHECK(s.wraps == 1);
    CHECK(bench_cycext_update(&s, 0x00000005u) == TWO32 + 5u); /* same reading: no wrap */
    CHECK(bench_cycext_update(&s, 0xFFFFFFFFu) == TWO32 + 0xFFFFFFFFULL);
    CHECK(bench_cycext_update(&s, 0x00000000u) == 2u * TWO32);
    CHECK(s.wraps == 2);
}

/* Operation that crosses the 2^32 boundary once, with no poll inside: the
 * closing read alone detects the wrap. */
static int op_cross_once(void *ctx)
{
    (void)ctx;
    bench_sim_cyccnt += 0x180u; /* 0xFFFFFF00 -> 0x00000080 */
    return 0;
}

static void test_measure_single_wrap(void)
{
    bench_result_t r;
    memset(&r, 0, sizeof r);
    bench_sim_cyccnt = 0xFFFFFF00u;
    bench_measure(op_cross_once, NULL, &r);
    CHECK(r.elapsed == 0x180u);
    CHECK(r.counter_wraps == 1);
    CHECK(strcmp(r.status, "ok") == 0);
}

/* A long operation: three full wraps plus a remainder, with the "SysTick"
 * poll called every 2^30 cycles. The total is beyond 32 bits. */
static int op_long_polled(void *ctx)
{
    int i;
    (void)ctx;
    for (i = 0; i < 12; i++) {
        bench_sim_cyccnt += 0x40000000u;
        bench_counter_poll();
    }
    bench_sim_cyccnt += 1234u;
    return 0;
}

static void test_measure_long_polled(void)
{
    bench_result_t r;
    char line[BENCH_CSV_MAX + 1];
    memset(&r, 0, sizeof r);
    bench_sim_cyccnt = 0x7FFFFFFFu;
    bench_measure(op_long_polled, NULL, &r);
    CHECK(r.elapsed == 3u * TWO32 + 1234u);
    CHECK(r.counter_wraps == 3);

    /* elapsed and counter_wraps reach the CSV line unchanged. */
    r.lib = "pqclean";
    r.lib_commit = "0586a824fc0d";
    r.impl = "clean";
    r.alg = "SLH-DSA-SHA2-128s";
    r.security_level = 1;
    r.op = "sign";
    r.seed = 1;
    r.stack_bytes = 0;
    CHECK(bench_format_csv(line, sizeof line, &r) > 0);
    CHECK(strstr(line, ",sim_cyccnt32,12884903122,3,") != NULL);
}

/* Without a poll for 2^32 cycles or more a wrap is lost. This is the
 * documented limit, not a feature: it is why boards must poll. */
static int op_unpolled_full_wrap(void *ctx)
{
    (void)ctx;
    /* The operation really takes 2^32 + 1000 cycles; a 32-bit register
     * advanced by 2^32 reads the same, so only the 1000 is visible. */
    bench_sim_cyccnt += 1000u;
    return 0;
}

static void test_unpolled_wrap_is_lost(void)
{
    bench_result_t r;
    memset(&r, 0, sizeof r);
    bench_sim_cyccnt = 0x10u;
    bench_measure(op_unpolled_full_wrap, NULL, &r);
    CHECK(r.elapsed == 1000u);
    CHECK(r.counter_wraps == 0);
}

/* Extension state survives across measurements: a wrap between two
 * operations is counted by the next read and does not affect either. */
static int op_nop(void *ctx)
{
    (void)ctx;
    bench_sim_cyccnt += 50u;
    return 0;
}

static void test_wrap_between_operations(void)
{
    bench_result_t a, b;
    memset(&a, 0, sizeof a);
    memset(&b, 0, sizeof b);
    bench_sim_cyccnt = 0xFFFFFF00u;
    bench_measure(op_nop, NULL, &a);
    bench_sim_cyccnt += 0x200u; /* idle time crosses zero */
    bench_counter_poll();
    bench_measure(op_nop, NULL, &b);
    CHECK(a.elapsed == 50u && a.counter_wraps == 0);
    CHECK(b.elapsed == 50u && b.counter_wraps == 0);
}

int main(void)
{
    bench_platform_init();
    bench_sim_cyccnt = 0;
    bench_init();
    test_cycext_update();
    test_measure_single_wrap();
    test_measure_long_polled();
    test_unpolled_wrap_is_lost();
    test_wrap_between_operations();
    CHECK(strcmp(bench_counter_name(), "sim_cyccnt32") == 0);
    printf("test_counter: %s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures != 0;
}
