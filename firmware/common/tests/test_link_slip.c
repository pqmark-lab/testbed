/*
 * test_link_slip.c - link_slip_uart.c over a fake byte port: one datagram
 * per frame, frame boundaries kept, timeouts, oversize and corrupt frames
 * dropped and counted, bytes arriving during a wait.
 */
#include <stdio.h>
#include <string.h>

#include "link_iface.h"
#include "link_port.h"
#include "slip.h"

static int failures;

#define CHECK(cond)                                                     \
    do {                                                                \
        if (!(cond)) {                                                  \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond); \
            failures++;                                                 \
        }                                                               \
    } while (0)

/* ---- fake port ---------------------------------------------------------- */

static uint8_t wire_out[8192]; /* what the link wrote */
static size_t wire_out_len;
static uint8_t wire_in[8192];  /* what the link will read */
static size_t wire_in_len, wire_in_pos;
static uint32_t fake_ms;
static size_t release_after; /* bytes of wire_in readable before the clock moves */
static uint32_t fake_overruns;

int link_port_init(void)
{
    return 0;
}

void link_port_write(const uint8_t *data, size_t len)
{
    memcpy(wire_out + wire_out_len, data, len);
    wire_out_len += len;
}

int link_port_getc(void)
{
    if (wire_in_pos >= wire_in_len || wire_in_pos >= release_after) {
        return -1;
    }
    return wire_in[wire_in_pos++];
}

/* Each clock read advances 1 ms; after 5 ms, the rest of wire_in arrives. */
uint32_t link_port_ms(void)
{
    fake_ms++;
    if (fake_ms % 5u == 0u) {
        release_after = sizeof wire_in;
    }
    return fake_ms;
}

uint32_t link_port_overruns(void)
{
    return fake_overruns;
}

void link_port_idle(void)
{
}

static void reset(void)
{
    wire_out_len = wire_in_len = wire_in_pos = 0;
    release_after = sizeof wire_in;
    fake_ms = 0;
    fake_overruns = 0;
    CHECK(link_init() == 0);
}

static void push_frame(const uint8_t *p, size_t n)
{
    wire_in_len += slip_encode(wire_in + wire_in_len, sizeof wire_in - wire_in_len, p, n);
}

/* ---- tests -------------------------------------------------------------- */

static void test_send_is_one_slip_frame(void)
{
    const uint8_t d[] = {0x16, 0xFE, 0xFD, SLIP_END, SLIP_ESC, 0x00};
    uint8_t want[32];
    size_t n;
    link_stats_t s;
    reset();
    CHECK(link_send(d, sizeof d) == 0);
    n = slip_encode(want, sizeof want, d, sizeof d);
    CHECK(wire_out_len == n && memcmp(wire_out, want, n) == 0);
    link_get_stats(&s);
    CHECK(s.datagrams_tx == 1 && s.bytes_tx == sizeof d);
    CHECK(link_send(d, 0) == LINK_ERR_TOO_BIG);
    {
        static uint8_t big[LINK_MTU_MAX + 1];
        CHECK(link_send(big, sizeof big) == LINK_ERR_TOO_BIG);
        CHECK(link_send(big, LINK_MTU_MAX) == 0);
    }
}

static void test_recv_keeps_datagram_boundaries(void)
{
    uint8_t a[300], b[7], out[LINK_MTU_MAX];
    size_t i;
    link_stats_t s;
    reset();
    for (i = 0; i < sizeof a; i++) {
        a[i] = (uint8_t)i; /* includes 0xC0 and 0xDB: escaped on the wire */
    }
    memset(b, 0x42, sizeof b);
    push_frame(a, sizeof a);
    push_frame(b, sizeof b);
    CHECK(link_poll());
    CHECK(link_recv(out, sizeof out, 10) == (int)sizeof a && memcmp(out, a, sizeof a) == 0);
    CHECK(link_recv(out, sizeof out, 10) == (int)sizeof b && memcmp(out, b, sizeof b) == 0);
    CHECK(!link_poll());
    link_get_stats(&s);
    CHECK(s.datagrams_rx == 2 && s.bytes_rx == sizeof a + sizeof b && s.rx_dropped == 0);
}

static void test_timeout_returns_zero(void)
{
    uint8_t out[16];
    reset();
    CHECK(link_recv(out, sizeof out, 20) == 0);
    CHECK(fake_ms >= 20);
    CHECK(link_recv(out, sizeof out, 0) == 0);
}

static void test_bytes_arriving_during_the_wait(void)
{
    const uint8_t d[] = {1, 2, 3};
    uint8_t out[16];
    reset();
    push_frame(d, sizeof d);
    release_after = 2; /* END and one byte now, the rest after 5 ms */
    CHECK(!link_poll());
    CHECK(link_recv(out, sizeof out, 100) == 3 && out[2] == 3);
    CHECK(fake_ms < 10);
}

static void test_too_big_for_caller_is_dropped_whole(void)
{
    uint8_t a[64], b[] = {9}, out[32];
    link_stats_t s;
    reset();
    memset(a, 0x11, sizeof a);
    push_frame(a, sizeof a);
    push_frame(b, sizeof b);
    CHECK(link_recv(out, sizeof out, 10) == LINK_ERR_TOO_BIG);
    CHECK(link_recv(out, sizeof out, 10) == 1 && out[0] == 9);
    link_get_stats(&s);
    CHECK(s.rx_dropped == 1 && s.datagrams_rx == 1);
}

static void test_corrupt_and_oversize_frames_are_counted(void)
{
    const uint8_t bad[] = {SLIP_END, 0x01, SLIP_ESC, 0x55, 0x02, SLIP_END};
    const uint8_t ok[] = {7, 8};
    uint8_t out[LINK_MTU_MAX];
    link_stats_t s;
    size_t i;
    reset();
    memcpy(wire_in, bad, sizeof bad);
    wire_in_len = sizeof bad;
    wire_in[wire_in_len++] = SLIP_END; /* oversize frame: more than LINK_MTU_MAX + CRC bytes */
    for (i = 0; i < SLIP_DECODE_BUF(LINK_MTU_MAX) + 1u; i++) {
        wire_in[wire_in_len++] = 0x33;
    }
    wire_in[wire_in_len++] = SLIP_END;
    push_frame(ok, sizeof ok);
    fake_overruns = 3;
    CHECK(link_recv(out, sizeof out, 10) == 2 && out[0] == 7);
    link_get_stats(&s);
    CHECK(s.rx_dropped == 2 && s.datagrams_rx == 1 && s.rx_overruns == 3 && s.rx_crc_dropped == 0);
}

static void test_crc_mismatch_is_dropped_and_counted_apart(void)
{
    const uint8_t a[] = {1, 2, 3}, b[] = {4, 5};
    uint8_t out[LINK_MTU_MAX];
    link_stats_t s;
    reset();
    push_frame(a, sizeof a);
    wire_in[2] ^= 0x01u; /* a payload byte after the leading END: the CRC no longer matches */
    push_frame(b, sizeof b);
    CHECK(link_recv(out, sizeof out, 10) == 2 && out[0] == 4);
    link_get_stats(&s);
    CHECK(s.rx_crc_dropped == 1 && s.rx_dropped == 0 && s.datagrams_rx == 1);
}

static void test_mark_is_one_control_frame_not_a_datagram(void)
{
    const uint8_t want[14] = {0x00, 'E', '2', 'M', 1, 'T', 0, 0, 1, 2, 0, 0, 0, 1};
    const uint8_t bad[] = {1, 2, 3};
    uint8_t buf[32], out[LINK_MTU_MAX];
    link_stats_t s;
    slip_decoder_t d;
    size_t i, len = 0;
    reset();
    push_frame(bad, sizeof bad);
    wire_in[2] ^= 0x01u;
    push_frame(want, 1); /* any good frame after it */
    (void)link_recv(out, sizeof out, 10); /* counts the CRC failure */
    CHECK(link_mark('T', 258) == 0);
    slip_decoder_init(&d, buf, sizeof buf);
    for (i = 0; i < wire_out_len; i++) {
        size_t n = slip_decode_byte(&d, wire_out[i]);
        if (n > 0) {
            len = n;
        }
    }
    CHECK(len == sizeof want && memcmp(buf, want, sizeof want) == 0);
    link_get_stats(&s);
    CHECK(s.datagrams_tx == 0 && s.bytes_tx == 0);
}

int main(void)
{
    test_send_is_one_slip_frame();
    test_recv_keeps_datagram_boundaries();
    test_timeout_returns_zero();
    test_bytes_arriving_during_the_wait();
    test_too_big_for_caller_is_dropped_whole();
    test_corrupt_and_oversize_frames_are_counted();
    test_crc_mismatch_is_dropped_and_counted_apart();
    test_mark_is_one_control_frame_not_a_datagram();
    if (failures) {
        fprintf(stderr, "test_link_slip: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_link_slip: ok\n");
    return 0;
}
