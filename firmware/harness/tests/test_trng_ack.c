/*
 * test_trng_ack.c - trng_stream_run's acknowledged block transport (make RNG_ACK=1; orchestrator/rng_ack.py) over a
 * fake link that drops chosen frames and chosen acknowledgements (the design of 2026-11-19: "the C unit
 * test uses a fake link that drops, corrupts and duplicates frames"; corruption and duplication are the host test's,
 * tests/orchestrator/test_rng_ack.py, since the host decides on them). Checked: the host receives exactly the
 * generator's bytes in order, each block read from the generator once whatever its resends, the #trng_ack summary
 * counts the resends, and a block that is never acknowledged aborts the stream after TRNG_ACK_MAX_SENDS sends.
 * Built with RNG_ROW_GAP_MS=2 too (the decision of 2026-11-28): the gap follows each start-up row and is
 * not inside any measured window.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_trng.h"
#include "slip.h"
#include "trng_suite.h"

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

/* ---- a generator that counts: byte i of the stream is (uint8_t)(i * 7 + 3); reads are counted ---- */
static uint32_t gen_pos, gen_reads;
static const bench_trng_info_t INFO = {
    "test_counting", "tests/test_trng_ack.c", BENCH_TRNG_OUT_UNKNOWN, "", 4u, "none (test)", "host counter",
    "test", 0u, "none"};
const bench_trng_info_t *bench_trng_info(void) { return &INFO; }
static void clr(bench_trng_status_t *st) { st->flags = 0u; st->vendor_code = 0; st->wait_polls = 0u; }
int bench_trng_enable(bench_trng_status_t *st) { clr(st); return BENCH_TRNG_OK; }
int bench_trng_poll(uint8_t *word, bench_trng_status_t *st) { clr(st); memset(word, 0, 4); return BENCH_TRNG_OK; }
int bench_trng_read(uint8_t *out, size_t len, bench_trng_status_t *st)
{
    clr(st);
    gen_reads++;
    for (size_t k = 0; k < len; k++, gen_pos++) {
        out[k] = (uint8_t)(gen_pos * 7u + 3u);
    }
    return BENCH_TRNG_OK;
}
int bench_trng_recover(bench_trng_status_t *st) { clr(st); return BENCH_TRNG_OK; }
void bench_trng_disable(void) {}
int bench_trng_idle(bench_trng_idle_t state, uint32_t ticks) { (void)state; (void)ticks; return BENCH_TRNG_OK; }
uint32_t bench_platform_idle_hsi48_cycles(void) { return 0u; }  /* as tests/test_trng_suite.c: no idle clock here */
/* a driver that reads its configuration back (bench_trng.h bench_trng_readback) */
const char *bench_trng_readback(void) { return "TEST_REG=0x0000002a;OTHER=0x00000001"; }

/* ---- the fake link and a minimal host ---- */
extern void (*bench_host_write_hook)(const uint8_t *data, size_t len);
extern size_t (*bench_host_read_hook)(uint8_t *buf, size_t cap);

static char line[2048];
static size_t line_n;
static char acks[256];
static size_t acks_n, acks_r;
static uint8_t got[8192];
static size_t got_n;
static unsigned expected, sends_of[64], drop_frame_sends[64], drop_ack_sends[64], drop_all_of, summary_ok;
static unsigned long summary[8];
static unsigned startup_rows, readback_lines, readback_bad;
static unsigned long startup_max_ns;

static void queue_ack(unsigned seq) { acks_n += (size_t)snprintf(acks + acks_n, sizeof acks - acks_n, "A%u\n", seq); }

static int crc_ok(const char *l)
{
    const char *c = strrchr(l, ',');
    return c != NULL && strtoul(c + 1, NULL, 16) == slip_crc16((const uint8_t *)l, (size_t)(c - l));
}

static void host_line(const char *l)
{
    if (strncmp(l, "#trng_readback,", 15) == 0) {  /* once per run, with its CRC, the driver's text as given */
        readback_lines++;
        readback_bad += !crc_ok(l) || strstr(l, "#trng_readback,TEST_REG=0x0000002a;OTHER=0x00000001,0x") != l;
        return;
    }
    if (strstr(l, ",rng_startup,") != NULL && l[0] >= '0' && l[0] <= '9') {  /* a start-up row: field 12 is the time */
        const char *f = l;
        for (int k = 0; k < 12 && f != NULL; k++) {
            f = strchr(f, ',');
            f = f != NULL ? f + 1 : NULL;
        }
        if (f != NULL) {
            unsigned long v = strtoul(f, NULL, 10);
            startup_rows++;
            startup_max_ns = v > startup_max_ns ? v : startup_max_ns;
        }
        return;
    }
    if (strncmp(l, "#trng_b,", 8) == 0) {
        unsigned seq = (unsigned)strtoul(l + 8, NULL, 10);
        unsigned s = ++sends_of[seq];
        if (seq == drop_all_of || s <= drop_frame_sends[seq]) {
            return;  /* the frame is lost on the way */
        }
        CHECK(crc_ok(l));
        if (seq == expected) {
            const char *h = strchr(l + 8, ',') + 1, *end = strrchr(l, ',');
            for (; h + 1 < end; h += 2) {
                char b[3] = {h[0], h[1], 0};
                got[got_n++] = (uint8_t)strtoul(b, NULL, 16);
            }
            expected++;
        }
        if (s > drop_frame_sends[seq] + drop_ack_sends[seq]) {
            queue_ack(seq);  /* earlier acknowledgements of this block were lost */
        }
    } else if (strncmp(l, "#trng_ack,", 10) == 0) {
        CHECK(crc_ok(l));
        summary_ok = (unsigned)(sscanf(l, "#trng_ack,%lu,%lu,%lu,%lu,%lu,%lu,%lu", &summary[0], &summary[1], &summary[2],
                                       &summary[3], &summary[4], &summary[5], &summary[6]) == 7);
        queue_ack((unsigned)summary[0]);
    }
}

static void fake_write(const uint8_t *data, size_t len)
{
    for (size_t k = 0; k < len; k++) {
        if (data[k] == '\n') {
            line[line_n] = '\0';
            host_line(line);
            line_n = 0;
        } else if (line_n + 1u < sizeof line) {
            line[line_n++] = (char)data[k];
        }
    }
}

static size_t fake_read(uint8_t *buf, size_t cap)
{
    size_t n = 0;
    while (n < cap && acks_r < acks_n) {
        buf[n++] = (uint8_t)acks[acks_r++];
    }
    return n;
}

static void reset_link(void)
{
    line_n = acks_n = acks_r = got_n = 0;
    expected = summary_ok = 0;
    gen_pos = gen_reads = 0;
    memset(sends_of, 0, sizeof sends_of);
    memset(drop_frame_sends, 0, sizeof drop_frame_sends);
    memset(drop_ack_sends, 0, sizeof drop_ack_sends);
    drop_all_of = 999u;
}

int main(void)
{
    bench_init();
    bench_host_write_hook = fake_write;
    bench_host_read_hook = fake_read;

    /* 10 blocks of 192 bytes and one of 64: frame 3 lost once, frame 7 lost twice, block 5's first acknowledgement
     * lost: 4 resends, every byte delivered once and in order, each block read from the generator once */
    reset_link();
    readback_lines = readback_bad = 0;
    drop_frame_sends[3] = 1u;
    drop_frame_sends[7] = 2u;
    drop_ack_sends[5] = 1u;
    unsigned bad = trng_stream_run(10u * 192u + 64u);
    CHECK(bad == 0u);
    CHECK(got_n == 10u * 192u + 64u && gen_reads == 11u);
    for (size_t k = 0; k < got_n; k++) {
        CHECK(got[k] == (uint8_t)(k * 7u + 3u));
    }
    CHECK(summary_ok && summary[0] == 11u && summary[1] == 4u && summary[2] == 3u && summary[3] == 0u);
    CHECK(sends_of[3] == 2u && sends_of[7] == 3u && sends_of[5] == 2u && sends_of[0] == 1u);
    CHECK(readback_lines == 1u && readback_bad == 0u);  /* the stream: one read-back line, after its enable */

    /* block 2 never arrives: the stream aborts after TRNG_ACK_MAX_SENDS sends of it, and says so */
    reset_link();
    drop_all_of = 2u;
    bad = trng_stream_run(5u * 192u);
    CHECK(bad != 0u && got_n == 2u * 192u && sends_of[2] == 16u && gen_reads == 3u);
    CHECK(summary_ok && summary[0] == 2u && summary[3] == 1u);

    /* the row gap: 5 start-up samples take at least 5 x 2 ms, and no start-up row's measured time contains it */
    reset_link();
    startup_rows = 0;
    startup_max_ns = 0;
    readback_lines = readback_bad = 0;
    {
        trng_suite_cfg_t cfg = {1u, 5u, 0, 0u};
        uint64_t t0 = bench_counter_now();
        (void)trng_suite_run(&cfg);
        uint64_t el = bench_counter_now() - t0;
        CHECK(startup_rows == 5u && el >= 10000000u && startup_max_ns < 2000000u);
        CHECK(readback_lines == 1u && readback_bad == 0u);  /* 5 start-up enables and the reads' enable: one line */
    }

    bench_host_write_hook = 0;
    bench_host_read_hook = 0;
    if (failures) {
        fprintf(stderr, "test_trng_ack: %d failure(s)\n", failures);
        return 1;
    }
    fprintf(stderr, "test_trng_ack: ok\n");
    return 0;
}
