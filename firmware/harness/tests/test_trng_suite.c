/*
 * test_trng_suite.c - trng_suite.c against a scripted generator that enforces bench_trng.h's call order.
 *
 * The fake fails the test if the suite enables an enabled generator, reads or polls a disabled one, or touches its
 * registers before the first enable (the L552's clock-gated case); it injects one health error into a read and one
 * key setup into each start-up, and counts what the suite does about them.
 */
#define _POSIX_C_SOURCE 200809L  /* fileno, dup, dup2: the output capture below */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "slip.h"
#include <stdlib.h>

#include "bench.h"
#include "bench_platform.h"
#include "bench_trng.h"
#include "trng_suite.h"

static int failures;

#define CHECK(cond)                                                                       \
    do {                                                                                  \
        if (!(cond)) {                                                                    \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #cond);      \
            failures++;                                                                   \
        }                                                                                 \
    } while (0)

/* ---- the scripted generator ---- */
static int enabled, ever_enabled;
static unsigned polls_left, key_pending;
static unsigned n_enable, n_disable, n_disable_before_first, n_recover, n_read, n_double_enable, n_off_access;
static unsigned read_error_at = 5u;  /* the 6th read returns a seed error */

static const bench_trng_info_t INFO = {
    "test_scripted", "tests/test_trng_suite.c, scripted", BENCH_TRNG_OUT_UNKNOWN, "", 4u, "none (test)", "host counter",
    "test configuration, with a comma", 0u, "none"};

const bench_trng_info_t *bench_trng_info(void) { return &INFO; }

static void clr(bench_trng_status_t *st) { st->flags = 0u; st->vendor_code = 0; st->wait_polls = 0u; }

int bench_trng_enable(bench_trng_status_t *st)
{
    clr(st);
    n_enable++;
    if (enabled) {
        n_double_enable++;
        return BENCH_TRNG_ERR_STATE;
    }
    enabled = ever_enabled = 1;
    polls_left = 3u;   /* three NOT_READY polls, the second one a key setup, then a word */
    key_pending = 1u;
    return BENCH_TRNG_OK;
}

int bench_trng_poll(uint8_t *word, bench_trng_status_t *st)
{
    clr(st);
    if (!enabled) {
        n_off_access++;
        return BENCH_TRNG_ERR_STATE;
    }
    if (polls_left > 0u) {
        if (polls_left == 2u && key_pending) {
            key_pending = 0u;
            st->flags |= BENCH_TRNG_F_KEY_SETUP;
        }
        polls_left--;
        return BENCH_TRNG_ERR_NOT_READY;
    }
    memset(word, 0xA5, 4);
    return BENCH_TRNG_OK;
}

int bench_trng_read(uint8_t *out, size_t len, bench_trng_status_t *st)
{
    clr(st);
    if (!enabled) {
        n_off_access++;
        return BENCH_TRNG_ERR_STATE;
    }
    if (n_read++ == read_error_at) {
        st->flags |= BENCH_TRNG_F_SEED_ERROR;
        st->vendor_code = 0x44;
        return BENCH_TRNG_ERR_HEALTH;
    }
    memset(out, 0x5A, len);
    return BENCH_TRNG_OK;
}

int bench_trng_recover(bench_trng_status_t *st)
{
    clr(st);
    n_recover++;
    st->flags |= BENCH_TRNG_F_RECOVERED;
    return BENCH_TRNG_OK;
}

void bench_trng_disable(void)
{
    if (!ever_enabled) {
        n_disable_before_first++;  /* would touch clock-gated registers on the L552 */
    }
    n_disable++;
    enabled = 0;
}

int bench_trng_idle(bench_trng_idle_t state, uint32_t ticks)
{
    (void)ticks;
    if (enabled) {
        return BENCH_TRNG_ERR_STATE;
    }
    return state == BENCH_TRNG_IDLE_WFI ? BENCH_TRNG_OK : BENCH_TRNG_ERR_NOT_EXPRESSIBLE;  /* a board without Stop */
}

/* the platform's HSI48 restart after Stop: none here */
uint32_t bench_platform_idle_hsi48_cycles(void) { return 0u; }

int main(void)
{
    trng_suite_cfg_t cfg = {4u, 3u, 0, 0u};  /* 4 reads per size, 3 start-up samples */
    bench_init();
    /* the suite's output into a temporary file, to check the #trng_info line */
    FILE *cap = tmpfile();
    int saved = dup(1);
    fflush(stdout);
    dup2(fileno(cap), 1);
    unsigned bad = trng_suite_run(&cfg);
    fflush(stdout);
    dup2(saved, 1);
    close(saved);
    rewind(cap);
    char got[1024];
    int info_lines = 0, info_commas = -1, rows = 0, rows_named = 0;
    while (fgets(got, sizeof got, cap) != NULL) {
        if (strncmp(got, "5,", 2) == 0) {  /* a CSV row (schema 5): printed, and the configuration's comma written as ';' */
            rows++;
            rows_named += strstr(got, ",test configuration; with a comma,") != NULL;
        }
        if (strncmp(got, "#trng_info,", 11) == 0) {
            info_lines++;
            info_commas = 0;
            for (const char *s = got; *s != '\0'; s++) {
                info_commas += (*s == ',');
            }
        }
    }
    fclose(cap);
    CHECK(info_lines == 1);
    CHECK(info_commas == 9);                 /* nine fields: a comma inside a field is written as ';' */
    CHECK(rows == 3 + 4 * 4 && rows_named == rows);  /* every row printed (2026-11-19: a comma refused them all) */

    CHECK(n_double_enable == 0u);            /* never enables an enabled generator */
    CHECK(n_off_access == 0u);               /* never reads or polls a disabled one */
    CHECK(n_disable_before_first == 0u);     /* the from-reset sample does not disable first */
    CHECK(n_enable == 3u + 1u);              /* one per start-up sample, then once for the reads */
    CHECK(n_read == 4u * 4u);                /* rng_24, rng_32, rng_64, rng_1024: 4 each */
    CHECK(n_recover == 1u);                  /* the injected seed error is recovered once */
    CHECK(bad == 1u);                        /* and counted as one row not "ok" */
    CHECK(!enabled);                         /* the run ends with the generator disabled */

    /* with an idle series: one more series of 3 samples, each after a disable and an idle */
    enabled = ever_enabled = 0;
    n_enable = n_disable = n_disable_before_first = n_recover = n_read = n_double_enable = n_off_access = 0u;
    read_error_at = 1000u;
    cfg.idle_state = (int)BENCH_TRNG_IDLE_WFI;
    cfg.idle_ticks = 1u;
    bad = trng_suite_run(&cfg);
    CHECK(bad == 0u && n_double_enable == 0u && n_off_access == 0u && n_disable_before_first == 0u);
    CHECK(n_enable == 3u + 3u + 1u);

    /* an idle state the board lacks: one "not_expressible" row (not a failure), the series stops, the reads run */
    enabled = ever_enabled = 0;
    n_enable = n_read = n_double_enable = n_off_access = 0u;
    cfg.idle_state = (int)BENCH_TRNG_IDLE_STOP1;
    bad = trng_suite_run(&cfg);
    CHECK(bad == 0u && n_double_enable == 0u && n_off_access == 0u && n_read == 4u * 4u);

    /* the quality stream: 1,000 bytes (6 lines of 192 B), a seed error injected into the 3rd read: recovered once,
     * the line read again, so 7 reads in all; never a double enable or an access while disabled */
    enabled = ever_enabled = 0;
    n_enable = n_read = n_recover = n_double_enable = n_off_access = 0u;
    read_error_at = 2u;
    FILE *scap = tmpfile();
    int ssaved = dup(1);
    fflush(stdout);
    dup2(fileno(scap), 1);
    bad = trng_stream_run(1000u);
    fflush(stdout);
    dup2(ssaved, 1);
    close(ssaved);
    rewind(scap);
    /* every #trng_s line ends with ",0x<crc>", the CRC-16 of the text before that comma (the host's check) */
    int s_lines = 0, s_crc_ok = 0;
    while (fgets(got, sizeof got, scap) != NULL) {
        if (strncmp(got, "#trng_s,", 8) == 0) {
            got[strcspn(got, "\r\n")] = '\0';
            char *comma = strrchr(got, ',');
            s_lines++;
            if (comma != NULL && strncmp(comma, ",0x", 3) == 0) {
                unsigned long want = strtoul(comma + 3, NULL, 16);
                s_crc_ok += slip_crc16((const uint8_t *)got, (size_t)(comma - got)) == (uint16_t)want;
            }
        }
    }
    fclose(scap);
    CHECK(s_lines == 6 && s_crc_ok == 6);
    CHECK(bad == 1u && n_recover == 1u && n_read == 6u + 1u);
    CHECK(n_double_enable == 0u && n_off_access == 0u && !enabled);

    if (failures) {
        fprintf(stderr, "test_trng_suite: %d failure(s)\n", failures);
        return 1;
    }
    fprintf(stderr, "test_trng_suite: ok\n");
    return 0;
}
