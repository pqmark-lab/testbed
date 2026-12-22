/*
 * main_host.c - the E2 client on the host, over UDP (link_udp_host.c).
 *
 *   e2_client_host --cell a [--host 127.0.0.1] [--port 11111] [--trials 1]
 *                  [--seed 1] [--mtu 1400] [--gap-ms 200] [--app-timeout-ms 10000]
 *   e2_client_host_slip --cell a --fd N [same options, no --host/--port]
 *   e2_client_host --prim N [--seed S]     time each primitive N times (e2_prim.c)
 *
 * Same trial code and output lines as the board image (e2_client.c); the
 * counter is clock_monotonic_ns, so times are nanoseconds. The _slip build
 * (E2_HOST_SLIP) uses the board's link, SLIP frames, over the inherited
 * file descriptor N (port_host_fd.c), normally a pty whose other end the
 * link emulator opens. Exit status: 0 if every trial is ok, 1 if any is
 * not, 2 on bad arguments or setup.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bench.h"
#include "bench_platform.h"
#include "e2_client.h"
#include "e2_prim.h"
#include "link_iface.h"
#if defined(E2_HOST_SLIP)
void link_port_host_fd(int f); /* port_host_fd.c */
#else
#include "link_udp_host.h"
#endif

static int usage(void)
{
    fprintf(stderr, "usage: e2_client_host --cell a..h [--host H] [--port P | --fd N] [--trials N] [--first-trial K] [--seed S]"
                    " [--mtu M] [--gap-ms G] [--app-timeout-ms T] [--rto-ms R] [--session-ms S --echo-ms E --ku-ms K]\n");
    return 2;
}

int main(int argc, char **argv)
{
    const char *host = "127.0.0.1";
    unsigned port = 11111;
    int fd = -1;
    unsigned prim = 0;
    char cell_id = 0;
    const e2_cell_t *cell;
    e2_cfg_t cfg;
    int i;
    char banner[256];

    cfg.seed = 1;
    cfg.trials = 1;
    cfg.first_trial = 0;
    cfg.mtu = 1400;
    cfg.gap_ms = 200;
    cfg.app_timeout_ms = 10000;
    cfg.rto_ms = 1000;
    cfg.session_ms = 0;
    cfg.echo_ms = 10000;
    cfg.ku_ms = 0;
    for (i = 1; i < argc; i++) {
        const char *a = argv[i];
        const char *v = (i + 1 < argc) ? argv[i + 1] : NULL;
        if (v == NULL) {
            return usage();
        }
        if (strcmp(a, "--cell") == 0) {
            cell_id = v[0];
        } else if (strcmp(a, "--host") == 0) {
            host = v;
        } else if (strcmp(a, "--port") == 0) {
            port = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--prim") == 0) {
            prim = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--fd") == 0) {
            fd = (int)strtol(v, NULL, 10);
        } else if (strcmp(a, "--trials") == 0) {
            cfg.trials = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--first-trial") == 0) {
            cfg.first_trial = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--seed") == 0) {
            cfg.seed = strtoull(v, NULL, 10);
        } else if (strcmp(a, "--mtu") == 0) {
            cfg.mtu = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--session-ms") == 0) {
            cfg.session_ms = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--echo-ms") == 0) {
            cfg.echo_ms = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--ku-ms") == 0) {
            cfg.ku_ms = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--gap-ms") == 0) {
            cfg.gap_ms = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--app-timeout-ms") == 0) {
            cfg.app_timeout_ms = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--rto-ms") == 0) {
            cfg.rto_ms = (uint32_t)strtoul(v, NULL, 10);
        } else {
            return usage();
        }
        i++;
    }
    if (prim > 0) { /* primitive timing only, no link (e2_prim.c) */
        bench_platform_init();
        bench_init();
        bench_set_output(BENCH_OUT_TEXT);
        if (e2_init() != 0) {
            return 2;
        }
        bench_emit_line("#e2_client,board=host,crypto=" E2_CRYPTO_NAME ",mode=prim");
        {
            unsigned bad = e2_prim_run(prim, cfg.seed);
            printf("#end,%u\n", bad);
            return bad == 0 ? 0 : 1;
        }
    }
    cell = e2_cell(cell_id);
    if (cell == NULL || cfg.trials == 0 || cfg.first_trial >= cfg.trials || cfg.mtu < 64 || cfg.mtu > LINK_MTU_MAX) {
        return usage();
    }

    bench_platform_init();
    bench_init();
    bench_set_output(BENCH_OUT_TEXT);
#if defined(E2_HOST_SLIP)
    (void)host;
    (void)port;
    link_port_host_fd(fd);
    if (fd < 0 || link_init() != 0 || e2_init() != 0) {
#else
    (void)fd;
    if (link_udp_host_config(host, port) != 0 || link_init() != 0 || e2_init() != 0) {
#endif
        fprintf(stderr, "e2_client_host: setup failed\n");
        return 2;
    }
#if defined(E2_HOST_SLIP)
    snprintf(banner, sizeof banner, "#e2_client,board=host,fw=%s,wolfssl=%s,cell=%c,kex=%s,auth=%s,rto_ms=%u,retrans_rn=%u,throttle=%s,link=slip_fd",
             BENCH_FW_COMMIT, e2_wolfssl_version(), cell->id, cell->kex, cell->auth,
             (unsigned)cfg.rto_ms, e2_retrans_rn(), e2_throttle() ? "on" : "off");
#else
    snprintf(banner, sizeof banner, "#e2_client,board=host,fw=%s,wolfssl=%s,cell=%c,kex=%s,auth=%s,rto_ms=%u,retrans_rn=%u,throttle=%s,peer=%s:%u",
             BENCH_FW_COMMIT, e2_wolfssl_version(), cell->id, cell->kex, cell->auth,
             (unsigned)cfg.rto_ms, e2_retrans_rn(), e2_throttle() ? "on" : "off", host, port);
#endif
    bench_emit_line(banner);
    return e2_run(cell, &cfg) == 0 ? 0 : 1;
}
