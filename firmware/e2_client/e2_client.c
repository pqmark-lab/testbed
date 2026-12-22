/*
 * e2_client.c - the E2 DTLS 1.3 client trial; see e2_client.h.
 *
 * Measurement, as in the harness (bench.h): bench_measure() paints the
 * stack, raises the trigger, reads the cycle counter, runs the whole trial
 * (context setup, handshake, one 64-byte record and its echo, close, free),
 * reads the counter, lowers the trigger and scans the paint. Inside the
 * trial, timestamps come from the same counter: handshake start (before
 * the key share is generated) and end (wolfSSL_connect() returns), the first and last datagram of each flight in
 * the I/O callbacks, and the end of the echo.
 *
 * Flights: a flight is a run of datagrams in one direction; a change of
 * direction starts the next one. Flights after wolfSSL_connect() returns
 * belong to the application phase (the server's ACK of the client Finished
 * lands there). A retransmitted flight, sent after a receive timeout, stays
 * in the flight it repeats; its datagrams are also counted in retx_*.
 *
 * Application phase (stage 9): one 64-byte record, sent again up to
 * E2_APP_RETRIES times, every cfg->rto_ms, until its echo arrives or
 * cfg->app_timeout_ms has passed since the first copy. The deadline and the
 * retry times bound every wait inside the read loop: io_recv() returns
 * WANT_READ (not a DTLS timeout, so wolfSSL's timer is not advanced) when
 * the next of them comes before wolfSSL's own retransmission timeout. The
 * row reports hs_result, app_result and app_retries apart from result.
 *
 * Records: each datagram is walked record by record (RFC 9147 §4: the
 * 13-byte DTLSPlaintext header, or the unified header of a DTLSCiphertext
 * with the S and L bits; no connection ID is negotiated). Each handshake
 * fragment travels in a record of its own, so records during the handshake
 * count the fragments; encrypted ACK records are included.
 */
#include "e2_client.h"

#include <string.h>

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/ssl.h>
#include <wolfssl/wolfio.h>
#include <wolfssl/version.h>
#include <wolfssl/internal.h> /* ssl->dtls13WaitKeyUpdateAck: whether our key update is still unacknowledged (E3) */

#include "bench.h"
#include "bench_platform.h"
#include "bench_rng.h"
#include "e2_alloc.h"

#include "link_iface.h"

#ifndef E2_COUNTER_HZ
#error "E2_COUNTER_HZ: the cycle counter's frequency (set by the Makefile)"
#endif
#ifndef E2_MAX_FLIGHTS
#define E2_MAX_FLIGHTS 96u
#endif
#ifndef E2_APP_RETRIES
#define E2_APP_RETRIES 3u
#endif
#if defined(E4_SCHEME_NAME) && !defined(E4_SELFTEST)
#define E4_DELIVERY 1
#include "e4_verify.h"
#else
#define E4_DELIVERY 0
#endif
#ifndef E4_RESUME
#define E4_RESUME 0
#endif
#if E4_RESUME
#define E4_RESUME_SESSIONS 4u /* the first session and up to three resumptions (a trial spans two passes) */
#endif
#ifndef E2_MAX_EVENTS
#define E2_MAX_EVENTS 16u /* session events per trial (E3): echoes, the key update, the end */
#endif

/* ---- time ---------------------------------------------------------------- */

uint32_t e2_now_ms(void)
{
    return (uint32_t)(bench_counter_now() / ((uint64_t)E2_COUNTER_HZ / 1000u));
}

/* wolfSSL USER_TICKS hooks (user_settings.h). */
word32 LowResTimer(void);
word32 LowResTimer(void)
{
    return (word32)(bench_counter_now() / (uint64_t)E2_COUNTER_HZ);
}

word32 TimeNowInMilliseconds(void);
word32 TimeNowInMilliseconds(void)
{
    return (word32)e2_now_ms();
}

#if E2_THROTTLE
/* TIME_OVERRIDES (user_settings.h, THROTTLE=on): ASN time from the same
 * counter, seconds from a fixed epoch (2026-01-01T00:00:00Z), so a trial's
 * clock does not depend on when it runs. Certificate dates are not checked
 * (NO_ASN_TIME_CHECK); the value only has to exist. */
#ifndef E2_TIME_EPOCH
#define E2_TIME_EPOCH 1767225600u
#endif
time_t e2_time(time_t *t)
{
    time_t now = (time_t)(E2_TIME_EPOCH + bench_counter_now() / (uint64_t)E2_COUNTER_HZ);
    if (t != NULL) {
        *t = now;
    }
    return now;
}

struct tm *e2_gmtime(const time_t *t, struct tm *tmp)
{
    return gmtime_r(t, tmp);
}
#endif

int e2_throttle(void)
{
    return E2_THROTTLE;
}

/* CUSTOM_RAND_GENERATE_SEED (user_settings.h): the harness's seeded stream.
 * NOT A CRYPTOGRAPHIC SEED; test handshakes only. */
int e2_seed(unsigned char *out, unsigned int sz)
{
    return randombytes(out, sz);
}

unsigned e2_retrans_rn(void)
{
    return (unsigned)DTLS13_RETRANS_RN_SIZE;
}

const char *e2_wolfssl_version(void)
{
    return LIBWOLFSSL_VERSION_STRING;
}

/* ---- trial state ----------------------------------------------------------- */

enum { DIR_UP = 0, DIR_DOWN = 1 };

typedef struct {
    uint8_t dir;
    uint8_t app;          /* 0 handshake, 1 application phase */
    uint32_t datagrams, bytes, records;
    uint64_t t_first, t_last;
} flight_t;

typedef struct {
    const e2_cell_t *cell;
    const e2_cfg_t *cfg;
    unsigned trial;

    flight_t fl[E2_MAX_FLIGHTS];
    unsigned n_fl;
    uint32_t fl_overflow;  /* datagrams that found no free flight slot */
    int app_phase;
    int after_timeout;     /* a receive timed out; the next sends are retransmissions */
    int round_counted;

    uint64_t t0, t_hs_start, t_hs_end, t_app_end;
#if E4_DELIVERY
    /* E4 (stage 17): the delivery and the verification; counts for the #e4mark line */
    uint64_t t_dl_start, t_dl_end, t_vf_start, t_vf_end;
    const char *e4_result;    /* valid, invalid, error, timeout, none */
    uint32_t e4_chunks, e4_dups, e4_acks, e4_image_bytes, e4_sig_bytes, e4_chunk;
    /* the delivery's state, kept across sessions (E4_RESUME): next chunk wanted, image bytes so far, the header's
     * chunk count and signature size (0: no header yet), begun (e4_begin() and t_dl_start done) */
    uint32_t e4_next, e4_img, e4_nchunks, e4_sigexp;
    int e4_begun;
#if E4_RESUME
    /* per session of the trial (0: the first; #e4pass): handshake start and end, end of its delivery (cycles), the
     * chunk it started from and the next chunk wanted at its end, how it ended */
    unsigned e4_sessions;
    uint64_t e4_s_hs_start[E4_RESUME_SESSIONS], e4_s_hs_end[E4_RESUME_SESSIONS], e4_s_end[E4_RESUME_SESSIONS];
    uint32_t e4_s_from[E4_RESUME_SESSIONS], e4_s_to[E4_RESUME_SESSIONS];
    const char *e4_s_result[E4_RESUME_SESSIONS];
#endif
#endif
    uint32_t hs_end_ms;      /* e2_now_ms() at t_hs_end: the session's time origin (E3) */
    int idle;                /* io_recv(): waiting for the next session event, not for a record in flight */
    int ku_wait;             /* io_recv(): waiting for our key update's ACK; return once it is processed */
    struct {
        const char *kind;    /* echo, key_update, end */
        unsigned seq;
        uint64_t t_start, t_end;
        const char *result;  /* ok, timeout, fail, mismatch */
        uint32_t retries;
    } ev[E2_MAX_EVENTS];
    unsigned n_ev;
    uint32_t sess_unexpected; /* application bytes the server sent unasked during the session */
    uint32_t timeouts, retx_rounds, retx_datagrams, retx_bytes;
    uint32_t read_until_ms;  /* app phase: io_recv() returns WANT_READ at this time (0: unbounded) */
    uint32_t app_retries;
    const char *result;
    const char *hs_result;   /* ok, hs_fail, setup_fail */
    const char *app_result;  /* ok, timeout, fail, mismatch; none if not reached */
    int err;
} trial_t;

static trial_t T;

static uint32_t count_records(const uint8_t *p, size_t n)
{
    uint32_t records = 0;
    size_t i = 0;
    while (i < n) {
        uint8_t b = p[i];
        size_t len;
        records++;
        if ((b & 0xE0u) == 0x20u) {
            /* Unified header: 001CSLEE. */
            size_t hdr = 1u + ((b & 0x08u) ? 2u : 1u);
            if (b & 0x10u) {
                return records; /* connection ID: never negotiated here */
            }
            if (b & 0x04u) {
                if (i + hdr + 2u > n) {
                    return records;
                }
                len = ((size_t)p[i + hdr] << 8) | p[i + hdr + 1u];
                hdr += 2u;
            } else {
                len = n - i - hdr; /* last record of the datagram */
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
    uint64_t now = bench_counter_now();
    flight_t *f;
    if (T.n_fl == 0 || T.fl[T.n_fl - 1u].dir != dir || T.fl[T.n_fl - 1u].app != (uint8_t)T.app_phase) {
        if (T.n_fl == E2_MAX_FLIGHTS) {
            T.fl_overflow++;
            return;
        }
        f = &T.fl[T.n_fl++];
        memset(f, 0, sizeof *f);
        f->dir = dir;
        f->app = (uint8_t)T.app_phase;
        f->t_first = now;
    }
    f = &T.fl[T.n_fl - 1u];
    f->datagrams++;
    f->bytes += (uint32_t)n;
    f->records += count_records(buf, n);
    f->t_last = now;
}

/* ---- I/O callbacks: link_iface.h only --------------------------------------- */

static int io_send(WOLFSSL *ssl, char *buf, int sz, void *ctx)
{
    (void)ssl;
    (void)ctx;
    if (sz <= 0) {
        return 0;
    }
    if (link_send((const uint8_t *)buf, (size_t)sz) != 0) {
        return WOLFSSL_CBIO_ERR_GENERAL;
    }
    if (T.after_timeout) {
        if (!T.round_counted) {
            T.retx_rounds++;
            T.round_counted = 1;
        }
        T.retx_datagrams++;
        T.retx_bytes += (uint32_t)sz;
    }
    trace(DIR_UP, (const uint8_t *)buf, (size_t)sz);
    return sz;
}

static int io_recv(WOLFSSL *ssl, char *buf, int sz, void *ctx)
{
    uint32_t timeout_ms = (uint32_t)wolfSSL_dtls_get_current_timeout(ssl) * 1000u;
    uint32_t start = e2_now_ms();
    int bounded = 0;
    (void)ctx;
    if (wolfSSL_dtls13_use_quick_timeout(ssl)) {
        timeout_ms /= 4u;
    }
    if (T.ku_wait && !ssl->dtls13WaitKeyUpdateAck) {
        /* the ACK is in: hand control back (wolfSSL_read would otherwise retry its read until the deadline) */
        return WOLFSSL_CBIO_ERR_WANT_READ;
    }
    if (T.read_until_ms != 0u) {
        int32_t left = (int32_t)(T.read_until_ms - start);
        if (left <= 0) {
            return WOLFSSL_CBIO_ERR_WANT_READ;
        }
        if ((uint32_t)left < timeout_ms ||
            (T.idle && ssl->dtls13Rtx.rtxRecords == NULL && ssl->dtls13Rtx.seenRecords == NULL &&
             !ssl->dtls13Rtx.sendAcks)) {
            /* idle (E3): nothing of ours awaits an ACK and no ACK is owed; wait up to the next session event, which
             * is not a DTLS timeout (no retransmission is due, the timeout counters stay as they are). With
             * something pending, the DTLS timeout applies, so ACKs and retransmissions go out as usual. */
            timeout_ms = (uint32_t)left;
            bounded = 1;
        }
    }
    for (;;) {
        uint32_t spent = e2_now_ms() - start;
        int n;
        if (spent >= timeout_ms) {
            break;
        }
        n = link_recv((uint8_t *)buf, (size_t)sz, timeout_ms - spent);
        if (n > 0) {
            T.after_timeout = 0;
            trace(DIR_DOWN, (const uint8_t *)buf, (size_t)n);
            return n;
        }
        if (n == 0) {
            break;
        }
        if (n != LINK_ERR_TOO_BIG) {
            return WOLFSSL_CBIO_ERR_GENERAL;
        }
        /* too big: dropped and counted by the link, like a lost datagram */
    }
    if (bounded) {
        return WOLFSSL_CBIO_ERR_WANT_READ; /* the app retry or deadline, not a DTLS timeout */
    }
    T.timeouts++;
    T.after_timeout = 1;
    T.round_counted = 0;
    return WOLFSSL_CBIO_ERR_TIMEOUT;
}

/* PSK, cell (e): the fixed test PSK of wolfSSL's example server
 * (wolfssl/test.h, my_psk_server_tls13_cb): identity "Client_identity",
 * 32 bytes repeating 0x01 0x23 ... 0xef. TEST ONLY. */
static unsigned int psk_cb(WOLFSSL *ssl, const char *hint, char *identity, unsigned int id_max_len,
                           unsigned char *key, unsigned int key_max_len, const char **ciphersuite)
{
    static const char id[] = "Client_identity";
    unsigned i;
    (void)ssl;
    (void)hint;
    if (id_max_len < sizeof id || key_max_len < 32u) {
        return 0;
    }
    memcpy(identity, id, sizeof id);
    for (i = 0; i < 32u; i++) {
        key[i] = (unsigned char)(0x01u + 0x22u * (i % 8u));
    }
    *ciphersuite = "TLS13-AES256-GCM-SHA384";
    return 32u;
}

/* ---- one trial ---------------------------------------------------------------- */

static int fail(const char *result, int err)
{
    T.result = result;
    T.err = err;
    return 1;
}

static int app_fail(const char *result, const char *app_result, int err)
{
    T.app_result = app_result;
    return fail(result, err);
}

/* One application record echoed: write E2_APP_BYTES random bytes, read them back, resending the record every rto_ms
 * up to E2_APP_RETRIES times (DTLS does not resend application data) until app_timeout_ms after the first copy.
 * Returns 0 echoed, 1 a write or read error (*err: wolfSSL's), 2 timeout (*err: bytes received), 3 mismatch. */
static int echo_record(WOLFSSL *ssl, uint32_t *retries, int *err)
{
    uint8_t msg[E2_APP_BYTES], echo[E2_APP_BYTES];
    size_t got = 0;
    uint32_t deadline, next_retry;

    randombytes(msg, sizeof msg);
    if (wolfSSL_write(ssl, msg, (int)sizeof msg) != (int)sizeof msg) {
        *err = wolfSSL_get_error(ssl, 0);
        return 1;
    }
    deadline = e2_now_ms() + T.cfg->app_timeout_ms;
    next_retry = e2_now_ms() + T.cfg->rto_ms;
    while (got < sizeof echo) {
        uint32_t now = e2_now_ms();
        int n;
        if ((int32_t)(now - deadline) >= 0) {
            break;
        }
        if (*retries < E2_APP_RETRIES && (int32_t)(now - next_retry) >= 0) {
            /* the record or its echo is lost: DTLS does not resend application data */
            if (wolfSSL_write(ssl, msg, (int)sizeof msg) != (int)sizeof msg) {
                *err = wolfSSL_get_error(ssl, 0);
                return 1;
            }
            (*retries)++;
            next_retry += T.cfg->rto_ms;
            continue;
        }
        T.read_until_ms = (*retries < E2_APP_RETRIES && (int32_t)(next_retry - deadline) < 0) ? next_retry : deadline;
        if (T.read_until_ms == 0u) {
            T.read_until_ms = 1u; /* 0 means unbounded */
        }
        n = wolfSSL_read(ssl, echo + got, (int)(sizeof echo - got));
        T.read_until_ms = 0u;
        if (n > 0) {
            got += (size_t)n;
            continue;
        }
        n = wolfSSL_get_error(ssl, n);
        if (n != WOLFSSL_ERROR_WANT_READ && n != WC_NO_ERR_TRACE(WOLFSSL_CBIO_ERR_TIMEOUT)) {
            *err = n;
            return 1;
        }
    }
    if (got != sizeof echo) {
        *err = (int)got;
        return 2;
    }
    *err = 0;
    return memcmp(msg, echo, sizeof msg) == 0 ? 0 : 3;
}

/* Read (and process: ACKs, the peer's key update) until `until_ms`, or while `while_ku` our key update is
 * unacknowledged. Application data the server sends unasked is counted and dropped. Returns 0, or -1 on a
 * wolfSSL error (*err). */
static int pump(WOLFSSL *ssl, uint32_t until_ms, int while_ku, int *err)
{
    uint8_t junk[E2_APP_BYTES];
    for (;;) {
        int n;
        if ((int32_t)(e2_now_ms() - until_ms) >= 0 || (while_ku && !ssl->dtls13WaitKeyUpdateAck)) {
            return 0;
        }
        T.idle = !while_ku;
        T.ku_wait = while_ku;
        T.read_until_ms = until_ms == 0u ? 1u : until_ms;
        n = wolfSSL_read(ssl, junk, (int)sizeof junk);
        T.read_until_ms = 0u;
        T.idle = 0;
        T.ku_wait = 0;
        if (n > 0) {
            T.sess_unexpected += (uint32_t)n;
            continue;
        }
        n = wolfSSL_get_error(ssl, n);
        if (n != WOLFSSL_ERROR_WANT_READ && n != WC_NO_ERR_TRACE(WOLFSSL_CBIO_ERR_TIMEOUT)) {
            *err = n;
            return -1;
        }
    }
}

static const char *const echo_results[] = {"ok", "fail", "timeout", "mismatch"};

/* The E3 session phase (cfg->session_ms != 0), after the first echo: idle until each event, the events in time
 * order (a key update before an echo due at the same time), each recorded in T.ev for the #smark lines. Returns 0,
 * or -1 when an event failed (T.err, and the event's result say how). */
static int session(WOLFSSL *ssl)
{
    const e2_cfg_t *c = T.cfg;
    uint32_t next_echo = c->echo_ms, seq = 0;
    int ku_done = (c->ku_ms == 0u || c->ku_ms >= c->session_ms);
    int err = 0;
    for (;;) {
        uint32_t at = c->session_ms;
        int kind = 0; /* 0 end, 1 echo, 2 key update */
        if (!ku_done && c->ku_ms <= at) {
            at = c->ku_ms;
            kind = 2;
        }
        if (c->echo_ms != 0u && next_echo < c->session_ms && next_echo < at) {
            at = next_echo;
            kind = 1;
        }
        if (pump(ssl, T.hs_end_ms + at, 0, &err) != 0) {
            T.err = err;
            return -1;
        }
        if (T.n_ev >= E2_MAX_EVENTS) {
            T.err = -2;
            return -1;
        }
        T.ev[T.n_ev].t_start = bench_counter_now();
        T.ev[T.n_ev].result = "ok";
        if (kind == 0) {
            T.ev[T.n_ev].kind = "end";
            T.ev[T.n_ev].t_end = T.ev[T.n_ev].t_start;
            T.n_ev++;
            return 0;
        }
        if (kind == 1) {
            int rc = echo_record(ssl, &T.ev[T.n_ev].retries, &err);
            T.ev[T.n_ev].kind = "echo";
            T.ev[T.n_ev].seq = ++seq;
            T.ev[T.n_ev].t_end = bench_counter_now();
            T.ev[T.n_ev].result = echo_results[rc];
            T.n_ev++;
            next_echo += c->echo_ms;
            if (rc != 0) {
                T.err = err;
                return -1;
            }
            continue;
        }
        /* RFC 9147 section 5.8: KeyUpdate (update_requested), then wait for its ACK, retransmitting it on the
         * DTLS timeout (wolfSSL does that in wolfSSL_read), up to app_timeout_ms. */
        T.ev[T.n_ev].kind = "key_update";
        ku_done = 1;
        {
            int ret = wolfSSL_update_keys(ssl);
            if (ret != WOLFSSL_SUCCESS && ret != WOLFSSL_ERROR_WANT_WRITE) {
                T.ev[T.n_ev].t_end = bench_counter_now();
                T.ev[T.n_ev].result = "fail";
                T.n_ev++;
                T.err = ret;
                return -1;
            }
        }
        if (pump(ssl, e2_now_ms() + c->app_timeout_ms, 1, &err) != 0) {
            T.ev[T.n_ev].t_end = bench_counter_now();
            T.ev[T.n_ev].result = "fail";
            T.n_ev++;
            T.err = err;
            return -1;
        }
        T.ev[T.n_ev].t_end = bench_counter_now();
        if (ssl->dtls13WaitKeyUpdateAck) {
            T.ev[T.n_ev].result = "timeout";
            T.n_ev++;
            T.err = 0;
            return -1;
        }
        T.n_ev++;
    }
}


#if E4_DELIVERY
/* ---- E4: firmware-signature delivery (stage 17, 2026-11-02) ------------------------------------------------------
 * Application records inside the established DTLS session, stop-and-wait with an acknowledgement per chunk (DTLS
 * does not retransmit application data; the ground resends a chunk whose ack it does not get):
 *   client  E4R <u16 chunk size>                                   the request (resent every rto_ms until the header)
 *   ground  E4H <u32 image bytes> <u16 sig bytes> <u16 chunk> <u16 chunks>
 *   ground  E4C <u16 seq> <data>     chunk seq of image || signature, seq 0 .. chunks-1, in order
 *   client  E4A <u16 seq>            the ack of chunk seq (0xFFFF: of the header); a repeated chunk is re-acked
 * The image goes to e4_update() as it arrives; after the last chunk e4_finish() verifies it against the signature. */
#ifndef E4_SIG_MAX
#define E4_SIG_MAX 7856u
#endif
static uint8_t e4_sig[E4_SIG_MAX];

static int e4_write(WOLFSSL *ssl, const uint8_t *b, size_t n)
{
    return wolfSSL_write(ssl, b, (int)n) == (int)n ? 0 : -1;
}

static int e4_ack(WOLFSSL *ssl, uint16_t seq)
{
    uint8_t a[5] = {'E', '4', 'A', (uint8_t)(seq >> 8), (uint8_t)seq};
    T.e4_acks++;
    return e4_write(ssl, a, sizeof a);
}

/* Returns 0 (verified or rejected: T.e4_result says which), -1 on a link or protocol failure (T.e4_result). */
static int e4_deliver(WOLFSSL *ssl, int *err)
{
    static uint8_t rec[2048];
    uint32_t chunk = T.cfg->mtu > 128u ? T.cfg->mtu - 64u - 5u : 64u; /* MTU less DTLS overhead, margin, our header */
    /* the delivery so far: all zero at a trial's first session; E4_RESUME: what an earlier session of the trial got */
    uint32_t img = T.e4_img, sig_bytes = T.e4_sigexp, chunks = T.e4_nchunks, next = T.e4_next, deadline, next_req;
    /* E4R <chunk>; resuming (E4_RESUME, next > 0): E4R <chunk> <first chunk wanted> */
    uint8_t req[7] = {'E', '4', 'R', (uint8_t)(chunk >> 8), (uint8_t)chunk, (uint8_t)(next >> 8), (uint8_t)next};
    size_t req_len = next != 0u ? 7u : 5u;
    int have_hdr = 0;

    T.e4_result = "timeout";
    T.e4_chunk = chunk;
    if (!T.e4_begun) {
        if (e4_begin() != 0) {
            T.e4_result = "error";
            return -1;
        }
        T.t_dl_start = bench_counter_now();
        T.e4_begun = 1;
    }
    if (e4_write(ssl, req, req_len) != 0) {
        *err = wolfSSL_get_error(ssl, 0);
        T.e4_result = "error";
        return -1;
    }
    next_req = e2_now_ms() + T.cfg->rto_ms;
    deadline = e2_now_ms() + T.cfg->app_timeout_ms;
    while (!have_hdr || next < chunks) {
        int n;
        uint32_t now = e2_now_ms();
        if ((int32_t)(now - deadline) >= 0) {
            return -1; /* no progress for app_timeout_ms */
        }
        if (!have_hdr && (int32_t)(now - next_req) >= 0) {
            if (e4_write(ssl, req, req_len) != 0) { /* the request or the header was lost */
                *err = wolfSSL_get_error(ssl, 0);
                T.e4_result = "error";
                return -1;
            }
            next_req += T.cfg->rto_ms;
        }
        T.read_until_ms = have_hdr ? deadline : next_req;
        /* waiting for the ground's next chunk is idle (io_recv): no DTLS timeout fires while nothing of ours awaits
         * an ACK, so wolfSSL's timer does not double towards its failure on a lossy link (e4_main_g2, 1st attempt) */
        T.idle = 1;
        n = wolfSSL_read(ssl, rec, (int)sizeof rec);
        T.idle = 0;
        T.read_until_ms = 0u;
        if (n <= 0) {
            n = wolfSSL_get_error(ssl, n);
            if (n != WOLFSSL_ERROR_WANT_READ && n != WC_NO_ERR_TRACE(WOLFSSL_CBIO_ERR_TIMEOUT)) {
                *err = n;
                T.e4_result = "error";
                return -1;
            }
            continue;
        }
        if (n >= 13 && rec[0] == 'E' && rec[1] == '4' && rec[2] == 'H') {
            uint32_t ilen = ((uint32_t)rec[3] << 24) | ((uint32_t)rec[4] << 16) | ((uint32_t)rec[5] << 8) | rec[6];
            uint32_t hs = ((uint32_t)rec[7] << 8) | rec[8], hc = ((uint32_t)rec[11] << 8) | rec[12];
            if (ilen != E4_IMAGE_BYTES || hs > E4_SIG_MAX || (((uint32_t)rec[9] << 8) | rec[10]) != chunk ||
                (chunks != 0u && (hc != chunks || hs != sig_bytes))) { /* a resumed delivery: the same image */
                T.e4_result = "error";
                return -1;
            }
            sig_bytes = T.e4_sigexp = hs;
            chunks = T.e4_nchunks = hc;
            have_hdr = 1;
            if (e4_ack(ssl, 0xFFFFu) != 0) {
                return -1;
            }
            deadline = e2_now_ms() + T.cfg->app_timeout_ms;
            continue;
        }
        if (n >= 5 && rec[0] == 'E' && rec[1] == '4' && rec[2] == 'C' && have_hdr) {
            uint32_t seq = ((uint32_t)rec[3] << 8) | rec[4], len = (uint32_t)n - 5u;
            if (seq < next) { /* our ack was lost: ack again */
                T.e4_dups++;
                if (e4_ack(ssl, (uint16_t)seq) != 0) {
                    return -1;
                }
                continue;
            }
            if (seq != next) {
                continue; /* stop-and-wait: never ahead */
            }
            {   /* bytes [seq*chunk, seq*chunk+len) of image || signature */
                uint32_t off = seq * chunk, k = 0;
                if (off < E4_IMAGE_BYTES) {
                    k = len < E4_IMAGE_BYTES - off ? len : E4_IMAGE_BYTES - off;
                    if (e4_update(rec + 5, k) != 0) {
                        T.e4_result = "error";
                        return -1;
                    }
                    img += k;
                }
                if (len > k) {
                    uint32_t so = off + k - E4_IMAGE_BYTES;
                    if (so + (len - k) > sig_bytes) {
                        T.e4_result = "error";
                        return -1;
                    }
                    memcpy(e4_sig + so, rec + 5 + k, len - k);
                    T.e4_sig_bytes += len - k;
                }
            }
            T.e4_chunks++;
            next++;
            T.e4_next = next;
            T.e4_img = img;
            if (e4_ack(ssl, (uint16_t)seq) != 0) {
                return -1;
            }
            deadline = e2_now_ms() + T.cfg->app_timeout_ms;
        }
    }
    T.t_dl_end = bench_counter_now();
    T.e4_image_bytes = img;
    T.t_vf_start = bench_counter_now();
    {
        int v = e4_finish(e4_sig, T.e4_sig_bytes);
        T.t_vf_end = bench_counter_now();
        T.e4_result = v == 1 ? "valid" : v == 0 ? "invalid" : "error";
        return v < 0 ? -1 : 0;
    }
}
#endif

#if E4_RESUME
/* A new session for a resumed delivery (the link was lost: the pass ended), with the first session's settings. The
 * handshake's flights count as application-phase flights; the trial's handshake fields stay the first session's.
 * Returns the session, or NULL (*e: wolfSSL's error, or -1 at setup). */
static WOLFSSL *e4_new_session(WOLFSSL_CTX *ctx, int group, int *e)
{
    WOLFSSL *ssl = wolfSSL_new(ctx);
    unsigned k = T.e4_sessions;
    int ret;
    T.e4_s_hs_start[k] = bench_counter_now();
    T.e4_s_from[k] = T.e4_next;
    if (ssl == NULL || wolfSSL_dtls_set_mtu(ssl, (unsigned short)T.cfg->mtu) != WOLFSSL_SUCCESS ||
        wolfSSL_set_groups(ssl, &group, 1) != WOLFSSL_SUCCESS ||
        wolfSSL_UseKeyShare(ssl, (word16)group) != WOLFSSL_SUCCESS ||
        wolfSSL_dtls_set_timeout_init(ssl, (int)(T.cfg->rto_ms / 1000u)) != WOLFSSL_SUCCESS) {
        if (ssl != NULL) {
            wolfSSL_free(ssl);
        }
        *e = -1;
        return NULL;
    }
    ret = wolfSSL_connect(ssl);
    T.e4_s_hs_end[k] = bench_counter_now();
    if (ret != WOLFSSL_SUCCESS) {
        *e = wolfSSL_get_error(ssl, ret);
        wolfSSL_free(ssl);
        return NULL;
    }
    return ssl;
}
#endif

static int trial_body(void *unused)
{
    WOLFSSL_CTX *ctx;
    WOLFSSL *ssl;
    int group = T.cell->group;
    int ret, err = 0;
    (void)unused;

    T.t0 = bench_counter_now();
    ctx = wolfSSL_CTX_new(wolfDTLSv1_3_client_method());
    if (ctx == NULL) {
        return fail("setup_fail", 0);
    }






    wolfSSL_CTX_SetIORecv(ctx, io_recv);
    wolfSSL_CTX_SetIOSend(ctx, io_send);
    if (wolfSSL_CTX_set_cipher_list(ctx, "TLS13-AES256-GCM-SHA384") != WOLFSSL_SUCCESS) {
        wolfSSL_CTX_free(ctx);
        return fail("setup_fail", 1);
    }
    if (T.cell->ca != NULL) {
        if (wolfSSL_CTX_load_verify_buffer(ctx, T.cell->ca, (long)T.cell->ca_len, WOLFSSL_FILETYPE_ASN1) !=
            WOLFSSL_SUCCESS) {
            wolfSSL_CTX_free(ctx);
            return fail("setup_fail", 2);
        }
        wolfSSL_CTX_set_verify(ctx, WOLFSSL_VERIFY_PEER, NULL);
    } else {
        wolfSSL_CTX_set_psk_client_tls13_callback(ctx, psk_cb);
        wolfSSL_CTX_set_verify(ctx, WOLFSSL_VERIFY_NONE, NULL);
    }

    ssl = wolfSSL_new(ctx);
    if (ssl == NULL) {
        wolfSSL_CTX_free(ctx);
        return fail("setup_fail", 3);
    }
    /* The handshake clock starts here, before wolfSSL_UseKeyShare(), which
     * generates the client's key share at once: otherwise cells whose CH1
     * carries the share would leave its generation outside handshake_ms,
     * while cell (e), whose CH1 goes out with an empty share (it would not
     * fit one datagram), generates it inside wolfSSL_connect(). */
    T.t_hs_start = bench_counter_now();
    /* Offer exactly one group, with its key share, so the server never
     * needs a HelloRetryRequest for the group (one for the cookie may
     * still come: the example server sends one by default). */
    if (wolfSSL_dtls_set_mtu(ssl, (unsigned short)T.cfg->mtu) != WOLFSSL_SUCCESS ||
        wolfSSL_set_groups(ssl, &group, 1) != WOLFSSL_SUCCESS ||
        wolfSSL_UseKeyShare(ssl, (word16)group) != WOLFSSL_SUCCESS ||
        wolfSSL_dtls_set_timeout_init(ssl, (int)(T.cfg->rto_ms / 1000u)) != WOLFSSL_SUCCESS) {
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        return fail("setup_fail", 4);
    }

    ret = wolfSSL_connect(ssl);
    T.t_hs_end = bench_counter_now();
    T.hs_end_ms = e2_now_ms();
    T.app_phase = 1;
    if (ret != WOLFSSL_SUCCESS) {
        int e = wolfSSL_get_error(ssl, ret);
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        T.hs_result = "hs_fail";
        return fail("hs_fail", e);
    }
    T.hs_result = "ok";

    T.t_app_end = 0;
#if E4_DELIVERY
    /* E4: the delivery and the verification take the echo's place */
#if E4_RESUME
    T.e4_s_hs_start[0] = T.t_hs_start;
    T.e4_s_hs_end[0] = T.t_hs_end;
    T.e4_s_from[0] = 0u;
    for (;;) {
        int rc = e4_deliver(ssl, &err), e = 0;
        unsigned k = T.e4_sessions;
        T.e4_s_end[k] = bench_counter_now();
        T.e4_s_to[k] = T.e4_next;
        T.e4_s_result[k] = T.e4_result;
        T.e4_sessions = k + 1u;
        if (rc == 0 || strcmp(T.e4_result, "timeout") != 0 || T.e4_sessions >= E4_RESUME_SESSIONS) {
            if (rc == 0) {
                break;
            }
            T.t_app_end = bench_counter_now();
            wolfSSL_free(ssl);
            wolfSSL_CTX_free(ctx);
            return app_fail("e4_fail", T.e4_result, err);
        }
        /* the link was lost (no progress for the app timeout: the pass ended): resume in a new session */
        wolfSSL_free(ssl); /* no close_notify: nothing would carry it */
        ssl = e4_new_session(ctx, group, &e);
        if (ssl == NULL) {
            k = T.e4_sessions;
            T.e4_s_end[k] = T.e4_s_hs_end[k];
            T.e4_s_to[k] = T.e4_next;
            T.e4_s_result[k] = "hs_fail";
            T.e4_sessions = k + 1u;
            T.t_app_end = bench_counter_now();
            wolfSSL_CTX_free(ctx);
            return app_fail("e4_fail", "timeout", e);
        }
    }
#else
    if (e4_deliver(ssl, &err) != 0) {
        T.t_app_end = bench_counter_now();
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        return app_fail("e4_fail", T.e4_result, err);
    }
#endif
    T.t_app_end = bench_counter_now();
    T.app_result = T.e4_result; /* valid, or invalid for the run's corrupted trial */
    (void)wolfSSL_shutdown(ssl);
    wolfSSL_free(ssl);
    wolfSSL_CTX_free(ctx);
    T.result = "ok";
    return 0;
#endif
    switch (echo_record(ssl, &T.app_retries, &err)) {
    case 0:
        break;
    case 1:
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        return app_fail("app_fail", "fail", err);
    case 2:
        T.t_app_end = bench_counter_now();
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        return app_fail("app_timeout", "timeout", err);
    default:
        T.t_app_end = bench_counter_now();
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        return app_fail("echo_mismatch", "mismatch", 0);
    }
    T.t_app_end = bench_counter_now();
    T.app_result = "ok";
    if (T.cfg->session_ms != 0u && session(ssl) != 0) {
        wolfSSL_free(ssl);
        wolfSSL_CTX_free(ctx);
        T.result = "session_fail";
        return -1;
    }
    (void)wolfSSL_shutdown(ssl); /* close_notify; the peer's is not awaited */
    wolfSSL_free(ssl);
    wolfSSL_CTX_free(ctx);
    T.result = "ok";
    return 0;
}

/* ---- output (no printf on the board: 64-bit values) --------------------------- */

typedef struct {
    char buf[BENCH_CSV_MAX];
    size_t len;
} line_t;

static void put_s(line_t *l, const char *s)
{
    while (*s != '\0' && l->len + 1u < sizeof l->buf) {
        l->buf[l->len++] = *s++;
    }
    l->buf[l->len] = '\0';
}

static void put_u(line_t *l, uint64_t v)
{
    char d[21];
    size_t k = 0;
    do {
        d[k++] = (char)('0' + (int)(v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (k > 0 && l->len + 1u < sizeof l->buf) {
        l->buf[l->len++] = d[--k];
    }
    l->buf[l->len] = '\0';
}

static void put_i(line_t *l, int v)
{
    if (v < 0) {
        put_s(l, "-");
        put_u(l, (uint64_t)(-(int64_t)v));
    } else {
        put_u(l, (uint64_t)v);
    }
}

static void put_c(line_t *l)
{
    put_s(l, ",");
}

static const char raw_header[] =
    "e2_raw_schema,board,fw,lib,lib_commit,cell,kex,auth,mtu,seed,trial,counter,result,err,"
    "total,handshake,app,flights,bytes_up,bytes_down,datagrams_up,datagrams_down,records_up,records_down,"
    "app_bytes_up,app_bytes_down,timeouts,retx_rounds,retx_datagrams,retx_bytes,rx_dropped,rx_overruns,"
    "flight_overflow,peak_stack,stack_saturated,peak_heap,heap_allocs,heap_failures,"
    "hs_result,app_result,app_retries,rx_crc_dropped";

static const char flight_header[] =
    "#flight_header,trial,idx,phase,dir,datagrams,bytes,records,t_first,t_last";

#ifndef E2_LIB_COMMIT
#define E2_LIB_COMMIT "unknown"
#endif

static void emit_trial(const bench_result_t *r, const link_stats_t *ls0, const link_stats_t *ls1,
                       const e2_alloc_stats_t *as)
{
    line_t l;
    unsigned i;
    uint32_t hs_fl = 0, up = 0, down = 0, dg_up = 0, dg_down = 0, rec_up = 0, rec_down = 0;
    uint32_t app_up = 0, app_down = 0;

    for (i = 0; i < T.n_fl; i++) {
        const flight_t *f = &T.fl[i];
        l.len = 0;
        put_s(&l, "#flight,");
        put_u(&l, T.trial);
        put_c(&l);
        put_u(&l, i);
        put_s(&l, f->app ? ",app," : ",hs,");
        put_s(&l, f->dir == DIR_UP ? "up," : "down,");
        put_u(&l, f->datagrams);
        put_c(&l);
        put_u(&l, f->bytes);
        put_c(&l);
        put_u(&l, f->records);
        put_c(&l);
        put_u(&l, f->t_first - T.t_hs_start);
        put_c(&l);
        put_u(&l, f->t_last - T.t_hs_start);
        bench_emit_line(l.buf);
        if (f->app) {
            if (f->dir == DIR_UP) {
                app_up += f->bytes;
            } else {
                app_down += f->bytes;
            }
            continue;
        }
        hs_fl++;
        if (f->dir == DIR_UP) {
            up += f->bytes;
            dg_up += f->datagrams;
            rec_up += f->records;
        } else {
            down += f->bytes;
            dg_down += f->datagrams;
            rec_down += f->records;
        }
    }

    l.len = 0;
    put_u(&l, E2_RAW_SCHEMA);
    put_c(&l);
    put_s(&l, bench_platform_board());
    put_c(&l);
    put_s(&l, BENCH_FW_COMMIT);
    put_s(&l, ",wolfssl,");
    put_s(&l, E2_LIB_COMMIT);
    put_c(&l);
    {
        char id[2] = {T.cell->id, '\0'};
        put_s(&l, id);
    }
    put_c(&l);
    put_s(&l, T.cell->kex);
    put_c(&l);
    put_s(&l, T.cell->auth);
    put_c(&l);
    put_u(&l, T.cfg->mtu);
    put_c(&l);
    put_u(&l, T.cfg->seed + T.trial);
    put_c(&l);
    put_u(&l, T.trial);
    put_c(&l);
    put_s(&l, bench_counter_name());
    put_c(&l);
    put_s(&l, (T.result[0] == 'o' && r->stack_saturated) ? "stack_saturated" : T.result);
    put_c(&l);
    put_i(&l, T.err);
    put_c(&l);
    put_u(&l, r->elapsed);
    put_c(&l);
    put_u(&l, T.t_hs_end >= T.t_hs_start ? T.t_hs_end - T.t_hs_start : 0u);
    put_c(&l);
    put_u(&l, T.t_app_end >= T.t_hs_end ? T.t_app_end - T.t_hs_end : 0u);
    put_c(&l);
    put_u(&l, hs_fl);
    put_c(&l);
    put_u(&l, up);
    put_c(&l);
    put_u(&l, down);
    put_c(&l);
    put_u(&l, dg_up);
    put_c(&l);
    put_u(&l, dg_down);
    put_c(&l);
    put_u(&l, rec_up);
    put_c(&l);
    put_u(&l, rec_down);
    put_c(&l);
    put_u(&l, app_up);
    put_c(&l);
    put_u(&l, app_down);
    put_c(&l);
    put_u(&l, T.timeouts);
    put_c(&l);
    put_u(&l, T.retx_rounds);
    put_c(&l);
    put_u(&l, T.retx_datagrams);
    put_c(&l);
    put_u(&l, T.retx_bytes);
    put_c(&l);
    put_u(&l, ls1->rx_dropped - ls0->rx_dropped);
    put_c(&l);
    put_u(&l, ls1->rx_overruns - ls0->rx_overruns);
    put_c(&l);
    put_u(&l, T.fl_overflow);
    put_c(&l);
    put_u(&l, r->stack_bytes);
    put_c(&l);
    put_u(&l, (uint64_t)(r->stack_saturated != 0));
    put_c(&l);
    put_u(&l, as->peak);
    put_c(&l);
    put_u(&l, as->allocs);
    put_c(&l);
    put_u(&l, as->failures);
    put_c(&l);
    put_s(&l, T.hs_result);
    put_c(&l);
    put_s(&l, T.app_result);
    put_c(&l);
    put_u(&l, T.app_retries);
    put_c(&l);
    put_u(&l, ls1->rx_crc_dropped - ls0->rx_crc_dropped);
    bench_emit_line(l.buf);
}

/* The trial's marks in counter cycles from T.t0 (the start of trial_body, right after
 * bench_measure raised the trigger), 0 for a mark not reached:
 *   #tmark,<trial>,<handshake start>,<handshake end>,<echo end>
 * orchestrator/e2_capture.py writes them to e2_marks.csv; orchestrator/e2_energy.py cuts
 * the handshake out of the trial's PPK2 pulse with them. Printed after the row, outside
 * the measured trial. */
static void emit_marks(unsigned trial)
{
    line_t l;
    const uint64_t m[3] = {T.t_hs_start, T.t_hs_end, T.t_app_end};
    unsigned i;
    l.len = 0;
    put_s(&l, "#tmark,");
    put_u(&l, trial);
    for (i = 0; i < 3; i++) {
        put_c(&l);
        put_u(&l, m[i] > T.t0 ? m[i] - T.t0 : 0u);
    }
    bench_emit_line(l.buf);
#if E4_DELIVERY
    {   /* E4: #e4mark,<trial>,<scheme>,<delivery start>,<delivery end>,<verify start>,<verify end>,<result>,
         *     <chunks>,<repeated chunks>,<acks sent>,<image bytes>,<signature bytes>,<chunk size>; marks in cycles from
         *     T.t0 as #tmark's (0: not reached) */
        const uint64_t m4[4] = {T.t_dl_start, T.t_dl_end, T.t_vf_start, T.t_vf_end};
        const uint32_t c4[6] = {T.e4_chunks, T.e4_dups, T.e4_acks, T.e4_image_bytes, T.e4_sig_bytes, T.e4_chunk};
        l.len = 0;
        put_s(&l, "#e4mark,");
        put_u(&l, trial);
        put_c(&l);
        put_s(&l, E4_SCHEME_NAME);
        for (i = 0; i < 4; i++) {
            put_c(&l);
            put_u(&l, m4[i] > T.t0 ? m4[i] - T.t0 : 0u);
        }
        put_c(&l);
        put_s(&l, T.e4_result != NULL ? T.e4_result : "none");
        for (i = 0; i < 6; i++) {
            put_c(&l);
            put_u(&l, c4[i]);
        }
        bench_emit_line(l.buf);
    }
#if E4_RESUME
    {   /* E4 resume: #e4pass,<trial>,<session>,<hs start>,<hs end>,<end>,<from chunk>,<next chunk at end>,<result>;
         * marks in cycles from T.t0 as #tmark's; session 0 is the trial's first (its handshake is #tmark's) */
        unsigned k;
        for (k = 0; k < T.e4_sessions; k++) {
            const uint64_t ms[3] = {T.e4_s_hs_start[k], T.e4_s_hs_end[k], T.e4_s_end[k]};
            l.len = 0;
            put_s(&l, "#e4pass,");
            put_u(&l, trial);
            put_c(&l);
            put_u(&l, k);
            for (i = 0; i < 3; i++) {
                put_c(&l);
                put_u(&l, ms[i] > T.t0 ? ms[i] - T.t0 : 0u);
            }
            put_c(&l);
            put_u(&l, T.e4_s_from[k]);
            put_c(&l);
            put_u(&l, T.e4_s_to[k]);
            put_c(&l);
            put_s(&l, T.e4_s_result[k] != NULL ? T.e4_s_result[k] : "none");
            bench_emit_line(l.buf);
        }
    }
#endif
#endif
#if E2_IDLE_STOP1
    {   /* E3b: #stop1,<trial>,<stops>,<timer wakes>,<wfi>,<re-lock 16 MHz cycles sum>,<max>,<LSE ticks slept> */
        e2_stop1_stats_t s;
        e2_stop1_take_stats(&s);
        l.len = 0;
        put_s(&l, "#stop1,");
        put_u(&l, trial);
        put_c(&l);
        put_u(&l, s.stops);
        put_c(&l);
        put_u(&l, s.timer_wakes);
        put_c(&l);
        put_u(&l, s.wfi);
        put_c(&l);
        put_u(&l, s.relock_cycles_hsi);
        put_c(&l);
        put_u(&l, s.relock_cycles_hsi_max);
        put_c(&l);
        put_u(&l, s.slept_ticks);
        bench_emit_line(l.buf);
    }
#endif
    /* E3 session events (cfg->session_ms != 0), in the same cycles from T.t0:
     *   #smark,<trial>,<kind>,<seq>,<start>,<end>,<result>,<retries>,<unexpected bytes>
     * kind echo (seq 1, 2, ...; the first echo is #tmark's), key_update, end (start = end: the session's close). */
    for (i = 0; i < T.n_ev; i++) {
        l.len = 0;
        put_s(&l, "#smark,");
        put_u(&l, trial);
        put_c(&l);
        put_s(&l, T.ev[i].kind);
        put_c(&l);
        put_u(&l, T.ev[i].seq);
        put_c(&l);
        put_u(&l, T.ev[i].t_start > T.t0 ? T.ev[i].t_start - T.t0 : 0u);
        put_c(&l);
        put_u(&l, T.ev[i].t_end > T.t0 ? T.ev[i].t_end - T.t0 : 0u);
        put_c(&l);
        put_s(&l, T.ev[i].result);
        put_c(&l);
        put_u(&l, T.ev[i].retries);
        put_c(&l);
        put_u(&l, T.sess_unexpected);
        bench_emit_line(l.buf);
    }
}

/* ---- driver ------------------------------------------------------------------- */

int e2_init(void)
{
    if (e2_alloc_install() != 0) {
        return -1;
    }
    if (wolfSSL_Init() != WOLFSSL_SUCCESS) {
        return -1;
    }



    return 0;

}

unsigned e2_run(const e2_cell_t *cell, const e2_cfg_t *cfg)
{
    unsigned t, not_ok = 0;
    bench_emit_line(raw_header);
    bench_emit_line(flight_header);
    for (t = cfg->first_trial; t < cfg->trials; t++) {
        bench_result_t r;
        link_stats_t ls0, ls1;
        e2_alloc_stats_t as;
        uint32_t w0 = e2_now_ms();

        while (e2_now_ms() - w0 < cfg->gap_ms) {
            while (link_poll()) { /* drain stale datagrams (late retransmissions) */
                uint8_t junk[LINK_MTU_MAX];
                (void)link_recv(junk, sizeof junk, 0);
            }
            link_idle(); /* IDLE=wfi: sleep until the next byte or tick (E3) */
        }
        (void)link_mark('T', t); /* the emulator starts this trial's pass phase (emulator/trials.py) */
        memset(&T, 0, sizeof T);
        T.cell = cell;
        T.cfg = cfg;
        T.trial = t;
        T.result = "unknown";
        T.hs_result = "setup_fail"; /* until wolfSSL_connect() returns */
        T.app_result = "none";
        bench_rng_seed(cfg->seed + t);
        link_get_stats(&ls0);
        e2_alloc_reset_peak();
        memset(&r, 0, sizeof r);






#if E2_IDLE_STOP1
        {
            e2_stop1_stats_t gap;
            e2_stop1_take_stats(&gap); /* the inter-trial gap's sleeps: not this trial's */
        }
#endif
        bench_measure(trial_body, NULL, &r);
        link_get_stats(&ls1);
        e2_alloc_get_stats(&as);
        emit_trial(&r, &ls0, &ls1, &as);
        emit_marks(t);
        {   /* #temp,<trial>,<die temperature, 0.1 C>: after the trial, outside its pulse (2026-11-02, the decisions log) */
            line_t l;
            int32_t c10 = bench_platform_temp_c10();
            l.len = 0;
            put_s(&l, "#temp,");
            put_u(&l, t);
            put_c(&l);
            if (c10 < 0) {
                put_s(&l, "-");
                c10 = -c10;
            }
            put_u(&l, (uint64_t)c10);
            bench_emit_line(l.buf);
        }

















        if (T.result[0] != 'o' || r.stack_saturated) {
            not_ok++;
        }
    }
    (void)link_mark('E', cfg->trials);
    {
        line_t l;
        l.len = 0;
        put_s(&l, "#end,");
        put_u(&l, not_ok);
        bench_emit_line(l.buf);
    }
    return not_ok;
}
