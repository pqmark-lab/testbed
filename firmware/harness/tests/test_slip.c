/*
 * test_slip.c - SLIP encoder/decoder with CRC-16: the CRC check value,
 * round trips, escapes, the emulator-compatible error policy (bad escape,
 * CRC mismatch, short and merged frames), and buffer limits.
 */
#include <stdio.h>
#include <string.h>

#include "slip.h"

static int failures;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                                 \
        }                                                               \
    } while (0)

/* Feed `n` bytes; return the number of frames completed, last one copied out. */
static int feed(slip_decoder_t *d, const uint8_t *in, size_t n, uint8_t *last, size_t *last_len)
{
    int frames = 0;
    size_t i;
    for (i = 0; i < n; i++) {
        size_t len = slip_decode_byte(d, in[i]);
        if (len > 0) {
            frames++;
            memcpy(last, d->buf, len);
            *last_len = len;
        }
    }
    return frames;
}

/* One encoded frame of `s` (a string) appended at out + *n. */
static void frame(uint8_t *out, size_t cap, size_t *n, const char *s)
{
    size_t k = slip_encode(out + *n, cap - *n, (const uint8_t *)s, strlen(s));
    CHECK(k > 0);
    *n += k;
}

static void test_crc_check_value(void)
{
    CHECK(slip_crc16((const uint8_t *)"123456789", 9) == 0x29B1u);
    CHECK(slip_crc16(NULL, 0) == 0xFFFFu);
}

static void test_encode_escapes_payload_then_crc(void)
{
    const uint8_t in[] = {0x01, SLIP_END, 0x02, SLIP_ESC, 0x03};
    const uint8_t want[] = {SLIP_END, 0x01, SLIP_ESC, SLIP_ESC_END, 0x02, SLIP_ESC, SLIP_ESC_ESC, 0x03};
    uint8_t out[32], buf[16], got[16];
    size_t n = slip_encode(out, sizeof out, in, sizeof in), got_len = 0;
    uint16_t crc = slip_crc16(in, sizeof in);
    slip_decoder_t d;
    CHECK(n >= sizeof want + 2 + 1);
    CHECK(memcmp(out, want, sizeof want) == 0);
    CHECK(out[n - 1] == SLIP_END);
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, out, n, got, &got_len) == 1);
    CHECK(got_len == sizeof in && memcmp(got, in, sizeof in) == 0);
    CHECK(d.buf[sizeof in] == (uint8_t)(crc >> 8) && d.buf[sizeof in + 1] == (uint8_t)crc);
}

static void test_round_trip_all_byte_values(void)
{
    uint8_t in[256], enc[SLIP_ENCODED_MAX(256)], buf[SLIP_DECODE_BUF(256)], got[256];
    size_t i, n, got_len = 0;
    slip_decoder_t d;
    for (i = 0; i < 256; i++) {
        in[i] = (uint8_t)i;
    }
    n = slip_encode(enc, sizeof enc, in, sizeof in);
    CHECK(n >= 256 + 2 + 2 + 2); /* two escaped bytes, the CRC, two END */
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, enc, n, got, &got_len) == 1);
    CHECK(got_len == 256 && memcmp(got, in, 256) == 0);
    CHECK(d.errors == 0 && d.crc_errors == 0);
}

static void test_encode_capacity(void)
{
    const uint8_t in[] = {SLIP_END, SLIP_END};
    uint8_t out[SLIP_ENCODED_MAX(2)];
    size_t n = slip_encode(out, sizeof out, in, 2);
    CHECK(n >= 2 * 2 + 2 + 2 && n <= SLIP_ENCODED_MAX(2));
    CHECK(slip_encode(out, n - 1, in, 2) == 0);
    CHECK(slip_encode(out, 4, in, 0) == 4); /* empty payload: END crc crc END (0xFFFF needs no escape) */
    CHECK(slip_encode(out, 1, in, 0) == 0);
}

static void test_crc_mismatch_discards_frame(void)
{
    uint8_t stream[64], buf[16], got[16];
    size_t n = 0, got_len = 0;
    slip_decoder_t d;
    frame(stream, sizeof stream, &n, "xy");
    stream[1] ^= 0x01u; /* 'x' -> 'y': still a legal byte, wrong CRC */
    frame(stream, sizeof stream, &n, "ok");
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, stream, n, got, &got_len) == 1);
    CHECK(got_len == 2 && memcmp(got, "ok", 2) == 0);
    CHECK(d.crc_errors == 1 && d.errors == 0 && d.last_bad_len == 4);
}

static void test_merged_frames_fail_the_crc(void)
{
    /* Two frames whose separating END bytes were lost on the UART (E2
     * spike 3: 257 B and 483 B frames at MTU 256): one CRC error, no frame. */
    uint8_t stream[64], merged[64], buf[32], got[32];
    size_t n = 0, m = 0, i, got_len = 0;
    slip_decoder_t d;
    frame(stream, sizeof stream, &n, "first");
    frame(stream, sizeof stream, &n, "second");
    for (i = 0; i < n; i++) {
        if (stream[i] == SLIP_END && i != 0 && i != n - 1) {
            continue;
        }
        merged[m++] = stream[i];
    }
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, merged, m, got, &got_len) == 0);
    CHECK(d.crc_errors == 1);
}

static void test_frame_shorter_than_the_crc(void)
{
    const uint8_t stream[] = {SLIP_END, 'a', SLIP_END, 'a', 'b', SLIP_END};
    uint8_t buf[16], got[16];
    size_t got_len = 0;
    slip_decoder_t d;
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, stream, sizeof stream, got, &got_len) == 0);
    CHECK(d.crc_errors == 2);
}

static void test_bad_escape_discards_frame(void)
{
    uint8_t stream[32] = {SLIP_END, 'a', SLIP_ESC, 'x', 'b', SLIP_END};
    uint8_t buf[16], got[16];
    size_t n = 6, got_len = 0;
    slip_decoder_t d;
    frame(stream, sizeof stream, &n, "ok");
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, stream, n, got, &got_len) == 1);
    CHECK(got_len == 2 && memcmp(got, "ok", 2) == 0);
    CHECK(d.errors == 1 && d.crc_errors == 0);
}

static void test_too_long_frame_discarded(void)
{
    uint8_t stream[32] = {'1', '2', '3', '4', '5', SLIP_END};
    uint8_t buf[SLIP_DECODE_BUF(2)], got[4];
    size_t n = 6, got_len = 0;
    slip_decoder_t d;
    frame(stream, sizeof stream, &n, "ab");
    slip_decoder_init(&d, buf, sizeof buf);
    CHECK(feed(&d, stream, n, got, &got_len) == 1);
    CHECK(got_len == 2 && memcmp(got, "ab", 2) == 0);
    CHECK(d.errors == 1);
}

static void test_empty_frames_ignored_and_split_feeds(void)
{
    uint8_t stream[32] = {SLIP_END, SLIP_END};
    uint8_t buf[8], got[8];
    size_t n = 2, got_len = 0, i;
    int frames = 0;
    slip_decoder_t d;
    frame(stream, sizeof stream, &n, "hi");
    slip_decoder_init(&d, buf, sizeof buf);
    for (i = 0; i < n; i++) { /* one byte at a time */
        frames += feed(&d, &stream[i], 1, got, &got_len);
    }
    CHECK(frames == 1 && got_len == 2 && memcmp(got, "hi", 2) == 0);
    CHECK(d.errors == 0 && d.crc_errors == 0);
}

int main(void)
{
    test_crc_check_value();
    test_encode_escapes_payload_then_crc();
    test_round_trip_all_byte_values();
    test_encode_capacity();
    test_crc_mismatch_discards_frame();
    test_merged_frames_fail_the_crc();
    test_frame_shorter_than_the_crc();
    test_bad_escape_discards_frame();
    test_too_long_frame_discarded();
    test_empty_frames_ignored_and_split_feeds();
    printf("test_slip: %s (%d failures)\n", failures ? "FAIL" : "PASS", failures);
    return failures != 0;
}
