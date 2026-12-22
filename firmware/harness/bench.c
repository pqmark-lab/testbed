/*
 * bench.c - cycle counter, stack high-water mark, trigger and CSV output.
 * See bench.h for what is measured and how accurately.
 */
#if !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 199309L /* clock_gettime on hosted builds; harmless elsewhere */
#endif

#include "bench.h"

#include <string.h>

#include "bench_platform.h"
#include "slip.h"

#if defined(__GNUC__)
#define BENCH_NOINLINE __attribute__((noinline))
#else
#define BENCH_NOINLINE
#endif

/* ------------------------------------------------------------------------ */
/* Cycle counter                                                             */
/* ------------------------------------------------------------------------ */

/* 32-bit counter extension, shared by every target with a 32-bit counter
 * and by the host simulation that tests it. */
uint64_t bench_cycext_update(bench_cycext_t *s, uint32_t raw)
{
    if (raw < s->last) {
        s->wraps++;
    }
    s->last = raw;
    return ((uint64_t)s->wraps << 32) | raw;
}

#if defined(BENCH_COUNTER_SIM)
/* Host unit tests only: a 32-bit counter the test sets by hand, run through
 * the same extension code as DWT->CYCCNT. Never used for measurements. */
volatile uint32_t bench_sim_cyccnt;
#define COUNTER32 1
#define COUNTER32_ENABLE() ((void)0)
#define COUNTER32_RAW() (bench_sim_cyccnt)
static uint32_t irq_save(void) { return 0; }
static void irq_restore(uint32_t m) { (void)m; }
static const char counter_name[] = "sim_cyccnt32";

#elif defined(__ARM_ARCH_7M__) || defined(__ARM_ARCH_7EM__) || defined(__ARM_ARCH_8M_MAIN__) || \
    defined(__ARM_ARCH_8_1M_MAIN__)
/* Cortex-M3/M4/M7/M33/M55: DWT cycle counter. Register addresses are
 * architectural (ARMv7-M / ARMv8-M), so no CMSIS headers are needed. The
 * Cortex-M7 lock register (DWT_LAR) is not unlocked: none of the testbed
 * boards is an M7. */
#define BENCH_DEMCR (*(volatile uint32_t *)0xE000EDFCu)
#define BENCH_DWT_CTRL (*(volatile uint32_t *)0xE0001000u)
#define BENCH_DWT_CYCCNT (*(volatile uint32_t *)0xE0001004u)
#define BENCH_DEMCR_TRCENA (1u << 24)
#define BENCH_DWT_CYCCNTENA (1u << 0)

#define COUNTER32 1
#define COUNTER32_ENABLE()                       \
    do {                                         \
        BENCH_DEMCR |= BENCH_DEMCR_TRCENA;       \
        BENCH_DWT_CYCCNT = 0;                    \
        BENCH_DWT_CTRL |= BENCH_DWT_CYCCNTENA;   \
    } while (0)
#define COUNTER32_RAW() (BENCH_DWT_CYCCNT)
/* The extension state is shared with the SysTick poll: mask interrupts
 * (PRIMASK) around each update, restoring the caller's mask. */
static uint32_t irq_save(void)
{
    uint32_t m;
    __asm__ volatile("mrs %0, primask\n\tcpsid i" : "=r"(m) : : "memory");
    return m;
}
static void irq_restore(uint32_t m)
{
    __asm__ volatile("msr primask, %0" : : "r"(m) : "memory");
}
static const char counter_name[] = "dwt_cyccnt";

#elif defined(__riscv)
/* RISC-V (RP2350 Hazard3 cores, machine mode): 64-bit mcycle. */
static void counter_init(void) {}
static uint64_t counter_read(void)
{
#if __riscv_xlen == 32
    uint32_t hi, lo, hi2;
    do {
        __asm__ volatile("csrr %0, mcycleh" : "=r"(hi));
        __asm__ volatile("csrr %0, mcycle" : "=r"(lo));
        __asm__ volatile("csrr %0, mcycleh" : "=r"(hi2));
    } while (hi != hi2);
    return ((uint64_t)hi << 32) | lo;
#else
    uint64_t c;
    __asm__ volatile("csrr %0, mcycle" : "=r"(c));
    return c;
#endif
}
static const char counter_name[] = "riscv_mcycle";

#elif defined(__STDC_HOSTED__) && __STDC_HOSTED__
/* Portable fallback for hosted builds. WSL2 exposes no perf counters, so
 * this reports wall-clock nanoseconds, not cycles. */
#include <time.h>
static void counter_init(void) {}
static uint64_t counter_read(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
}
static const char counter_name[] = "clock_monotonic_ns";

#else
#error "bench.c: no cycle counter for this target (Cortex-M0/M0+ have no DWT CYCCNT)"
#endif

#if defined(COUNTER32)
static bench_cycext_t cycext;

static void counter_init(void)
{
    uint32_t m;
    COUNTER32_ENABLE();
    m = irq_save();
    cycext.last = COUNTER32_RAW();
    cycext.wraps = 0;
    irq_restore(m);
}

static uint64_t counter_read(void)
{
    uint32_t m = irq_save();
    uint64_t v = bench_cycext_update(&cycext, COUNTER32_RAW());
    irq_restore(m);
    return v;
}

void bench_counter_poll(void)
{
    (void)counter_read();
}

/* Wraps of the 32-bit hardware counter between two extended readings. */
static uint32_t counter_wraps(uint64_t a, uint64_t b)
{
    return (uint32_t)((b >> 32) - (a >> 32));
}
#else
void bench_counter_poll(void) {}

static uint32_t counter_wraps(uint64_t a, uint64_t b)
{
    (void)a;
    (void)b;
    return 0; /* the counter is natively 64 bit */
}
#endif

void bench_init(void)
{
    counter_init();
}

const char *bench_counter_name(void)
{
    return counter_name;
}

uint64_t bench_counter_now(void)
{
    return counter_read();
}

/* ------------------------------------------------------------------------ */
/* Stack high-water mark                                                     */
/* ------------------------------------------------------------------------ */

#define STACK_WORDS (BENCH_STACK_PAINT_BYTES / 4u)
#define STACK_PATTERN 0xA5C3A5C3u

/* Paint a region of the stack just below the caller's frame and return its
 * lowest address. The measured operation, called next from the same frame,
 * runs over the same memory. Returned as an integer: the region is out of
 * scope by then and is only read through a volatile pointer. */
static BENCH_NOINLINE uintptr_t stack_paint(void)
{
    volatile uint32_t region[STACK_WORDS];
    size_t i;
    for (i = 0; i < STACK_WORDS; i++) {
        region[i] = STACK_PATTERN;
    }
    return (uintptr_t)&region[0];
}

/* Bytes used below the top of the painted region (the stack grows down). */
static uint32_t stack_scan(uintptr_t lo, int *saturated)
{
    const volatile uint32_t *p = (const volatile uint32_t *)lo;
    size_t untouched = 0;
    while (untouched < STACK_WORDS && p[untouched] == STACK_PATTERN) {
        untouched++;
    }
    *saturated = (untouched == 0);
    return (uint32_t)((STACK_WORDS - untouched) * 4u);
}

/* ------------------------------------------------------------------------ */
/* Measurement                                                               */
/* ------------------------------------------------------------------------ */

static int trigger_on = 1;

void bench_set_trigger(int on)
{
    trigger_on = on;
}

BENCH_NOINLINE void bench_measure(bench_op_fn fn, void *ctx, bench_result_t *r)
{
    uintptr_t lo;
    uint64_t t0, t1;
    int rc;
    const int trig = trigger_on;

    lo = stack_paint();
    if (trig) {
        bench_platform_trigger(1);
    }
    t0 = counter_read();
    rc = fn(ctx);
    t1 = counter_read();
    if (trig) {
        bench_platform_trigger(0);
    }

    r->stack_bytes = stack_scan(lo, &r->stack_saturated);
    r->elapsed = t1 - t0;
    r->counter_wraps = counter_wraps(t0, t1);
    r->rc = rc;
    r->status = (rc != 0) ? "fail" : (r->stack_saturated ? "stack_saturated" : "ok");
}

static BENCH_NOINLINE int op_empty(void *ctx)
{
    (void)ctx;
    return 0;
}

void bench_overhead(unsigned n, uint64_t *min, uint64_t *med, uint64_t *max)
{
    uint64_t v[BENCH_OVERHEAD_MAX];
    bench_result_t r;
    const int trig = trigger_on;
    unsigned i, j;

    if (n == 0u || n > BENCH_OVERHEAD_MAX) {
        n = BENCH_OVERHEAD_MAX;
    }
    trigger_on = 0;
    for (i = 0; i < n; i++) {
        bench_measure(op_empty, 0, &r);
        v[i] = r.elapsed;
    }
    trigger_on = trig;
    for (i = 1; i < n; i++) {  /* insertion sort: n is small */
        uint64_t x = v[i];
        for (j = i; j > 0 && v[j - 1] > x; j--) {
            v[j] = v[j - 1];
        }
        v[j] = x;
    }
    *min = v[0];
    *med = v[n / 2u];
    *max = v[n - 1u];
}

/* ------------------------------------------------------------------------ */
/* CSV                                                                       */
/* ------------------------------------------------------------------------ */

static const char header[] =
    "schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,"
    "stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status,energy_mj,v_supply,out_fnv64,crc";

const char *bench_csv_header(void)
{
    return header;
}

/* Minimal formatter: no printf, so no 64-bit printf support is needed on
 * newlib-nano. */
typedef struct {
    char *buf;
    size_t cap;
    size_t len;
    int bad;
} csv_t;

static void put_raw(csv_t *c, const char *s, size_t n)
{
    if (c->bad || c->len + n >= c->cap) {
        c->bad = 1;
        return;
    }
    memcpy(c->buf + c->len, s, n);
    c->len += n;
}

static void field_str(csv_t *c, const char *s)
{
    const char *p;
    if (c->len > 0) {
        put_raw(c, ",", 1);
    }
    if (s == NULL) {
        s = "";
    }
    for (p = s; *p; p++) {
        if (*p == ',' || *p == '"' || *p == '\n' || *p == '\r') {
            c->bad = 1; /* string fields are identifiers and must not need quoting */
            return;
        }
    }
    put_raw(c, s, (size_t)(p - s));
}

static void field_u64(csv_t *c, uint64_t v)
{
    char tmp[21];
    size_t i = sizeof tmp;
    tmp[--i] = '\0';
    do {
        tmp[--i] = (char)('0' + (v % 10u));
        v /= 10u;
    } while (v != 0);
    field_str(c, &tmp[i]);
}

static void field_int(csv_t *c, int v)
{
    if (v < 0) {
        char tmp[22];
        uint64_t mag = (uint64_t)(-(int64_t)v);
        size_t i = sizeof tmp;
        tmp[--i] = '\0';
        do {
            tmp[--i] = (char)('0' + (mag % 10u));
            mag /= 10u;
        } while (mag != 0);
        tmp[--i] = '-';
        field_str(c, &tmp[i]);
    } else {
        field_u64(c, (uint64_t)v);
    }
}

static void field_hex64(csv_t *c, uint64_t v)
{
    static const char digits[] = "0123456789abcdef";
    char tmp[17];
    int i;
    for (i = 15; i >= 0; i--) {
        tmp[i] = digits[v & 0xfu];
        v >>= 4;
    }
    tmp[16] = '\0';
    field_str(c, tmp);
}

int bench_format_csv(char *buf, size_t cap, const bench_result_t *r)
{
    csv_t c;
    c.buf = buf;
    c.cap = cap;
    c.len = 0;
    c.bad = (cap == 0);

    field_u64(&c, BENCH_CSV_SCHEMA);
    field_str(&c, bench_platform_board());
    field_str(&c, BENCH_FW_COMMIT);
    field_str(&c, r->lib);
    field_str(&c, r->lib_commit);
    field_str(&c, r->impl);
    field_str(&c, r->alg);
    field_u64(&c, r->security_level);
    field_str(&c, r->op);
    field_u64(&c, r->iter);
    field_u64(&c, r->seed);
    field_str(&c, counter_name);
    field_u64(&c, r->elapsed);
    field_u64(&c, r->counter_wraps);
    field_u64(&c, r->stack_bytes);
    field_u64(&c, r->pk_bytes);
    field_u64(&c, r->sk_bytes);
    field_u64(&c, r->ct_bytes);
    field_u64(&c, r->sig_bytes);
    field_u64(&c, r->msg_bytes);
    field_int(&c, r->rc);
    field_str(&c, r->status);
    /* energy_mj, v_supply: measured off the board (PPK2), filled in by
     * orchestrator/energy.py; always empty here. */
    field_str(&c, "");
    field_str(&c, "");
    if (r->out_fnv64 != 0) {
        field_hex64(&c, r->out_fnv64);
    } else {
        field_str(&c, "");
    }

    /* schema 5: the row's CRC-16 (SLIP's CCITT-FALSE, as on the R1 stream lines) over everything before this last
     * field, written ",0x<4 hex>"; the host refuses a row whose CRC does not match (orchestrator/rows.py) */
    if (!c.bad) {
        static const char digits[] = "0123456789abcdef";
        uint16_t crc = slip_crc16((const uint8_t *)c.buf, c.len);
        char tmp[8] = {',', '0', 'x', digits[(crc >> 12) & 0xfu], digits[(crc >> 8) & 0xfu], digits[(crc >> 4) & 0xfu],
                       digits[crc & 0xfu], '\0'};
        put_raw(&c, tmp, 7u);
    }
    if (c.bad) {
        return -1;
    }
    buf[c.len] = '\0';
    return (int)c.len;
}

/* ------------------------------------------------------------------------ */
/* Output                                                                    */
/* ------------------------------------------------------------------------ */

static bench_output_t output_mode = BENCH_OUT_TEXT;

void bench_set_output(bench_output_t mode)
{
    output_mode = mode;
}

/* Held output (bench.h bench_hold): while a hold buffer is set, text lines go to it instead of the link, and
 * bench_release() writes them out in order (the decision of 2026-11-24: R1 rows held until the end). A
 * line that does not fit is written at once and counted. */
static char *hold_buf;
static size_t hold_cap, hold_len;
static unsigned hold_overflow;

void bench_hold(char *buf, size_t cap)
{
    hold_buf = buf;
    hold_cap = cap;
    hold_len = 0u;
    hold_overflow = 0u;
}

unsigned bench_release(void)
{
    char *p = hold_buf;
    size_t n = hold_len;
    unsigned over = hold_overflow;
    hold_buf = 0;
    if (p != 0 && n > 0u) {
        bench_platform_write((const uint8_t *)p, n);
    }
    return over;
}

void bench_emit_line(const char *line)
{
    size_t len = strlen(line);
    if (hold_buf != 0 && output_mode != BENCH_OUT_SLIP) {
        if (hold_len + len + 1u <= hold_cap) {
            memcpy(hold_buf + hold_len, line, len);
            hold_buf[hold_len + len] = '\n';
            hold_len += len + 1u;
            return;
        }
        hold_overflow++;
    }
    if (output_mode == BENCH_OUT_SLIP) {
        static uint8_t frame[SLIP_ENCODED_MAX(BENCH_CSV_MAX)];
        size_t n = slip_encode(frame, sizeof frame, (const uint8_t *)line, len);
        if (n > 0) {
            bench_platform_write(frame, n);
        }
    } else {
        bench_platform_write((const uint8_t *)line, len);
        bench_platform_write((const uint8_t *)"\n", 1);
    }
}

int bench_emit(const bench_result_t *r)
{
    char line[BENCH_CSV_MAX + 1];
    if (bench_format_csv(line, sizeof line, r) < 0) {
        return -1;
    }
    bench_emit_line(line);
    return 0;
}
