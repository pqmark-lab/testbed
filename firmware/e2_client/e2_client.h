/*
 * e2_client.h - one E2 trial: a DTLS 1.3 handshake as client, one 64-byte
 * application record, its echo, close; and the lines that report it.
 *
 * Portable: the same code runs on the L552 (main_board.c, link over SLIP on
 * USART2) and on the host (main_host.c, link over a UDP socket). The
 * transport is link_iface.h and nothing else.
 *
 * Output (text lines through bench_emit_line(), the harness's channel):
 *   #e2_client,...                banner (main_*.c)
 *   e2_raw header, then per trial:
 *   #flight,...                   one line per flight (see e2_flight_header())
 *   one e2_raw row                (see e2_raw_header())
 *   #end,<trials not ok>
 * Times are in units of the counter named in the row (`dwt_cyccnt` on the
 * board: core cycles; `clock_monotonic_ns` on the host). The host turns
 * e2_raw rows into E2 schema rows (orchestrator/e2_capture.py,
 * orchestrator/schema.md "E2").
 */
#ifndef E2_CLIENT_H
#define E2_CLIENT_H

#include <stddef.h>
#include <stdint.h>

/* Version of the e2_raw / #flight line layout. */
#define E2_RAW_SCHEMA 2 /* 2 (stage 9): + hs_result, app_result, app_retries, rx_crc_dropped */

#define E2_APP_BYTES 64u

typedef struct {
    char id;                  /* 'a'..'h' (stage 8 / 8b matrix) */
    const char *kex;          /* group name as in the CSV */
    int group;                /* wolfSSL named group */
    const char *auth;         /* p256, mldsa44, mldsa65, psk */
    const unsigned char *ca;  /* trust anchor (DER), NULL for psk */
    size_t ca_len;
} e2_cell_t;

/* The cell for `id`, or NULL if this build does not carry it (a board
 * image carries one cell, E2_CELL; the host build carries all eight). */
const e2_cell_t *e2_cell(char id);

typedef struct {
    uint64_t seed;        /* client RNG seed of trial 0; trial t uses seed + t */
    unsigned trials;
    unsigned first_trial; /* run trials first_trial..trials-1 (resume, orchestrator/run.py); 0 normally */
    unsigned mtu;         /* wolfSSL_dtls_set_mtu() */
    uint32_t gap_ms;      /* pause before each trial (server re-arms) */
    uint32_t app_timeout_ms; /* give up on the echo this long after the first copy */
    uint32_t rto_ms;      /* DTLS initial retransmission timeout (whole seconds in wolfSSL); also the app retry interval */
    /* E3 session (stage 16, 2026-11-01); session_ms 0 (default) keeps the E2 trial: handshake, one echo, close.
     * Otherwise, after the first echo, the session stays open until session_ms after the handshake's end, with one
     * echo every echo_ms (at echo_ms, 2 echo_ms, ... before session_ms) and, if ku_ms is not 0, one DTLS 1.3 key
     * update (RFC 9147 section 5.8) ku_ms after the handshake's end, acknowledged before the session goes on. */
    uint32_t session_ms;
    uint32_t echo_ms;
    uint32_t ku_ms;
} e2_cfg_t;

/* IDLE=stop1 (E3b): per-trial counts of the board port's Stop 1 sleeps (port_l552_usart2.c). */
typedef struct {
    uint32_t stops;                 /* Stop 1 entries */
    uint32_t timer_wakes;           /* woken by the LPTIM1 tick with no byte received */
    uint32_t wfi;                   /* plain WFI instead (the console still sending) */
    uint32_t relock_cycles_hsi;     /* wake to SYSCLK = PLL, in 16 MHz cycles, summed */
    uint32_t relock_cycles_hsi_max;
    uint32_t slept_ticks;           /* LSE ticks from entry to re-lock, summed */
} e2_stop1_stats_t;
void e2_stop1_take_stats(e2_stop1_stats_t *out);
uint32_t e2_stop1_hz_lse(void);
uint32_t e2_stop1_tick_lse(void);

/* wolfSSL_Init(), allocator hooks. Returns 0 on success. */
int e2_init(void);

/* Run trials cfg->first_trial .. cfg->trials - 1 of `cell` (trial t keeps seed
 * cfg->seed + t and its trial marker, so a resumed run repeats exactly what
 * the interrupted one would have done), emitting the header, the flight lines
 * and one row per trial, then "#end,<n>". Returns the number of trials
 * whose result is not "ok". */
unsigned e2_run(const e2_cell_t *cell, const e2_cfg_t *cfg);

/* Milliseconds from the cycle counter (E2_COUNTER_HZ, set by the build). */
uint32_t e2_now_ms(void);

/* The wolfSSL version string compiled in. */
const char *e2_wolfssl_version(void);

/* DTLS13_RETRANS_RN_SIZE the image was built with (user_settings.h). */
unsigned e2_retrans_rn(void);
/* 1 if the image keeps wolfSSL's DTLS 1.3 resend throttle (THROTTLE=on, user_settings.h). */
int e2_throttle(void);

#endif /* E2_CLIENT_H */
