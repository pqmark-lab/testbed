/*
 * bench.h - measuring one crypto operation, and reporting it as one CSV line.
 *
 * bench_measure() wraps a single call:
 *   1. paints BENCH_STACK_PAINT_BYTES of stack below the caller with a
 *      known pattern,
 *   2. raises the trigger GPIO, reads the cycle counter,
 *   3. runs the operation,
 *   4. reads the counter, lowers the trigger,
 *   5. scans the painted region for the deepest overwritten word, which is
 *      the operation's stack high-water mark.
 * The trigger edges bracket only the operation and the two counter reads,
 * so the PPK2 trace and the cycle count describe the same interval.
 *
 * Counters (column `counter`):
 *   dwt_cyccnt          Cortex-M3/M4/M7/M33 DWT->CYCCNT, core cycles, 32 bit
 *   riscv_mcycle        RISC-V mcycle CSR (RP2350 Hazard3), core cycles, 64 bit
 *   clock_monotonic_ns  portable fallback (hosted builds): nanoseconds
 *
 * Overflow: DWT->CYCCNT is 32 bit and wraps every 2^32 cycles (35.8 s at
 * 120 MHz). The harness extends it to 64 bits in software
 * (bench_cycext_update): every counter read, and every bench_counter_poll()
 * call, compares the raw value with the previous one and counts a wrap when
 * it went backwards. `elapsed` is the 64-bit difference, and
 * `counter_wraps` the number of wraps during the operation. This is exact
 * as long as consecutive reads/polls are less than 2^32 cycles apart, so a
 * board must call bench_counter_poll() from a periodic interrupt (SysTick)
 * while operations run; see bench_platform.h. A gap of 2^32 cycles or more
 * without a poll loses whole wraps, and nothing can detect that afterwards.
 *
 * Stack accuracy: the depth is measured from the top of the painted region,
 * which sits a few words below the caller's stack pointer, so the result
 * may be lower than the true depth by about that frame overhead (tens of
 * bytes). If the whole region was overwritten, the operation may have used
 * more than BENCH_STACK_PAINT_BYTES, and status is "stack_saturated".
 */
#ifndef BENCH_H
#define BENCH_H

#include <stddef.h>
#include <stdint.h>

#ifndef BENCH_STACK_PAINT_BYTES
#define BENCH_STACK_PAINT_BYTES (128u * 1024u)
#endif

/* Version of the CSV layout (column `schema`). Bump on any column change. */
#define BENCH_CSV_SCHEMA 5  /* 5 (2026-11-20): a CRC-16 as the last field, column crc */

/* Longest CSV line bench_format_csv() can produce, without newline. */
#define BENCH_CSV_MAX 512

/* An operation to measure. Returns the library's return code. */
typedef int (*bench_op_fn)(void *ctx);

typedef struct {
    /* What was run (filled by the caller). */
    const char *lib;         /* adapter name */
    const char *lib_commit;
    const char *impl;
    const char *alg;
    unsigned security_level;
    const char *op;          /* keypair, encaps, decaps, decaps_invalid, sign, verify, sign_mu */
    uint32_t iter;
    uint64_t seed;
    size_t pk_bytes, sk_bytes, ct_bytes, sig_bytes, msg_bytes;
    /* sign, sign_mu: FNV-1a 64 of the signature (column out_fnv64), so a
     * host replay can check it rebuilt this very signature; 0 = none. */
    uint64_t out_fnv64;

    /* What was measured (filled by bench_measure). */
    uint64_t elapsed;        /* in units of `counter`, 64-bit even for dwt_cyccnt */
    uint32_t counter_wraps;  /* 2^32 wraps of a 32-bit hardware counter during the op */
    uint32_t stack_bytes;
    int stack_saturated;
    int rc;

    /* Outcome: "ok", "fail", "mismatch", "stack_saturated". Set by
     * bench_measure; the caller may downgrade it after a functional check. */
    const char *status;
} bench_result_t;

/* Enable the cycle counter (DWT needs TRCENA + CYCCNTENA). Call once. */
void bench_init(void);

/* Name of the counter used by this build (CSV column `counter`). */
const char *bench_counter_name(void);

/* Current value of the (64-bit extended) counter, in its own unit. */
uint64_t bench_counter_now(void);

/* Hold the text output in buf (cap bytes) until bench_release(), which writes it and returns how many lines did not
 * fit (those were written at once). SLIP output is never held. */
void bench_hold(char *buf, size_t cap);
unsigned bench_release(void);

/* Keep the 64-bit extension of a 32-bit counter current. Boards with a
 * 32-bit counter (DWT) call this from SysTick or another periodic interrupt
 * at least once every 2^32 cycles; safe to call from an ISR. A no-op on
 * targets whose counter is already 64 bit. */
void bench_counter_poll(void);

/* Software extension of a wrapping 32-bit counter to 64 bits. */
typedef struct {
    uint32_t last;   /* raw value at the previous update */
    uint32_t wraps;  /* wraps seen so far: the upper 32 bits */
} bench_cycext_t;

/* Feed one raw reading; returns the extended 64-bit value. Counts a wrap
 * when `raw` is below the previous reading. Pure (no hardware access, no
 * locking): callers that share `s` with an ISR must mask interrupts. */
uint64_t bench_cycext_update(bench_cycext_t *s, uint32_t raw);

/* Run `fn(ctx)` once under measurement and fill the measured fields of `r`. */
void bench_measure(bench_op_fn fn, void *ctx, bench_result_t *r);
/* The timed window's own cost (#bench_overhead, a recorded diagnostic; the decision of 2026-12-02 on item 1):
 * bench_measure around an empty operation, n times (n odd, at most BENCH_OVERHEAD_MAX), the trigger held off so no
 * pulse reaches the PPK2; *min, *med and *max in counter units. Nothing is subtracted from any row with it. */
#define BENCH_OVERHEAD_MAX 63u
void bench_overhead(unsigned n, uint64_t *min, uint64_t *med, uint64_t *max);
/* Whether bench_measure raises the trigger GPIO (default on). R1's energy image switches it per operation so the
 * PPK2 sees pulses only for operations long enough to resolve (the decision of 2026-11-18: at least 10 PPK2
 * samples, 100 us), and the pulses join their rows one to one (orchestrator/energy.py --trigger-ops). */
void bench_set_trigger(int on);

/* The CSV header line (no newline). */
const char *bench_csv_header(void);

/* Format `r` as one CSV line (no newline) into buf. Returns the length, or
 * -1 if it does not fit in `cap`. */
int bench_format_csv(char *buf, size_t cap, const bench_result_t *r);

typedef enum {
    BENCH_OUT_TEXT = 0,  /* line + "\n" (hosted builds, human use) */
    BENCH_OUT_SLIP = 1   /* each line is one SLIP frame, no newline (boards, FTDI link) */
} bench_output_t;

void bench_set_output(bench_output_t mode);

/* Write one line (the header or a formatted result) to the data link. */
void bench_emit_line(const char *line);

/* Format and write a result; returns 0, or -1 if formatting failed. */
int bench_emit(const bench_result_t *r);

/* FNV-1a 64 over `n` bytes (not cryptographic: a match check). Inline so
 * the host replay (replay/mldsa_attempts.c) computes it with this code. */
static inline uint64_t bench_fnv1a64(const uint8_t *p, size_t n)
{
    uint64_t h = 0xcbf29ce484222325u;
    size_t i;
    for (i = 0; i < n; i++) {
        h ^= p[i];
        h *= 0x100000001b3u;
    }
    return h;
}

/* Firmware identity, set by the Makefile: git describe of the repo. */
#ifndef BENCH_FW_COMMIT
#define BENCH_FW_COMMIT "unknown"
#endif

#endif /* BENCH_H */
