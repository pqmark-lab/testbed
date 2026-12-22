/*
 * trng_suite.c - R1: the chip's own random generator, measured through bench_trng.h (the extension plan, item 1).
 *
 * Built in the RNG image (make RNG=1; main_board.c BENCH_RNG). Each measured operation is one bench_measure() call
 * and one E1-format CSV row, so cycles, stack and the PPK2 trigger work as for the crypto operations:
 *   lib "trng", impl = the configuration's name (bench_trng_info()->config), alg = the source ("stm32_rng", ...);
 *   op  rng_24 / rng_32 / rng_64 / rng_1024: one bench_trng_read() of that many bytes, the generator running;
 *       rng_startup: bench_trng_enable() and bench_trng_poll() until the first word, from a disabled generator
 *       (after reset for the first sample, then after bench_trng_disable(); after an idle state when asked).
 * A row whose call returned an error has status "error" (never "ok"); its flags and the vendor code go on a "#trng_ev"
 * line right after it. The configuration goes on one "#trng_info" line before the rows, the flag counts on one
 * "#trng_flags" line after them. The generator's output is not printed here (the quality stream is another image).
 *
 * The harness's seeded randombytes() is untouched: nothing here feeds a crypto library.
 */
#include <string.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_trng.h"
#include "trng_suite.h"
#include "slip.h"

static uint8_t buf[1024];

#if defined(BENCH_BOARD_HZ)
#define TRNG_TICKS_PER_MS (BENCH_BOARD_HZ / 1000u)
#else
#define TRNG_TICKS_PER_MS 1000000u /* the host build's counter counts nanoseconds */
#endif

/* make RNG_ROW_GAP_MS=N (the decision of 2026-11-28): after each start-up sample's lines a pause of N
 * ms, from when the UART is idle (bench_platform_write returns when its bytes have left the transmitter). It is
 * outside every measured window: it follows the row's output, which follows bench_measure. */
static void row_gap(void)
{
#if defined(BENCH_RNG_ROW_GAP_MS) && BENCH_RNG_ROW_GAP_MS
    const uint64_t t0 = bench_counter_now(), lim = (uint64_t)BENCH_RNG_ROW_GAP_MS * TRNG_TICKS_PER_MS;
    while (bench_counter_now() - t0 < lim) {
    }
#endif
}

/* Line building without stdio, as bench.c does: the images link no newlib formatted-output code. */
typedef struct {
    char *b;
    size_t n, cap;
} line_t;

static void ls(line_t *l, const char *s)
{
    while (*s != '\0' && l->n + 1u < l->cap) {
        l->b[l->n++] = *s++;
    }
    l->b[l->n] = '\0';
}

/* A text field of a comma-separated line: a comma inside it is written as ';', so the line keeps its field count
 * (the L552's driver field "RM0438 Rev 8, chapter 28" split #trng_info into one field more, 2026-11-18). */
static void lf(line_t *l, const char *s)
{
    while (*s != '\0' && l->n + 1u < l->cap) {
        l->b[l->n++] = (*s == ',') ? ';' : *s;
        s++;
    }
    l->b[l->n] = '\0';
}

static void lu(line_t *l, uint64_t v)
{
    char d[21];
    unsigned k = 0;
    do {
        d[k++] = (char)('0' + (unsigned)(v % 10u));
        v /= 10u;
    } while (v != 0u);
    while (k > 0u && l->n + 1u < l->cap) {
        l->b[l->n++] = d[--k];
    }
    l->b[l->n] = '\0';
}

static void li(line_t *l, int32_t v)
{
    if (v < 0) {
        ls(l, "-");
        lu(l, (uint64_t)(-(int64_t)v));
    } else {
        lu(l, (uint64_t)v);
    }
}

static void lx(line_t *l, uint32_t v, unsigned digits)
{
    static const char hex[] = "0123456789abcdef";
    ls(l, "0x");
    while (digits-- > 0u && l->n + 1u < l->cap) {
        l->b[l->n++] = hex[(v >> (4u * digits)) & 0xFu];
    }
    l->b[l->n] = '\0';
}

typedef struct {
    size_t len;
    int rc;
    bench_trng_status_t st;
} read_ctx_t;

static int op_read(void *p)
{
    read_ctx_t *c = (read_ctx_t *)p;
    c->rc = bench_trng_read(buf, c->len, &c->st);
    return c->rc;
}

typedef struct {
    int rc;
    uint32_t polls;           /* polls until the first word */
    uint64_t t_enable_ret;    /* counter at enable's return */
    uint64_t t_key_setup;     /* counter at the poll that set the key (0: none) */
    uint32_t flags;           /* all flags seen during the start-up */
    int32_t vendor_code;
} start_ctx_t;

#ifndef TRNG_STARTUP_POLL_LIMIT
#define TRNG_STARTUP_POLL_LIMIT 100000000u  /* a bound, not a timing: a generator that never answers is an error row */
#endif

static int op_startup(void *p)
{
    start_ctx_t *c = (start_ctx_t *)p;
    bench_trng_status_t st;
    uint8_t w[4];
    c->rc = bench_trng_enable(&st);
    c->flags |= st.flags;
    c->t_enable_ret = bench_counter_now();
    if (c->rc != BENCH_TRNG_OK) {
        c->vendor_code = st.vendor_code;
        return c->rc;
    }
    for (c->polls = 0; c->polls < TRNG_STARTUP_POLL_LIMIT; c->polls++) {
        c->rc = bench_trng_poll(w, &st);
        c->flags |= st.flags;
        if ((st.flags & BENCH_TRNG_F_KEY_SETUP) != 0u && c->t_key_setup == 0u) {
            c->t_key_setup = bench_counter_now();
        }
        if (c->rc == BENCH_TRNG_OK) {
            return 0;
        }
        if (c->rc != BENCH_TRNG_ERR_NOT_READY) {
            c->vendor_code = st.vendor_code;
            return c->rc;
        }
    }
    c->rc = BENCH_TRNG_ERR_TIMEOUT;
    return c->rc;
}

/* Per-run counts of each flag (one per bit of bench_trng_status_t.flags) and of recoveries. */
static uint32_t flag_count[8];

static void count_flags(uint32_t f)
{
    for (unsigned b = 0; b < 8u; b++) {
        if (f & (1u << b)) {
            flag_count[b]++;
        }
    }
}

/* The generator's description, on one line before any row or stream line: which source, driver, output kind,
 * configuration and clocks produced what follows. */
/* The driver's read-back, once per run (bench_trng.h bench_trng_readback): after the first successful enable. */
__attribute__((weak)) const char *bench_trng_readback(void) { return 0; }
static int readback_printed;

static void emit_readback(void)
{
    if (readback_printed) {
        return;
    }
    readback_printed = 1;
    const char *rb = bench_trng_readback();
    if (rb == 0) {
        return;
    }
    char line[256];
    line_t l = {line, 0u, sizeof line};
    ls(&l, "#trng_readback,");
    lf(&l, rb);
    l.b[l.n] = '\0';
    {
        uint16_t crc = slip_crc16((const uint8_t *)line, l.n);
        ls(&l, ",");
        lx(&l, crc, 4u);
    }
    bench_emit_line(line);
}

static void emit_info(void)
{
    const bench_trng_info_t *in = bench_trng_info();
    char line[512];
    line_t l = {line, 0u, sizeof line};
    ls(&l, "#trng_info,"); lf(&l, in->source); ls(&l, ","); lf(&l, in->driver); ls(&l, ",");
    li(&l, (int32_t)in->output); ls(&l, ","); lf(&l, in->config); ls(&l, ","); lu(&l, in->rng_clk_hz); ls(&l, ",");
    lf(&l, in->rng_clk_source); ls(&l, ","); lf(&l, in->health_tests); ls(&l, ","); lf(&l, in->startup_clock);
    ls(&l, ","); lu(&l, in->word_bytes);
    bench_emit_line(line);
}

static void emit_ev(const char *op, uint32_t iter, int rc, uint32_t flags, int32_t vendor, uint32_t extra)
{
    char line[128];
    line_t l = {line, 0u, sizeof line};
    ls(&l, "#trng_ev,"); ls(&l, op); ls(&l, ","); lu(&l, iter); ls(&l, ","); li(&l, rc); ls(&l, ",");
    lx(&l, flags, 2u); ls(&l, ","); lx(&l, (uint32_t)vendor, 8u); ls(&l, ","); lu(&l, extra);
    bench_emit_line(line);
}

/* After an error: the documented recovery (counted in its flags), so the next row starts from a working generator. */
static void recover_after(const char *op, uint32_t iter)
{
    bench_trng_status_t st;
    int rc = bench_trng_recover(&st);
    count_flags(st.flags);
    emit_ev("recover", iter, rc, st.flags, st.vendor_code, 0u);
    (void)op;
    (void)rc;
}

/* The configuration's name as a CSV field: bench.c refuses a field with a comma (fields are identifiers, never
 * quoted), so a comma is written as ';', as in #trng_info. */

static const char *config_field(void)
{
    static char field[160];
    const char *s = bench_trng_info()->config;
    size_t n = 0;
    for (; s[n] != '\0' && n + 1u < sizeof field; n++) {
        field[n] = (s[n] == ',' || s[n] == '"') ? ';' : s[n];
    }
    field[n] = '\0';
    return field;
}

/* bench_emit, and a row that cannot be printed is a failure the run reports (#trng_ev,emit; counted not ok), never
 * a silent gap: it returns 1 when the row was refused. */
static unsigned emit_row(const bench_result_t *r)
{
    if (bench_emit(r) < 0) {
        emit_ev("emit", (uint32_t)r->iter, -1, 0u, 0, 0u);
        return 1u;
    }
    return 0u;
}

static void base_row(bench_result_t *r, const char *op, uint32_t iter, size_t bytes)
{
    const bench_trng_info_t *in = bench_trng_info();
    memset(r, 0, sizeof *r);
    r->lib = "trng";
    r->lib_commit = "";
    r->impl = config_field();
    (void)in;
    r->alg = in->source;
    r->op = op;
    r->iter = iter;
    r->msg_bytes = bytes;  /* the bytes requested, in the column E1 uses for a message length */
}

/* Which operations raise the PPK2 trigger (make RNG_TRIGGER_OPS, default all): the campaign row's energy_ops,
 * each measured at >= 100 us on that board and clock (orchestrator/campaign.py R1_OP_MIN_US). */
#if defined(BENCH_RNG_TRIG_all)
#define TRIG_ALL 1
#else
#define TRIG_ALL 0
#endif
#if defined(BENCH_RNG_TRIG_rng_startup)
#define TRIG_STARTUP 1
#else
#define TRIG_STARTUP 0
#endif
#if defined(BENCH_RNG_TRIG_rng_24)
#define TRIG_24 1
#else
#define TRIG_24 0
#endif
#if defined(BENCH_RNG_TRIG_rng_32)
#define TRIG_32 1
#else
#define TRIG_32 0
#endif
#if defined(BENCH_RNG_TRIG_rng_64)
#define TRIG_64 1
#else
#define TRIG_64 0
#endif
#if defined(BENCH_RNG_TRIG_rng_1024)
#define TRIG_1024 1
#else
#define TRIG_1024 0
#endif

static int trig_read(size_t len)
{
    return TRIG_ALL || (len == 24u && TRIG_24) || (len == 32u && TRIG_32) || (len == 64u && TRIG_64)
           || (len == 1024u && TRIG_1024);
}

static unsigned run_reads(const char *op, size_t len, uint32_t iterations)
{
    unsigned bad = 0;
    bench_set_trigger(trig_read(len));
    for (uint32_t i = 0; i < iterations; i++) {
        bench_result_t r;
        read_ctx_t c = {len, 0, {0u, 0, 0u}};
        base_row(&r, op, i, len);
        bench_measure(op_read, &c, &r);
        count_flags(c.st.flags);
        if (c.rc != BENCH_TRNG_OK) {
            r.status = "error";
        }
        bad += emit_row(&r);
        if (c.rc != BENCH_TRNG_OK || c.st.flags != 0u) {
            emit_ev(op, i, c.rc, c.st.flags, c.st.vendor_code, c.st.wait_polls);
        }
        if (c.rc != BENCH_TRNG_OK) {
            bad++;
            recover_after(op, i);
        }
    }
    return bad;
}

static unsigned run_startup(uint32_t samples, int idle_state, uint32_t idle_ticks)
{
    unsigned bad = 0;
    for (uint32_t i = 0; i < samples; i++) {
        bench_result_t r;
        start_ctx_t c;
        memset(&c, 0, sizeof c);
        /* the reset series' first sample is from reset: the generator was never enabled, and disable would touch its
         * registers with their clock still gated (L552: RCC AHB2ENR RNGEN = 0) */
        if (!(i == 0u && idle_state == 0)) {
            bench_trng_disable();
        }
        if (idle_state != 0) {
            int irc = bench_trng_idle((bench_trng_idle_t)idle_state, idle_ticks);
            if (irc != BENCH_TRNG_OK) {
                /* a state the board does not have: one row "not_expressible" ("not expressible on this board",
                 * 2026-11-17), not a failure; any other failure: one row "error". Either way the
                 * series stops. */
                int ne = irc == BENCH_TRNG_ERR_NOT_EXPRESSIBLE;
                base_row(&r, "rng_startup", i, 4u);
                r.status = ne ? "not_expressible" : "error";
                r.rc = irc;
                bad += emit_row(&r);
                emit_ev("idle", i, irc, 0u, 0, (uint32_t)idle_state);
                return bad + (ne ? 0u : 1u);
            }
            /* the HSI48 restart the platform did before returning (Stop states): reported by itself, outside
             * rng_startup (the project, 23:56Z, (b)) */
            if (bench_platform_idle_hsi48_cycles() != 0u) {
                char line[96];
                line_t l = {line, 0u, sizeof line};
                ls(&l, "#trng_hsi48,"); lu(&l, i); ls(&l, ","); lu(&l, bench_platform_idle_hsi48_cycles());
                bench_emit_line(line);
            }
        }
        base_row(&r, "rng_startup", i, 4u);
        bench_set_trigger(TRIG_ALL || TRIG_STARTUP);
        bench_measure(op_startup, &c, &r);
        count_flags(c.flags);
        if (c.rc != BENCH_TRNG_OK) {
            r.status = "error";
            bad++;
        }
        bad += emit_row(&r);
        if (c.rc == BENCH_TRNG_OK) {
            emit_readback();  /* after the row: outside the measured window */
        }
        /* extra: polls; and, where the generator sets a key on its first word, the cycles from enable's
         * return to that poll, so start-up splits into first start-up, key setup and second start-up */
        emit_ev("rng_startup", i, c.rc, c.flags, c.vendor_code, c.polls);
        if (c.t_key_setup != 0u) {
            char line[96];
            line_t l = {line, 0u, sizeof line};
            ls(&l, "#trng_keysetup,"); lu(&l, i); ls(&l, ","); lu(&l, c.t_key_setup - c.t_enable_ret);
            bench_emit_line(line);
        }
        if (c.rc != BENCH_TRNG_OK) {
            recover_after("rng_startup", i);
        }
        row_gap();
    }
    return bad;
}

unsigned trng_suite_run(const trng_suite_cfg_t *cfg)
{
    char line[512];
    unsigned bad = 0;
    memset(flag_count, 0, sizeof flag_count);
    readback_printed = 0;
    emit_info();

    /* rng_startup first, from the reset state, so its first sample is "after reset" */
    bad += run_startup(cfg->startup_samples, 0, 0u);
    if (cfg->idle_state != 0) {
        bad += run_startup(cfg->startup_samples, cfg->idle_state, cfg->idle_ticks);
    }
    /* reads, with the generator running; the start-up series left it enabled, and enable on an enabled generator is
     * not defined by bench_trng.h, so disable first */
    bench_trng_disable();
    {
        bench_trng_status_t st;
        if (bench_trng_enable(&st) != BENCH_TRNG_OK) {
            emit_ev("enable", 0u, -1, st.flags, st.vendor_code, 0u);
            return bad + 1u;
        }
        emit_readback();
    }
    /* rng_24: one 192-bit result of the RP2350's generator, timed on every board so the per-result distributions
     * (median, 95th / 99th percentile, maximum, N) compare across boards (the decision of 2026-11-18) */
    bad += run_reads("rng_24", 24u, cfg->iterations);
    bad += run_reads("rng_32", 32u, cfg->iterations);
    bad += run_reads("rng_64", 64u, cfg->iterations);
    bad += run_reads("rng_1024", 1024u, cfg->iterations);
    bench_trng_disable();

    {
        line_t l = {line, 0u, sizeof line};
        ls(&l, "#trng_flags");
        for (unsigned k = 0; k < 8u; k++) {
            ls(&l, ","); lu(&l, flag_count[k]);
        }
        bench_emit_line(line);
    }
    return bad;
}

/* ---- the quality stream (make RNG=1 RNG_STREAM_BYTES=N; the extension plan item 1: 12.5 MB per generator for
 * NIST SP 800-22, the first 1,000,000 bytes also for SP 800-90B) ----
 * The generator's output, as read, on lines "#trng_s,<seq>,<hex>,<crc16>" of TRNG_STREAM_LINE bytes each (hex text: every
 * consumer on the host reads lines; orchestrator/rng_stream.py turns them back into the binary file and refuses a gap
 * in <seq>). An error is reported on a #trng_ev line, recovered, and the line's bytes are read again from the
 * recovered generator: the stream never contains bytes read across an error, and the error is counted. */
#ifndef TRNG_STREAM_LINE
#define TRNG_STREAM_LINE 192u  /* 384 hex characters: a line stays well under BENCH_CSV_MAX (512) */
#endif

#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
/* make RNG_ACK=1: the acknowledged block transport (orchestrator/rng_ack.py has the protocol). Each block is read from
 * the generator once into buf, sent as "#trng_b,<seq>,<hex>,<crc16>", and the same buffer resent until the host
 * answers "A<seq>\n", at most TRNG_ACK_MAX_SENDS times; then the stream aborts (flag in #trng_ack) rather than hang.
 * A resend repeats the stored bytes of a block; the generator is read once per block. */
#define TRNG_ACK_MAX_SENDS 16u
/* BENCH_UART_BAUD: bench_platform.h (one default; options.tsv BAUD) */
#define TRNG_ACK_TICKS_PER_MS TRNG_TICKS_PER_MS
static uint32_t ack_hist[TRNG_ACK_MAX_SENDS], ack_resends, ack_max_sends;
static unsigned ack_aborted;

/* The design's timeout: 3 x the frame's time on the line plus 50 ms for the host's turnaround. */
static uint32_t ack_timeout_ms(size_t chars)
{
    return (uint32_t)((3u * 10u * 1000u * (uint64_t)chars) / BENCH_UART_BAUD) + 50u;
}

/* 1 when "A<seq>\n" arrives within ms; other acknowledgements (a late one for an earlier block) are ignored. */
static int ack_wait(uint32_t seq, uint32_t ms)
{
    char a[16];
    size_t an = 0;
    const uint64_t t0 = bench_counter_now(), lim = (uint64_t)ms * TRNG_ACK_TICKS_PER_MS;
    while (bench_counter_now() - t0 < lim) {
        uint8_t c;
        if (bench_platform_read(&c, 1u) != 1u) {
            continue;
        }
        if (c == '\n') {
            if (an > 1u && a[0] == 'A') {
                uint32_t v = 0;
                size_t k = 1;
                while (k < an && a[k] >= '0' && a[k] <= '9') {
                    v = v * 10u + (uint32_t)(a[k] - '0');
                    k++;
                }
                if (k == an && v == seq) {
                    return 1;
                }
            }
            an = 0;
        } else if (an < sizeof a) {
            a[an++] = (char)c;
        } else {
            an = 0;  /* not an acknowledgement */
        }
    }
    return 0;
}

/* Send one or two lines until "A<seq>" comes back; 1 when it did, 0 when the sends ran out (the stream aborts). */
static int ack_send(const char *line, const char *line2, uint32_t seq)
{
    const uint32_t ms = ack_timeout_ms(strlen(line) + 1u + (line2 != 0 ? strlen(line2) + 1u : 0u));
    for (uint32_t s = 1; s <= TRNG_ACK_MAX_SENDS; s++) {
        bench_emit_line(line);
        if (line2 != 0) {
            bench_emit_line(line2);
        }
        if (ack_wait(seq, ms)) {
            ack_hist[s - 1u]++;
            ack_resends += s - 1u;
            ack_max_sends = s > ack_max_sends ? s : ack_max_sends;
            return 1;
        }
    }
    ack_hist[TRNG_ACK_MAX_SENDS - 1u]++;
    ack_resends += TRNG_ACK_MAX_SENDS - 1u;
    ack_max_sends = TRNG_ACK_MAX_SENDS;
    ack_aborted = 1u;
    return 0;
}
#endif

unsigned trng_stream_run(uint32_t bytes)
{
    static const char hex[] = "0123456789abcdef";
    char line[BENCH_CSV_MAX];
    unsigned errors = 0;
    bench_trng_status_t st;
    memset(flag_count, 0, sizeof flag_count);
    readback_printed = 0;
    emit_info();
    if (bench_trng_enable(&st) != BENCH_TRNG_OK) {
        emit_ev("enable", 0u, -1, st.flags, st.vendor_code, 0u);
        return 1u;
    }
    emit_readback();
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
    memset(ack_hist, 0, sizeof ack_hist);
    ack_resends = ack_max_sends = 0u;
    ack_aborted = 0u;
    uint32_t blocks = 0;
#endif
    for (uint32_t seq = 0, done = 0; done < bytes; seq++) {
        uint32_t n = bytes - done < TRNG_STREAM_LINE ? bytes - done : TRNG_STREAM_LINE;
        int rc = bench_trng_read(buf, n, &st);
        count_flags(st.flags);
        if (rc != BENCH_TRNG_OK) {
            errors++;
            emit_ev("stream", seq, rc, st.flags, st.vendor_code, done);
            recover_after("stream", seq);
            seq--;  /* the same line again, from the recovered generator */
            continue;
        }
        line_t l = {line, 0u, sizeof line};
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
        ls(&l, "#trng_b,");
#else
        ls(&l, "#trng_s,");
#endif
        lu(&l, seq);
        ls(&l, ",");
        for (uint32_t k = 0; k < n && l.n + 3u < l.cap; k++) {
            l.b[l.n++] = hex[buf[k] >> 4];
            l.b[l.n++] = hex[buf[k] & 0xFu];
        }
        l.b[l.n] = '\0';
        /* the line's CRC-16 (SLIP's CCITT-FALSE) over everything before it, "#trng_s,<seq>,<hex>": the host refuses a
         * line whose characters were lost or replaced in transit (the decision of 2026-11-18) */
        {
            uint16_t crc = slip_crc16((const uint8_t *)line, l.n);
            ls(&l, ",");
            lx(&l, crc, 4u);
        }
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
        if (!ack_send(line, 0, seq)) {
            break;  /* not acknowledged in TRNG_ACK_MAX_SENDS sends: the stream aborts (#trng_ack says so) */
        }
        blocks++;
#else
        bench_emit_line(line);
#endif
        done += n;
    }
    bench_trng_disable();
    {
        line_t l = {line, 0u, sizeof line};
        ls(&l, "#trng_stream_end,"); lu(&l, bytes); ls(&l, ","); lu(&l, errors);
        for (unsigned k = 0; k < 8u; k++) {
            ls(&l, ","); lu(&l, flag_count[k]);
        }
#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK
        /* the transport's summary, with its CRC, sent with the end line until the host acknowledges A<blocks> */
        char sum[BENCH_CSV_MAX];
        line_t m = {sum, 0u, sizeof sum};
        ls(&m, "#trng_ack,"); lu(&m, blocks); ls(&m, ","); lu(&m, ack_resends); ls(&m, ","); lu(&m, ack_max_sends);
        ls(&m, ","); lu(&m, ack_aborted); ls(&m, ","); lu(&m, TRNG_STREAM_LINE); ls(&m, ",");
        lu(&m, ack_timeout_ms(2u * TRNG_STREAM_LINE + 20u)); ls(&m, ","); lu(&m, TRNG_ACK_MAX_SENDS);
        for (unsigned k = 0; k < TRNG_ACK_MAX_SENDS; k++) {
            ls(&m, ","); lu(&m, ack_hist[k]);
        }
        m.b[m.n] = '\0';
        {
            uint16_t crc = slip_crc16((const uint8_t *)sum, m.n);
            ls(&m, ",");
            lx(&m, crc, 4u);
        }
        (void)ack_send(line, sum, blocks);
        if (ack_aborted) {
            errors++;
        }
#else
        bench_emit_line(line);
#endif
    }
    return errors;
}

/* ---- one start-up sample from reset (make RNG=1 RNG_RESET=1; the decision of 2026-11-18) ----
 * The host boots the board N times (scripts/e1_harness.sh rng with RNG_RESETS=N: the image programmed once, then
 * reset through the debugger without reprogramming); each boot measures one rng_startup from the generator's reset
 * state with the supply already on, and prints it with the info line. "After reset" is reported apart from "after
 * disable" and "after idle", never merged with them. */
unsigned trng_reset_sample_run(void)
{
    trng_suite_cfg_t one = {1u, 1u, 0, 0u};
    readback_printed = 0;
    emit_info();
    return run_startup(one.startup_samples, 0, 0u);
}
