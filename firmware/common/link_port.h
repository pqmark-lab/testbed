/*
 * link_port.h - the byte port under link_slip_uart.c.
 *
 * A board implements it over its data UART, with an interrupt-driven
 * receive ring so that bytes arriving while the CPU is busy in a crypto
 * operation are kept, not overrun (e2_client/port_l552_usart2.c). The unit
 * tests implement it with a fake (tests/test_link_slip.c).
 */
#ifndef LINK_PORT_H
#define LINK_PORT_H

#include <stddef.h>
#include <stdint.h>

/* Set the port up. Returns 0 on success. */
int link_port_init(void);

/* Blocking write of raw bytes. */
void link_port_write(const uint8_t *data, size_t len);

/* Next received byte (0..255), or -1 if none is waiting. Never blocks. */
int link_port_getc(void);

/* Milliseconds from any fixed origin; wraps at 2^32. */
uint32_t link_port_ms(void);

/* Bytes lost by the port so far (hardware overrun or a full ring). */
uint32_t link_port_overruns(void);

/* Called while waiting for a byte that has not arrived: a port may sleep until the next event (a received byte or
 * its tick, so timeouts keep their resolution) or return at once. E3, 2026-11-01: the L552 client's IDLE=wfi
 * build sleeps in WFI; IDLE=busy (and the host and test ports) return at once, the loop spins as before. */
void link_port_idle(void);

#endif /* LINK_PORT_H */
