/*
 * e2_server.c - the E2 ground server: a DTLS 1.3 echo server on wolfSSL
 * (host build), with the client's run parameters as options and a
 * per-flight trace like the client's (firmware/e2_client/e2_client.c).
 *
 *   e2_server --port P [--bind 127.0.0.1] --cell a..h [--cookie on|off] [--rto-s N]
 *             [--mtu M] [--suite S] [--cert p256|mldsa44|mldsa65] [--psk] [--group G]
 *             [--seed S] [--certs DIR]
 *
 * --cell sets the cell's group, certificate or PSK (the client's matrix,
 * firmware/e2_client/e2_cells.c); --cert / --psk / --group override it.
 * --cookie off: wolfSSL_disable_hrr_cookie(). --rto-s: the initial DTLS
 * retransmission timeout, whole seconds (wolfSSL_dtls_set_timeout_init),
 * the client's RTO_MS / 1000. The retransmission window
 * (DTLS13_RETRANS_RN_SIZE) is a build variant: ground/e2_server/Makefile
 * RETRANS_RN=3|16. --seed seeds wolfSSL's DRBG through a deterministic
 * stream (TEST ONLY, never for real keys), so the server's side of a
 * handshake is a function of the seed, as the client's is.
 *
 * One process serves sessions one after another (orchestrator.e2_servers
 * starts one per trial). A session starts with a datagram from a new
 * peer, then wolfSSL_accept() and an echo of every application record
 * until close_notify, an error, or SIGTERM.
 *
 * Output on stdout (line-buffered):
 *   #e2_server,key=value,...                 banner
 *   #sflight_header,... / #sflight,...       one line per flight, as the client's #flight
 *   #srow_header,... / #srow,...             one line per session
 *   #end_server,<sessions>
 * dir "up" is client to server (as on the client); times are
 * CLOCK_MONOTONIC nanoseconds from the session's first datagram.
 */
#define _POSIX_C_SOURCE 200809L

#include <wolfssl/options.h>
#include <wolfssl/ssl.h>
#include <wolfssl/wolfio.h>
#include <wolfssl/version.h>
#include <wolfssl/internal.h> /* E3 session idle: whether anything awaits an ACK or a retransmission */

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "e2s_seed.h"

#ifndef E2S_FW_COMMIT
#define E2S_FW_COMMIT "unknown"
#endif
#ifndef E2S_RETRANS_RN
#define E2S_RETRANS_RN 3
#endif
#ifndef E2S_LIB_COMMIT
#define E2S_LIB_COMMIT "unknown"
#endif

#define MAX_DGRAM 2048
#define MAX_FLIGHTS 4096

/* ---- seeded DRBG seed (TEST ONLY) ------------------------------------------- */

static uint64_t seed_state;

static uint64_t splitmix64(void)
{
    uint64_t z = (seed_state += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

int e2s_seed(unsigned char *out, unsigned int sz)
{
    unsigned int i;
    uint64_t w = 0;
    for (i = 0; i < sz; i++) {
        if (i % 8u == 0u) {
            w = splitmix64();
        }
        out[i] = (unsigned char)(w >> (8u * (i % 8u)));
    }
    return 0;
}

/* ---- options ------------------------------------------------------------------ */

typedef struct {
    const char *bind;
    unsigned port;
    char cell;
    const char *cookie;
    unsigned rto_s;
    unsigned mtu;
    const char *suite;
    const char *cert; /* p256, mldsa44, mldsa65, or NULL with psk */
    int psk;
    const char *group;
    unsigned long long seed;
    const char *certs;
    /* E4 (stage 17): deliver the 64 KiB image and a signature after the handshake (e4_serve) */
    const char *e4_dir;    /* ground/e4_vectors */
    const char *e4_scheme; /* mldsa44, mldsa44_extmu, slhdsa128s, lms, ecdsa */
    int e4_corrupt;        /* flip one bit of the signature (the run's rejection trial) */
    unsigned e4_idle_s;    /* E4 resume: end the session after this long without the request or an ack (0: never) */
} opts_t;

static int group_id(const char *name)
{
    if (strcmp(name, "X25519MLKEM768") == 0) {
        return WOLFSSL_X25519MLKEM768;
    }
    if (strcmp(name, "ML-KEM-768") == 0 || strcmp(name, "ML_KEM_768") == 0) {
        return WOLFSSL_ML_KEM_768;
    }
    if (strcmp(name, "X25519") == 0) {
        return WOLFSSL_ECC_X25519;
    }
    return 0;
}

static int cell_defaults(opts_t *o)
{
    static const struct {
        char id;
        const char *group, *cert;
        int psk;
    } cells[] = {
        {'a', "X25519MLKEM768", "p256", 0},   {'b', "X25519MLKEM768", "mldsa44", 0},
        {'c', "X25519MLKEM768", "mldsa65", 0}, {'d', "ML-KEM-768", "p256", 0},
        {'e', "X25519MLKEM768", NULL, 1},      {'f', "X25519", "p256", 0},
        {'g', "ML-KEM-768", NULL, 1},          {'h', "ML-KEM-768", "mldsa44", 0},
    };
    size_t i;
    for (i = 0; i < sizeof cells / sizeof cells[0]; i++) {
        if (cells[i].id == o->cell) {
            if (o->group == NULL) {
                o->group = cells[i].group;
            }
            if (o->cert == NULL && !o->psk) {
                o->cert = cells[i].cert;
                o->psk = cells[i].psk;
            }
            return 0;
        }
    }
    return -1;
}

/* ---- trace (as the client's) -------------------------------------------------- */

enum { DIR_UP = 0, DIR_DOWN = 1 };

typedef struct {
    uint8_t dir, app;
    uint32_t datagrams, bytes, records;
    uint64_t t_first, t_last;
} flight_t;

typedef struct {
    int sock;
    struct sockaddr_in peer;
    int have_peer;
    uint8_t pending[MAX_DGRAM];
    size_t pending_len;

    unsigned session;
    uint64_t t0;
    char start_utc[96];
    flight_t fl[MAX_FLIGHTS];
    unsigned n_fl;
    uint32_t fl_overflow;
    int app_phase;
    int after_timeout, round_counted;
    uint32_t timeouts, retx_rounds, retx_datagrams, retx_bytes;
    uint32_t dg_up, dg_down, b_up, b_down, app_records, app_bytes;
} srv_t;

static srv_t S;
static uint64_t read_until_ns; /* E4: io_recv returns WANT_READ at this time (0: unbounded) */
static volatile sig_atomic_t stopping;
/* --hold-session (E3, stage 16, 2026-11-01): in the application phase, with nothing awaiting an ACK and no ACK owed,
 * wait for the client's next record without a DTLS timeout (no retransmission is due, and a timeout would send
 * stray ACKs into the client's idle period); the session ends with the client's close_notify or the controller's
 * stop, as before. Without it the server times out as in every E2 run. */
static int hold_session;

static int session_idle(const WOLFSSL *ssl)
{
    return hold_session && S.app_phase && ssl->dtls13Rtx.rtxRecords == NULL && ssl->dtls13Rtx.seenRecords == NULL &&
           !ssl->dtls13Rtx.sendAcks && !ssl->dtls13WaitKeyUpdateAck && !ssl->dtls13DoKeyUpdate;
}

static uint64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static void utc_now(char *buf, size_t cap)
{
    struct timespec ts;
    struct tm tm;
    clock_gettime(CLOCK_REALTIME, &ts);
    gmtime_r(&ts.tv_sec, &tm);
    snprintf(buf, cap, "%04d-%02d-%02dT%02d:%02d:%02d.%03ld+00:00", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday,
             tm.tm_hour, tm.tm_min, tm.tm_sec, ts.tv_nsec / 1000000L);
}

static uint32_t count_records(const uint8_t *p, size_t n)
{
    uint32_t records = 0;
    size_t i = 0;
    while (i < n) {
        uint8_t b = p[i];
        size_t len;
        records++;
        if ((b & 0xE0u) == 0x20u) {
            size_t hdr = 1u + ((b & 0x08u) ? 2u : 1u);
            if (b & 0x10u) {
                return records;
            }
            if (b & 0x04u) {
                if (i + hdr + 2u > n) {
                    return records;
                }
                len = ((size_t)p[i + hdr] << 8) | p[i + hdr + 1u];
                hdr += 2u;
            } else {
                len = n - i - hdr;
            }
            i += hdr + len;
        } else {
            if (i + 13u > n) {
                return records;
            }
            len = ((size_t)p[i + 11u] << 8) | p[i + 12u];
            i += 13u + len;
        }
    }
    return records;
}

static void trace(uint8_t dir, const uint8_t *buf, size_t n)
{
    uint64_t t = now_ns();
    flight_t *f;
    if (dir == DIR_UP) {
        S.dg_up++;
        S.b_up += (uint32_t)n;
    } else {
        S.dg_down++;
        S.b_down += (uint32_t)n;
    }
    if (S.n_fl == 0 || S.fl[S.n_fl - 1u].dir != dir || S.fl[S.n_fl - 1u].app != (uint8_t)S.app_phase) {
        if (S.n_fl == MAX_FLIGHTS) {
            S.fl_overflow++;
            return;
        }
        f = &S.fl[S.n_fl++];
        memset(f, 0, sizeof *f);
        f->dir = dir;
        f->app = (uint8_t)S.app_phase;
        f->t_first = t;
    }
    f = &S.fl[S.n_fl - 1u];
    f->datagrams++;
    f->bytes += (uint32_t)n;
    f->records += count_records(buf, n);
    f->t_last = t;
}

/* ---- I/O callbacks on our own UDP socket --------------------------------------- */

static int same_peer(const struct sockaddr_in *a)
{
    return a->sin_addr.s_addr == S.peer.sin_addr.s_addr && a->sin_port == S.peer.sin_port;
}

static int io_send(WOLFSSL *ssl, char *buf, int sz, void *ctx)
{
    (void)ssl;
    (void)ctx;
    if (sendto(S.sock, buf, (size_t)sz, 0, (const struct sockaddr *)&S.peer, sizeof S.peer) != sz) {
        return WOLFSSL_CBIO_ERR_GENERAL;
    }
    if (S.after_timeout) {
        if (!S.round_counted) {
            S.retx_rounds++;
            S.round_counted = 1;
        }
        S.retx_datagrams++;
        S.retx_bytes += (uint32_t)sz;
    }
    trace(DIR_DOWN, (const uint8_t *)buf, (size_t)sz);
    return sz;
}

static int io_recv(WOLFSSL *ssl, char *buf, int sz, void *ctx)
{
    int timeout_ms = wolfSSL_dtls_get_current_timeout(ssl) * 1000;
    uint64_t start = now_ns();
    (void)ctx;
    if (S.pending_len > 0) {
        size_t n = S.pending_len < (size_t)sz ? S.pending_len : (size_t)sz;
        memcpy(buf, S.pending, n);
        S.pending_len = 0;
        trace(DIR_UP, (const uint8_t *)buf, n);
        return (int)n;
    }
    if (wolfSSL_dtls13_use_quick_timeout(ssl)) {
        timeout_ms /= 4;
    }
    for (;;) {
        struct pollfd p = {S.sock, POLLIN, 0};
        int left = timeout_ms - (int)((now_ns() - start) / 1000000ull);
        struct sockaddr_in from;
        socklen_t flen = sizeof from;
        ssize_t n;
        int r;
        if (stopping) {
            return WOLFSSL_CBIO_ERR_CONN_CLOSE;
        }
        if (read_until_ns != 0u) { /* E4: a bounded read (an ack or the request) */
            uint64_t t = now_ns();
            if (t >= read_until_ns) {
                return WOLFSSL_CBIO_ERR_WANT_READ;
            }
            left = (int)((read_until_ns - t) / 1000000ull) + 1;
        }
        if (session_idle(ssl) && read_until_ns == 0u) {
            left = 1000; /* idle: wait on, in slices so `stopping` is seen */
        } else if (left <= 0) {
            break;
        }
        r = poll(&p, 1, left);
        if (r < 0) {
            if (errno == EINTR) {
                continue;
            }
            return WOLFSSL_CBIO_ERR_GENERAL;
        }
        if (r == 0) {
            /* E4: a bounded read (an ack or the request) is not a DTLS timeout: loop to its deadline, where the
             * check above returns WANT_READ. As a DTLS timeout it doubled wolfSSL's timer on each wait and, after
             * enough losses in a row (leo_narrow, RTO 5 s), failed the session (e4_main_g2 first attempt). */
            if (session_idle(ssl) || read_until_ns != 0u) {
                continue;
            }
            break;
        }
        n = recvfrom(S.sock, buf, (size_t)sz, 0, (struct sockaddr *)&from, &flen);
        if (n <= 0 || !same_peer(&from)) {
            continue; /* another peer's datagram: not this session's */
        }
        S.after_timeout = 0;
        trace(DIR_UP, (const uint8_t *)buf, (size_t)n);
        return (int)n;
    }
    S.timeouts++;
    S.after_timeout = 1;
    S.round_counted = 0;
    return WOLFSSL_CBIO_ERR_TIMEOUT;
}

/* PSK: the client's (and wolfSSL's example server's) test PSK. TEST ONLY. */
static const char *psk_suite;

static unsigned int psk_cb(WOLFSSL *ssl, const char *identity, unsigned char *key, unsigned int key_max_len,
                           const char **ciphersuite)
{
    unsigned i;
    (void)ssl;
    if (strcmp(identity, "Client_identity") != 0 || key_max_len < 32u) {
        return 0;
    }
    for (i = 0; i < 32u; i++) {
        key[i] = (unsigned char)(0x01u + 0x22u * (i % 8u));
    }
    *ciphersuite = psk_suite;
    return 32u;
}

/* ---- output -------------------------------------------------------------------- */

static void emit_session(const char *result, int err, uint64_t hs_ns)
{
    unsigned i;
    for (i = 0; i < S.n_fl; i++) {
        const flight_t *f = &S.fl[i];
        printf("#sflight,%u,%u,%s,%s,%u,%u,%u,%llu,%llu\n", S.session, i, f->app ? "app" : "hs",
               f->dir == DIR_UP ? "up" : "down", (unsigned)f->datagrams, (unsigned)f->bytes, (unsigned)f->records,
               (unsigned long long)(f->t_first - S.t0), (unsigned long long)(f->t_last - S.t0));
    }
    printf("#srow,%u,%s,%s,%d,%llu,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%s:%u\n", S.session, S.start_utc, result, err,
           (unsigned long long)hs_ns, (unsigned)S.app_records, (unsigned)S.app_bytes, (unsigned)S.timeouts,
           (unsigned)S.retx_rounds, (unsigned)S.retx_datagrams, (unsigned)S.retx_bytes, (unsigned)S.dg_up,
           (unsigned)S.dg_down, (unsigned)S.b_up, (unsigned)S.b_down, (unsigned)S.fl_overflow,
           inet_ntoa(S.peer.sin_addr), (unsigned)ntohs(S.peer.sin_port));
    fflush(stdout);
}

/* ---- one session ------------------------------------------------------------- */


/* ---- E4: firmware-signature delivery (stage 17, 2026-11-02; the client's side in e2_client.c e4_deliver) ---------
 *   client E4R <u16 chunk>; server E4H <u32 image> <u16 sig> <u16 chunk> <u16 chunks>, acked E4A 0xFFFF;
 *   server E4C <u16 seq> <data> per chunk of image || signature, each resent every RTO until E4A <seq>.
 * Resume (E4_RESUME on the client, e4_resume campaigns, 2026-11-03): the request may carry the first chunk the client
 * still needs, E4R <u16 chunk> <u16 from>, in a new session after the link was lost (the next pass); the server then
 * sends the header and the chunks from `from`. With --e4-idle-s the server ends a session after that long without the
 * request or an ack ("e4_lost"), so the next pass's session can be accepted. */
#define E4_IMAGE 65536u
static uint8_t e4_blob[E4_IMAGE + 8192u];
static size_t e4_sig_len;
static uint32_t e4_sends, e4_resends, e4_from;

static int e4_load_hex(const char *dir, const char *name, uint8_t *out, size_t cap, size_t *len)
{
    char path[512];
    FILE *f;
    int c, hi = -1;
    size_t n = 0;
    snprintf(path, sizeof path, "%s/%s.hex", dir, name);
    if ((f = fopen(path, "r")) == NULL) {
        return -1;
    }
    while ((c = fgetc(f)) != EOF) {
        int v = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : -1;
        if (v < 0) {
            continue;
        }
        if (hi < 0) {
            hi = v;
        } else {
            if (n >= cap) {
                fclose(f);
                return -1;
            }
            out[n++] = (uint8_t)(hi << 4 | v);
            hi = -1;
        }
    }
    fclose(f);
    *len = n;
    return 0;
}

static int e4_load(const opts_t *o)
{
    char name[64];
    size_t n;
    const char *pre = strncmp(o->e4_scheme, "mldsa44", 7) == 0 ? "mldsa44" : o->e4_scheme;
    if (e4_load_hex(o->e4_dir, "image", e4_blob, E4_IMAGE, &n) != 0 || n != E4_IMAGE) {
        return -1;
    }
    snprintf(name, sizeof name, "%s_sig", pre);
    if (e4_load_hex(o->e4_dir, name, e4_blob + E4_IMAGE, sizeof e4_blob - E4_IMAGE, &e4_sig_len) != 0) {
        return -1;
    }
    if (o->e4_corrupt) {
        e4_blob[E4_IMAGE + e4_sig_len / 2] ^= 0x01; /* the same bit the client's self-test flips */
    }
    return 0;
}

/* Read one record until `until` (ns); returns its length, 0 at the deadline, < 0 on a session error. */
static int e4_read(WOLFSSL *ssl, uint8_t *buf, int cap, uint64_t until)
{
    int n;
    read_until_ns = until;
    n = wolfSSL_read(ssl, buf, cap);
    read_until_ns = 0;
    if (n > 0) {
        return n;
    }
    n = wolfSSL_get_error(ssl, n);
    if (n == WOLFSSL_ERROR_WANT_READ || n == WOLFSSL_ERROR_WANT_WRITE || n == WC_NO_ERR_TRACE(WOLFSSL_CBIO_ERR_TIMEOUT)) {
        return 0;
    }
    return -1;
}

static const char *e4_serve(WOLFSSL *ssl, const opts_t *o)
{
    uint8_t rec[2048], hdr[13];
    uint32_t chunk = 0, chunks, seq, from = 0;
    uint64_t rto = (uint64_t)o->rto_s * 1000000000ull;
    uint64_t idle = (uint64_t)o->e4_idle_s * 1000000000ull, progress = now_ns();
    size_t total = E4_IMAGE + e4_sig_len;
    e4_sends = e4_resends = 0;
    e4_from = 0;
    /* the request */
    while (chunk == 0) {
        int n = e4_read(ssl, rec, sizeof rec, now_ns() + 1000000000ull);
        if (stopping) {
            return "e4_stopped_req";
        }
        if (n < 0) {
            return "e4_fail_req";
        }
        if (n >= 5 && rec[0] == 'E' && rec[1] == '4' && rec[2] == 'R') {
            chunk = ((uint32_t)rec[3] << 8) | rec[4];
            from = n >= 7 ? ((uint32_t)rec[5] << 8) | rec[6] : 0u;
        } else if (idle != 0u && now_ns() - progress >= idle) {
            return "e4_lost_req";
        }
    }
    if (chunk < 16u || chunk > sizeof rec - 5u) {
        return "e4_bad_chunk";
    }
    chunks = (uint32_t)((total + chunk - 1) / chunk);
    if (from >= chunks) {
        return "e4_bad_from";
    }
    e4_from = from;
    hdr[0] = 'E'; hdr[1] = '4'; hdr[2] = 'H';
    hdr[3] = (uint8_t)(E4_IMAGE >> 24); hdr[4] = (uint8_t)(E4_IMAGE >> 16); hdr[5] = (uint8_t)(E4_IMAGE >> 8);
    hdr[6] = (uint8_t)E4_IMAGE;
    hdr[7] = (uint8_t)(e4_sig_len >> 8); hdr[8] = (uint8_t)e4_sig_len;
    hdr[9] = (uint8_t)(chunk >> 8); hdr[10] = (uint8_t)chunk;
    hdr[11] = (uint8_t)(chunks >> 8); hdr[12] = (uint8_t)chunks;
    /* the header, then each chunk: send, wait for its ack, resend every RTO */
    for (seq = 0xFFFFu;; seq = (seq == 0xFFFFu) ? from : seq + 1u) {
        const uint8_t *msg;
        size_t len;
        uint8_t c[2048];
        if (seq != 0xFFFFu && seq >= chunks) {
            break;
        }
        if (seq == 0xFFFFu) {
            msg = hdr;
            len = sizeof hdr;
        } else {
            size_t off = (size_t)seq * chunk, k = total - off < chunk ? total - off : chunk;
            c[0] = 'E'; c[1] = '4'; c[2] = 'C'; c[3] = (uint8_t)(seq >> 8); c[4] = (uint8_t)seq;
            memcpy(c + 5, e4_blob + off, k);
            msg = c;
            len = 5 + k;
        }
        for (;;) {
            uint64_t until;
            int acked = 0;
            if (idle != 0u && now_ns() - progress >= idle) {
                return "e4_lost"; /* the link is gone (the pass ended): free the server for the next pass's session */
            }
            if (wolfSSL_write(ssl, msg, (int)len) != (int)len) {
                return "e4_fail_write";
            }
            e4_sends++;
            until = now_ns() + rto;
            while (!acked) {
                int n = e4_read(ssl, rec, sizeof rec, until);
                if (stopping) {
                    return "e4_stopped";
                }
                if (n < 0) {
                    return "e4_fail_read";
                }
                if (n == 0) {
                    break; /* no ack within the RTO: resend */
                }
                if (n >= 5 && rec[0] == 'E' && rec[1] == '4' && rec[2] == 'A' &&
                    (((uint32_t)rec[3] << 8) | rec[4]) == seq) {
                    acked = 1;
                    progress = now_ns();
                }
                /* anything else (a repeated request or a late ack): wait on */
            }
            if (acked) {
                break;
            }
            e4_resends++;
        }
    }
    return o->e4_corrupt ? "e4_sent_corrupt" : "e4_sent";
}

static void session(WOLFSSL_CTX *ctx, const opts_t *o)
{
    WOLFSSL *ssl = wolfSSL_new(ctx);
    uint64_t hs_ns = 0;
    const char *result = "unknown";
    int err = 0, ret;
    unsigned char buf[MAX_DGRAM];
    int group = group_id(o->group);

    if (ssl == NULL || wolfSSL_dtls_set_mtu(ssl, (unsigned short)o->mtu) != WOLFSSL_SUCCESS ||
        wolfSSL_set_groups(ssl, &group, 1) != WOLFSSL_SUCCESS ||
        wolfSSL_dtls_set_timeout_init(ssl, (int)o->rto_s) != WOLFSSL_SUCCESS ||
        (strcmp(o->cookie, "off") == 0 && wolfSSL_disable_hrr_cookie(ssl) != WOLFSSL_SUCCESS)) {
        emit_session("setup_fail", 0, 0);
        wolfSSL_free(ssl);
        return;
    }
    wolfSSL_dtls_set_using_nonblock(ssl, 0);
    for (;;) {
        ret = wolfSSL_accept(ssl);
        if (ret == WOLFSSL_SUCCESS) {
            break;
        }
        err = wolfSSL_get_error(ssl, ret);
        if (stopping) {
            result = "stopped_hs";
            goto done;
        }
        if (err == WOLFSSL_ERROR_WANT_READ || err == WOLFSSL_ERROR_WANT_WRITE) {
            continue; /* the stateless cookie exchange returns between ClientHellos */
        }
        result = "hs_fail";
        goto done;
    }
    hs_ns = now_ns() - S.t0;
    S.app_phase = 1;
    err = 0;
    if (o->e4_dir != NULL) { /* E4: the delivery takes the echo's place; then wait for the client's close */
        result = e4_serve(ssl, o);
        S.app_records = e4_sends;
        S.retx_datagrams += e4_resends;
        if (o->e4_idle_s != 0u) { /* E4 resume: where this session's delivery started (only on resume runs) */
            printf("#se4resume,%u,%u,%u,%u,%s\n", S.session, (unsigned)e4_from, (unsigned)e4_sends,
                   (unsigned)e4_resends, result);
        }
        if (strncmp(result, "e4_sent", 7) != 0) {
            goto done;
        }
    }
    for (;;) {
        int n = wolfSSL_read(ssl, buf, (int)sizeof buf);
        if (n > 0) {
            S.app_records++;
            S.app_bytes += (uint32_t)n;
            if (wolfSSL_write(ssl, buf, n) != n) {
                err = wolfSSL_get_error(ssl, 0);
                result = "app_fail";
                goto done;
            }
            continue;
        }
        err = wolfSSL_get_error(ssl, n);
        if (err == WOLFSSL_ERROR_ZERO_RETURN) {
            result = S.app_records > 0 ? "ok" : "closed_no_data";
            err = 0;
            goto done;
        }
        if (stopping) {
            result = S.app_records > 0 ? "stopped_after_echo" : "stopped_app";
            err = 0;
            goto done;
        }
        if (err == WOLFSSL_ERROR_WANT_READ || err == WOLFSSL_ERROR_WANT_WRITE) {
            continue;
        }
        result = S.app_records > 0 ? "app_idle_after_echo" : "app_fail";
        goto done;
    }
done:
    emit_session(result, err, hs_ns);
    wolfSSL_free(ssl);
}

/* Wait for a session's first datagram (from any peer). Returns 0, or -1 when stopping. */
static int wait_first(void)
{
    for (;;) {
        struct pollfd p = {S.sock, POLLIN, 0};
        struct sockaddr_in from;
        socklen_t flen = sizeof from;
        ssize_t n;
        if (stopping) {
            return -1;
        }
        if (poll(&p, 1, -1) <= 0) {
            continue;
        }
        n = recvfrom(S.sock, S.pending, sizeof S.pending, 0, (struct sockaddr *)&from, &flen);
        if (n <= 0) {
            continue;
        }
        S.peer = from;
        S.pending_len = (size_t)n;
        return 0;
    }
}

static void on_term(int sig)
{
    (void)sig;
    stopping = 1;
}

static int usage(void)
{
    fprintf(stderr, "usage: e2_server --port P --cell a..h [--bind H] [--cookie on|off] [--rto-s N] [--mtu M]"
                    " [--suite S] [--cert p256|mldsa44|mldsa65] [--psk] [--group G] [--seed S] [--certs DIR] [--hold-session]"
                    " [--e4-dir DIR --e4-scheme S [--e4-corrupt] [--e4-idle-s S]]\n");
    return 2;
}

int main(int argc, char **argv)
{
    opts_t o = {"127.0.0.1", 11111, 0, "on", 1, 1400, "TLS13-AES256-GCM-SHA384", NULL, 0, NULL, 1, "data/certs/test",
                NULL, NULL, 0, 0};
    WOLFSSL_CTX *ctx;
    struct sockaddr_in addr;
    struct sigaction sa;
    int i, one = 1;
    unsigned sessions = 0;

    for (i = 1; i < argc; i++) {
        const char *a = argv[i];
        const char *v = (i + 1 < argc) ? argv[i + 1] : NULL;
        if (strcmp(a, "--psk") == 0) {
            o.psk = 1;
            o.cert = NULL;
            continue;
        }
        if (strcmp(a, "--hold-session") == 0) {
            hold_session = 1;
            continue;
        }
        if (strcmp(a, "--e4-corrupt") == 0) {
            o.e4_corrupt = 1;
            continue;
        }
        if (v == NULL) {
            return usage();
        }
        if (strcmp(a, "--port") == 0) {
            o.port = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--bind") == 0) {
            o.bind = v;
        } else if (strcmp(a, "--cell") == 0) {
            o.cell = v[0];
        } else if (strcmp(a, "--cookie") == 0) {
            o.cookie = v;
        } else if (strcmp(a, "--rto-s") == 0) {
            o.rto_s = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--mtu") == 0) {
            o.mtu = (unsigned)strtoul(v, NULL, 10);
        } else if (strcmp(a, "--suite") == 0) {
            o.suite = v;
        } else if (strcmp(a, "--cert") == 0) {
            o.cert = v;
            o.psk = 0;
        } else if (strcmp(a, "--group") == 0) {
            o.group = v;
        } else if (strcmp(a, "--seed") == 0) {
            o.seed = strtoull(v, NULL, 10);
        } else if (strcmp(a, "--certs") == 0) {
            o.certs = v;
        } else if (strcmp(a, "--e4-dir") == 0) {
            o.e4_dir = v;
        } else if (strcmp(a, "--e4-scheme") == 0) {
            o.e4_scheme = v;
        } else if (strcmp(a, "--e4-idle-s") == 0) {
            o.e4_idle_s = (unsigned)strtoul(v, NULL, 10);
        } else {
            return usage();
        }
        i++;
    }
    if (o.cell != 0 && cell_defaults(&o) != 0) {
        return usage();
    }
    if (o.group == NULL || group_id(o.group) == 0 || (o.cert == NULL && !o.psk) || o.rto_s < 1 ||
        (strcmp(o.cookie, "on") != 0 && strcmp(o.cookie, "off") != 0)) {
        return usage();
    }
    seed_state = o.seed;
    if (o.e4_dir != NULL && (o.e4_scheme == NULL || e4_load(&o) != 0)) {
        fprintf(stderr, "e2_server: --e4-dir %s --e4-scheme %s: vectors not loaded\n", o.e4_dir,
                o.e4_scheme ? o.e4_scheme : "(none)");
        return 2;
    }
    psk_suite = o.suite;
    setvbuf(stdout, NULL, _IOLBF, 0);

    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_term; /* no SA_RESTART: poll() returns EINTR */
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);

    if (wolfSSL_Init() != WOLFSSL_SUCCESS || (ctx = wolfSSL_CTX_new(wolfDTLSv1_3_server_method())) == NULL) {
        fprintf(stderr, "e2_server: wolfSSL init failed\n");
        return 1;
    }
    wolfSSL_CTX_SetIORecv(ctx, io_recv);
    wolfSSL_CTX_SetIOSend(ctx, io_send);
    wolfSSL_CTX_set_verify(ctx, WOLFSSL_VERIFY_NONE, NULL);
    if (wolfSSL_CTX_set_cipher_list(ctx, o.suite) != WOLFSSL_SUCCESS) {
        fprintf(stderr, "e2_server: suite %s not available\n", o.suite);
        return 1;
    }
    if (o.psk) {
        wolfSSL_CTX_set_psk_server_tls13_callback(ctx, psk_cb);
    } else {
        char crt[512], key[512];
        snprintf(crt, sizeof crt, "%s/%s/server.pem", o.certs, o.cert);
        snprintf(key, sizeof key, "%s/%s/server-key.pem", o.certs, o.cert);
        if (wolfSSL_CTX_use_certificate_chain_file(ctx, crt) != WOLFSSL_SUCCESS ||
            wolfSSL_CTX_use_PrivateKey_file(ctx, key, WOLFSSL_FILETYPE_PEM) != WOLFSSL_SUCCESS) {
            fprintf(stderr, "e2_server: cannot load %s / %s\n", crt, key);
            return 1;
        }
    }

    S.sock = socket(AF_INET, SOCK_DGRAM, 0);
    memset(&addr, 0, sizeof addr);
    addr.sin_family = AF_INET;
    addr.sin_port = htons((uint16_t)o.port);
    if (S.sock < 0 || inet_pton(AF_INET, o.bind, &addr.sin_addr) != 1 ||
        setsockopt(S.sock, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one) != 0 ||
        bind(S.sock, (const struct sockaddr *)&addr, sizeof addr) != 0) {
        fprintf(stderr, "e2_server: cannot bind %s:%u: %s\n", o.bind, o.port, strerror(errno));
        return 1;
    }

    printf("#e2_server,impl=e2_server,fw=%s,wolfssl=%s,lib_commit=%s,cell=%c,group=%s,auth=%s,suite=%s,"
           "cookie=%s,rto_s=%u,retrans_rn=%u,mtu=%u,bind=%s,port=%u,seed=%llu\n",
           E2S_FW_COMMIT, LIBWOLFSSL_VERSION_STRING, E2S_LIB_COMMIT, o.cell ? o.cell : '-', o.group,
           o.psk ? "psk" : o.cert, o.suite, o.cookie, o.rto_s, (unsigned)E2S_RETRANS_RN, o.mtu, o.bind, o.port, o.seed);
    printf("#sflight_header,session,idx,phase,dir,datagrams,bytes,records,t_first_ns,t_last_ns\n");
    printf("#srow_header,session,start_utc,result,err,handshake_ns,app_records,app_bytes,timeouts,retx_rounds,"
           "retx_datagrams,retx_bytes,datagrams_up,datagrams_down,bytes_up,bytes_down,flight_overflow,peer\n");

    while (wait_first() == 0) {
        unsigned keep = sessions;
        memset(&S.fl, 0, sizeof S.fl);
        S.session = keep;
        S.n_fl = 0;
        S.fl_overflow = 0;
        S.app_phase = 0;
        S.after_timeout = S.round_counted = 0;
        S.timeouts = S.retx_rounds = S.retx_datagrams = S.retx_bytes = 0;
        S.dg_up = S.dg_down = S.b_up = S.b_down = S.app_records = S.app_bytes = 0;
        S.t0 = now_ns();
        utc_now(S.start_utc, sizeof S.start_utc);
        session(ctx, &o);
        sessions++;
    }
    printf("#end_server,%u\n", sessions);
    wolfSSL_CTX_free(ctx);
    wolfSSL_Cleanup();
    return 0;
}
