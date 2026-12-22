/*
 * main_board.c - the E2 client on the NUCLEO-L552ZE-Q: E2_TRIALS trials of
 * E2_CELL, then idle.
 *
 * Fixed at build time (Makefile -> board_config.h): E2_CELL, E2_TRIALS,
 * E2_SEED, E2_FIRST_TRIAL (resume: trials before it are skipped), E2_MTU, E2_BAUD (USART2), E2_GAP_MS (pause before each trial),
 * E2_START_MS (pause after the banner, so the host's bridge and server are
 * listening before the first ClientHello), E2_APP_TIMEOUT_MS, E2_RTO_MS (DTLS
 * initial retransmission timeout; RETRANS_RN goes through user_settings.h).
 *
 * Text lines (banner, e2_raw header and rows, #flight, #end) go to the VCP
 * on LPUART1 through the harness's platform (firmware/l552zeq/platform.c,
 * CLOCK=nominal, UART=vcp); DTLS datagrams go over SLIP on USART2 to the
 * FTDI (link_slip_uart.c + port_l552_usart2.c).
 *
 * With E2_PRIM (Makefile PRIM=1) the image instead times each primitive
 * E2_PRIM_ITERS times (e2_prim.c) and prints #prim lines; no link is used.
 *
 * With E2_WCTEST (Makefile TEST=1) it runs wolfCrypt's own test suite
 * (wolfcrypt_test, e2_wctest.c) and prints its lines as #wctest,...; then
 * "#end,<0 | the suite's return code>". No link is used.
 */
#include <stddef.h>
#include <stdint.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_rng.h"
#include "e4_verify.h"
#include "e2_client.h"

#include "e2_prim.h"
#include "link_iface.h"
#if defined(E2_WCTEST)
#include <wolfssl/wolfcrypt/settings.h>
#include "wolfcrypt/test/test.h"
#endif

#ifndef E2_CELL
#error "E2_CELL (Makefile CELL=)"
#endif

size_t e2_heap_capacity(void); /* syscalls.c */

static void put(char *buf, size_t cap, size_t *n, const char *s)
{
    while (*s != '\0' && *n + 1u < cap) {
        buf[(*n)++] = *s++;
    }
    buf[*n] = '\0';
}

static void put_u(char *buf, size_t cap, size_t *n, uint32_t v)
{
    char d[11];
    size_t k = 0;
    do {
        d[k++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v != 0u);
    while (k > 0 && *n + 1u < cap) {
        buf[(*n)++] = d[--k];
    }
    buf[*n] = '\0';
}

int main(void)
{
    const e2_cell_t *cell;
    e2_cfg_t cfg;
    char banner[256];
    size_t n = 0;
    uint32_t t0;

    bench_platform_init();
    bench_init();
    bench_set_output(BENCH_OUT_TEXT);

    cell = e2_cell(E2_CELL);
    put(banner, sizeof banner, &n, "#e2_client,board=");
    put(banner, sizeof banner, &n, bench_platform_board());
    put(banner, sizeof banner, &n, ",fw=" BENCH_FW_COMMIT ",wolfssl=");
    put(banner, sizeof banner, &n, e2_wolfssl_version());
    put(banner, sizeof banner, &n, ",crypto=" E2_CRYPTO_NAME ",cell=");
    {
        char id[2] = {E2_CELL, '\0'};
        put(banner, sizeof banner, &n, id);
    }
#ifndef E2_IDLE_NAME
#define E2_IDLE_NAME "busy"
#endif
    put(banner, sizeof banner, &n, ",idle=" E2_IDLE_NAME ",clock_hz=");
    put_u(banner, sizeof banner, &n, BENCH_BOARD_HZ);
    put(banner, sizeof banner, &n, ",baud=");
    put_u(banner, sizeof banner, &n, E2_BAUD);
    put(banner, sizeof banner, &n, ",mtu=");
    put_u(banner, sizeof banner, &n, E2_MTU);
    put(banner, sizeof banner, &n, ",heap_capacity=");
    put_u(banner, sizeof banner, &n, (uint32_t)e2_heap_capacity());
    put(banner, sizeof banner, &n, ",stack_paint=");
    put_u(banner, sizeof banner, &n, BENCH_STACK_PAINT_BYTES);
    put(banner, sizeof banner, &n, ",rto_ms=");
    put_u(banner, sizeof banner, &n, E2_RTO_MS);
    put(banner, sizeof banner, &n, ",retrans_rn=");
    put_u(banner, sizeof banner, &n, e2_retrans_rn());
    put(banner, sizeof banner, &n, e2_throttle() ? ",throttle=on" : ",throttle=off");
    put(banner, sizeof banner, &n, ",vdd_mv=");
    put_u(banner, sizeof banner, &n, bench_platform_vdd_mv(NULL, NULL, NULL));
#if defined(E2_WCTEST)
    put(banner, sizeof banner, &n, ",mode=wctest");
    bench_emit_line(banner);
    if (e2_init() != 0) {
        bench_emit_line("#end,1");
        return 1;
    }
    bench_rng_seed(E2_SEED); /* e2_seed (the DRBG's seed source) reads this stream; unseeded it is constant */
    {
        int rc = (int)wolfcrypt_test(NULL);
        char end[24] = "#end,";



        size_t m = 5;
        if (rc < 0) {
            put(end, sizeof end, &m, "-");
            rc = -rc;
        }
        put_u(end, sizeof end, &m, (uint32_t)rc);
        bench_emit_line(end);
        return rc != 0;
    }
#endif
#if defined(E4_SELFTEST)
    {   /* E4 on-target self-test of one verifier (e4_verify.c): no link */
        unsigned bad;
        char end[16] = "#end,";
        size_t m = 5;
        put(banner, sizeof banner, &n, ",mode=e4test,e4=" E4_SCHEME_NAME);
        bench_emit_line(banner);
        if (e2_init() != 0) {
            bench_emit_line("#end,1");
            return 1;
        }
        bad = e4_selftest();
        put_u(end, sizeof end, &m, bad);
        bench_emit_line(end);
        return bad != 0;
    }
#endif
#if defined(E2_PRIM)
    put(banner, sizeof banner, &n, ",mode=prim");
    bench_emit_line(banner);
    if (e2_init() != 0) {
        bench_emit_line("#end,1");
        return 1;
    }
    {
        unsigned bad = e2_prim_run(E2_PRIM_ITERS, E2_SEED);
        char end[16] = "#end,";



        size_t m = 5;
        put_u(end, sizeof end, &m, bad);
        bench_emit_line(end);
    }
    return 0;
#endif
    bench_emit_line(banner);

    if (cell == NULL || link_init() != 0 || e2_init() != 0) {
        bench_emit_line("#error,setup");
        bench_emit_line("#end,1");
        return 1;
    }
#if E2_IDLE_STOP1
    {   /* E3b: the core clock against the LSE (measured in link_init), the link's actual baud from HSI16 */
        uint32_t div = (2u * 16000000u + E2_BAUD / 2u) / E2_BAUD;
        n = 0;
        put(banner, sizeof banner, &n, "#stop1_cfg,hz_lse=");
        put_u(banner, sizeof banner, &n, e2_stop1_hz_lse());
        put(banner, sizeof banner, &n, ",baud_actual=");
        put_u(banner, sizeof banner, &n, 2u * 16000000u / div);
        put(banner, sizeof banner, &n, ",tick_lse=");
        put_u(banner, sizeof banner, &n, e2_stop1_tick_lse());
#if E2_IDLE_STOP1LP
        put(banner, sizeof banner, &n, ",usart_clock=hsi16_on_demand,wake_clock=hsi16");
#else
        put(banner, sizeof banner, &n, ",usart_clock=hsi16_hsikeron,wake_clock=hsi16");
#endif
        bench_emit_line(banner);
    }
#endif

    t0 = e2_now_ms();
    while (e2_now_ms() - t0 < E2_START_MS) {
    }

    cfg.seed = E2_SEED;
    cfg.trials = E2_TRIALS;
    cfg.first_trial = E2_FIRST_TRIAL;
    cfg.mtu = E2_MTU;
    cfg.gap_ms = E2_GAP_MS;
    cfg.app_timeout_ms = E2_APP_TIMEOUT_MS;
    cfg.rto_ms = E2_RTO_MS;
    cfg.session_ms = E2_SESSION_MS;
    cfg.echo_ms = E2_ECHO_MS;
    cfg.ku_ms = E2_KU_MS;
    (void)e2_run(cell, &cfg);
    return 0;
}
