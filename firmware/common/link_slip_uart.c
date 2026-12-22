/*
 * link_slip_uart.c - link_iface.h over SLIP frames on a byte port.
 *
 * One datagram is one SLIP frame with a CRC-16 (firmware/harness/slip.c, the
 * same wire format and error policy as the link emulator's emulator/slip.py);
 * a frame failing its CRC is dropped and counted in rx_crc_dropped. The
 * byte port (link_port.h) is the data UART on a board, a fake in the unit
 * tests.
 *
 * Receive: link_poll() drains the port into the SLIP decoder until a frame
 * completes, then stops feeding until link_recv() takes the frame, so a
 * completed frame is never overwritten by the next one. Bytes keep arriving
 * in the port's own ring meanwhile.
 */
#include "link_iface.h"

#include <string.h>

#include "link_port.h"
#include "slip.h"

static uint8_t rx_frame[SLIP_DECODE_BUF(LINK_MTU_MAX)];
static uint8_t tx_frame[SLIP_ENCODED_MAX(LINK_MTU_MAX)];
static slip_decoder_t dec;
static size_t pending; /* length of a completed frame in rx_frame, or 0 */
static link_stats_t stats;

int link_init(void)
{
    memset(&stats, 0, sizeof stats);
    pending = 0;
    slip_decoder_init(&dec, rx_frame, sizeof rx_frame);
    return link_port_init();
}

int link_send(const uint8_t *buf, size_t len)
{
    size_t n;
    if (len == 0 || len > LINK_MTU_MAX) {
        return LINK_ERR_TOO_BIG;
    }
    n = slip_encode(tx_frame, sizeof tx_frame, buf, len);
    if (n == 0) {
        return LINK_ERR_IO;
    }
    link_port_write(tx_frame, n);
    stats.datagrams_tx++;
    stats.bytes_tx += (uint32_t)len;
    return 0;
}

void link_idle(void)
{
    link_port_idle();
}

int link_poll(void)
{
    int c;
    while (pending == 0 && (c = link_port_getc()) >= 0) {
        unsigned long before = dec.errors, crc_before = dec.crc_errors;
        pending = slip_decode_byte(&dec, (uint8_t)c);
        if (dec.errors != before) {
            stats.rx_dropped++;
        }
        if (dec.crc_errors != crc_before) {
            stats.rx_crc_dropped++;
        }
    }
    return pending != 0;
}

int link_recv(uint8_t *buf, size_t cap, uint32_t timeout_ms)
{
    uint32_t t0 = link_port_ms();
    size_t len;
    for (;;) {
        if (link_poll()) {
            break;
        }
        if ((uint32_t)(link_port_ms() - t0) >= timeout_ms) {
            return 0;
        }
        link_port_idle();
    }
    len = pending;
    pending = 0;
    if (len > cap) {
        stats.rx_dropped++;
        return LINK_ERR_TOO_BIG;
    }
    memcpy(buf, rx_frame, len);
    stats.datagrams_rx++;
    stats.bytes_rx += (uint32_t)len;
    return (int)len;
}

static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24);
    p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);
    p[3] = (uint8_t)v;
}

int link_mark(char kind, uint32_t trial)
{
    uint8_t m[14] = {0x00, 'E', '2', 'M', 1};
    size_t n;
    m[5] = (uint8_t)kind;
    put_u32(&m[6], trial);
    put_u32(&m[10], stats.rx_crc_dropped);
    n = slip_encode(tx_frame, sizeof tx_frame, m, sizeof m);
    if (n == 0) {
        return LINK_ERR_IO;
    }
    link_port_write(tx_frame, n);
    return 0;
}

void link_get_stats(link_stats_t *out)
{
    *out = stats;
    out->rx_overruns = link_port_overruns();
}
