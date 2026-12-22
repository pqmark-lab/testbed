/*
 * link_udp_host.c - link_iface.h over a UDP socket, for the host build.
 *
 * The host build of the E2 client replaces the board's SLIP-over-USART2
 * link with a connected UDP socket to the DTLS server (or to the link
 * emulator's UDP side), so the whole client above link_iface.h runs
 * unchanged against wolfSSL's example server. Datagram semantics come
 * from UDP itself.
 */
#if !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200112L
#endif

#include "link_iface.h"

#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#include "link_udp_host.h"

static int sock = -1;
static struct sockaddr_in peer;
static link_stats_t stats;

int link_udp_host_config(const char *host, unsigned port)
{
    memset(&peer, 0, sizeof peer);
    peer.sin_family = AF_INET;
    peer.sin_port = htons((uint16_t)port);
    return inet_pton(AF_INET, host, &peer.sin_addr) == 1 ? 0 : -1;
}

int link_init(void)
{
    memset(&stats, 0, sizeof stats);
    if (sock >= 0) {
        close(sock);
    }
    sock = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock < 0) {
        return LINK_ERR_IO;
    }
    if (connect(sock, (const struct sockaddr *)&peer, sizeof peer) != 0) {
        return LINK_ERR_IO;
    }
    return 0;
}

int link_send(const uint8_t *buf, size_t len)
{
    if (len == 0 || len > LINK_MTU_MAX) {
        return LINK_ERR_TOO_BIG;
    }
    if (send(sock, buf, len, 0) != (ssize_t)len) {
        return LINK_ERR_IO;
    }
    stats.datagrams_tx++;
    stats.bytes_tx += (uint32_t)len;
    return 0;
}

static int wait_readable(uint32_t timeout_ms)
{
    struct pollfd p;
    p.fd = sock;
    p.events = POLLIN;
    p.revents = 0;
    return poll(&p, 1, (int)timeout_ms);
}

void link_idle(void)
{
}

int link_poll(void)
{
    return wait_readable(0) > 0;
}

int link_recv(uint8_t *buf, size_t cap, uint32_t timeout_ms)
{
    static uint8_t tmp[LINK_MTU_MAX + 1];
    ssize_t n;
    int r = wait_readable(timeout_ms);
    if (r == 0) {
        return 0;
    }
    if (r < 0) {
        return LINK_ERR_IO;
    }
    n = recv(sock, tmp, sizeof tmp, 0);
    if (n < 0) {
        return LINK_ERR_IO; /* e.g. ECONNREFUSED: no server yet */
    }
    if ((size_t)n > cap || (size_t)n > LINK_MTU_MAX) {
        stats.rx_dropped++;
        return LINK_ERR_TOO_BIG;
    }
    memcpy(buf, tmp, (size_t)n);
    stats.datagrams_rx++;
    stats.bytes_rx += (uint32_t)n;
    return (int)n;
}

int link_mark(char kind, uint32_t trial)
{
    (void)kind;
    (void)trial;
    return 0; /* no link emulator on a direct UDP link */
}

void link_get_stats(link_stats_t *out)
{
    *out = stats;
}
