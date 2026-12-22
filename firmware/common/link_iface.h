/*
 * link_iface.h - the datagram link between a board and the ground station.
 *
 * One call to link_send() is one datagram; one call to link_recv() returns
 * one whole datagram, never part of one and never two. Datagrams can be
 * lost, but they are never reordered, merged or split by the link. The TLS
 * stack's I/O callbacks (firmware/e2_client) sit on this interface and on
 * nothing else, so the transport underneath can change without touching
 * them.
 *
 * Implementations:
 *   link_slip_uart.c   SLIP frames with a CRC-16 (firmware/harness/slip.c) over
 *                      a byte port (link_port.h): USART2 to the FTDI on the
 *                      L552, a fake port in the unit tests
 *   e2_client/link_udp_host.c   a UDP socket, for the host build of the
 *                      E2 client (the link "mocked" by the real network)
 *
 * Every implementation keeps the counters in link_stats_t.
 */
#ifndef LINK_IFACE_H
#define LINK_IFACE_H

#include <stddef.h>
#include <stdint.h>

/* Largest datagram any implementation must carry (DTLS records plus
 * headers at wolfSSL's default MTU of 1400 B fit with room to spare). */
#define LINK_MTU_MAX 1500u

/* Return codes (negative); link_recv() returns 0 on timeout. */
#define LINK_ERR_TOO_BIG (-1) /* datagram larger than the buffer: dropped, counted */
#define LINK_ERR_IO (-2)      /* the port failed */

typedef struct {
    uint32_t datagrams_tx;
    uint32_t bytes_tx;     /* payload bytes, before framing */
    uint32_t datagrams_rx;
    uint32_t bytes_rx;
    uint32_t rx_dropped;   /* corrupt framing, too long, or too big for the caller */
    uint32_t rx_overruns;  /* bytes lost below the framing (UART overrun, full ring) */
    uint32_t rx_crc_dropped; /* frames whose CRC-16 did not match (SLIP links; 0 on UDP) */
} link_stats_t;

/* Bring up the link. Returns 0 on success. */
int link_init(void);

/* Send one datagram of `len` bytes (1..LINK_MTU_MAX). Blocks until the
 * bytes are handed to the port. Returns 0, or LINK_ERR_TOO_BIG / LINK_ERR_IO. */
int link_send(const uint8_t *buf, size_t len);

/* Wait up to `timeout_ms` for one datagram and copy it into `buf`.
 * Returns its length (> 0), 0 on timeout, or a negative LINK_ERR_*. A
 * datagram longer than `cap` is dropped whole (LINK_ERR_TOO_BIG), never
 * truncated. timeout_ms = 0 polls once. */
int link_recv(uint8_t *buf, size_t cap, uint32_t timeout_ms);

/* Non-zero if a whole datagram is waiting, so link_recv() would return at once. */
int link_poll(void);

/* Wait for the next event while nothing is waiting (E3, 2026-11-01): the board's IDLE=wfi build sleeps until a byte
 * or its 1 ms tick (link_port_idle); every other build returns at once. */
void link_idle(void);

/* Counters since link_init(). */
void link_get_stats(link_stats_t *out);

/* Tell the link emulator that trial `trial` starts now (kind 'T', just
 * before the trial's first datagram) or that the run is over (kind 'E',
 * `trial` = trials run). On a SLIP link this is a 14-byte control frame the
 * emulator consumes (emulator/trials.py: magic 00 'E' '2' 'M', version 1,
 * kind, u32 trial, u32 rx_crc_dropped, big-endian); it is not a datagram
 * and is not counted in the stats. A UDP link has no emulator: no-op.
 * Returns 0, or LINK_ERR_IO. */
int link_mark(char kind, uint32_t trial);

#endif /* LINK_IFACE_H */
