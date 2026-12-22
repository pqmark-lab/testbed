/*
 * platform_host.c - bench_platform.h for a hosted build (Linux, WSL2, Pi 5).
 *
 * The trigger pin has no hardware here: edges are only counted, so tests can
 * check that every measured operation raised and lowered it. Data goes to
 * stdout.
 */
#include "bench_platform.h"

#include <stdio.h>

/* Number of trigger edges seen; read by tests. */
unsigned long bench_host_trigger_rises;
unsigned long bench_host_trigger_falls;
static int trigger_level;

void bench_platform_init(void)
{
    trigger_level = 0;
}

void bench_platform_trigger(int high)
{
    high = high != 0;
    if (high && !trigger_level) {
        bench_host_trigger_rises++;
    } else if (!high && trigger_level) {
        bench_host_trigger_falls++;
    }
    trigger_level = high;
}

/* Tests may replace the data link: what the suite writes goes to the write hook, what it reads comes from the read
 * hook (the acknowledged transport's fake link, tests/test_trng_ack.c). Without hooks: stdout, and nothing to read. */
void (*bench_host_write_hook)(const uint8_t *data, size_t len);
size_t (*bench_host_read_hook)(uint8_t *buf, size_t cap);

void bench_platform_write(const uint8_t *data, size_t len)
{
    if (bench_host_write_hook != 0) {
        bench_host_write_hook(data, len);
        return;
    }
    fwrite(data, 1, len, stdout);
    fflush(stdout);
}

size_t bench_platform_read(uint8_t *buf, size_t cap)
{
    return bench_host_read_hook != 0 ? bench_host_read_hook(buf, cap) : 0u;
}

int32_t bench_platform_temp_c10(void)
{
    return BENCH_TEMP_NONE;
}

uint32_t bench_platform_vdd_mv(uint32_t *sum, uint32_t *n, uint32_t *cal)
{
    if (sum != NULL) {
        *sum = 0;
    }
    if (n != NULL) {
        *n = 0;
    }
    if (cal != NULL) {
        *cal = 0;
    }
    return 0; /* no supply to measure on the host */
}

const char *bench_platform_board(void)
{
    return "host";
}
