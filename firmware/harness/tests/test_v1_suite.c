/*
 * test_v1_suite.c - the V1 suite (v1_suite.c) against a scripted algorithm on the host: which entry point each test
 * reaches, not_expressible without the capability (nothing called), both rows of a key check, the evidence of an
 * accepted invalid input, wrong_output for a valid test, and the row CRC on every line.
 */
#define _POSIX_C_SOURCE 200809L  /* fileno, dup, dup2: the output capture */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "bench.h"
#include "bench_platform.h"
#include "slip.h"
#include "v1_suite.h"

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #c); failures++; } } while (0)

static unsigned n_encaps_derand, n_v1_encaps, n_check_pk, n_decaps;

/* the scripted library: an ek whose first byte is 0xff fails its "modulus check"; a v1_encaps length other than 8 is
 * refused by the library (-9); a dk whose first byte is 0xee fails its "hash check" */
static int f_encaps_derand(uint8_t *ct, uint8_t *ss, const uint8_t *pk, const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    (void)coins;
    n_encaps_derand++;
    if (pk[0] == 0xffu) {
        return -4;
    }
    memset(ct, 0x11, 8);
    memset(ss, 0x22, 4);
    return 0;
}

static int f_v1_encaps(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,
                       const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    n_v1_encaps++;
    if (pklen != 8u) {
        return -9;
    }
    return f_encaps_derand(ct, ss, pk, coins);
}

/* a lax library: accepts an ek of any length */
static int f_v1_encaps_lax(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,
                           const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    (void)pk;
    (void)pklen;
    (void)coins;
    memset(ct, 0x33, 8);
    memset(ss, 0x44, 4);
    return 0;
}

static int f_v1_encaps_harness(uint8_t *ct, uint8_t *ss, const uint8_t *pk, size_t pklen,
                               const uint8_t coins[CRYPTO_KEM_ENCAPS_COINS])
{
    (void)ct; (void)ss; (void)pk; (void)pklen; (void)coins;
    return CRYPTO_V1_RC_HARNESS;
}

static int f_check_pk(const uint8_t *pk, size_t pklen)
{
    n_check_pk++;
    return (pklen != 8u || pk[0] == 0xffu) ? -4 : 0;
}

static int f_decaps(uint8_t *ss, const uint8_t *ct, const uint8_t *sk)
{
    (void)ct;
    n_decaps++;
    if (sk[0] == 0xeeu) {
        return -5;
    }
    memset(ss, 0x22, 4);
    return 0;
}

static crypto_alg_t alg = {
    .name = "TEST-KEM", .impl = "scripted", .kind = CRYPTO_KIND_KEM, .security_level = 1,
    .pk_bytes = 8, .sk_bytes = 8, .ct_bytes = 8, .ss_bytes = 4,
    .kem_decaps = f_decaps, .kem_encaps_derand = f_encaps_derand,
};
static const crypto_alg_t *const algs[] = {&alg};
const crypto_adapter_t crypto_adapter = {"scripted", "0000000", algs, 1};

/* the generated table, by hand */
static const uint8_t ek_ok[8] = {1, 2, 3, 4, 5, 6, 7, 8}, ek_bad[8] = {0xff, 2, 3, 4, 5, 6, 7, 8};
static const uint8_t ek_short[7] = {1, 2, 3, 4, 5, 6, 7}, coins[32] = {0}, ct_want[8] = {0x11, 0x11, 0x11, 0x11, 0x11,
                                                                                            0x11, 0x11, 0x11};
static const uint8_t ss_want[4] = {0x22, 0x22, 0x22, 0x22}, ss_other[4] = {9, 9, 9, 9};
const char v1_alg[] = "TEST-KEM";
const unsigned v1_image = 1u, v1_images = 1u;
const v1_test_t v1_tests[] = {
    {"WP", 1u, V1_OP_ENCAPS, V1_CLS_VALID, 1, ek_ok, 8, coins, 32, ct_want, 8, ss_want, 4},   /* accepted */
    {"WP", 2u, V1_OP_ENCAPS, V1_CLS_K1, 0, ek_bad, 8, coins, 32, 0, 0, 0, 0},                 /* rejected -4 */
    {"WP", 3u, V1_OP_ENCAPS, V1_CLS_K2, 0, ek_short, 7, coins, 32, 0, 0, 0, 0},               /* depends on caps */
    {"WP", 4u, V1_OP_ENCAPS, V1_CLS_VALID, 1, ek_ok, 8, coins, 32, ct_want, 8, ss_other, 4},  /* wrong_output */
    {"ACVP", 5u, V1_OP_CHECK_EK, V1_CLS_K1, 0, ek_bad, 8, 0, 0, 0, 0, 0, 0},                  /* kem + check rows */
};
const unsigned v1_count = sizeof v1_tests / sizeof v1_tests[0];

static char out[16384];

static void run_captured(void)
{
    FILE *cap = tmpfile();
    int saved = dup(1);
    fflush(stdout);
    dup2(fileno(cap), 1);
    (void)v1_suite_run();
    fflush(stdout);
    dup2(saved, 1);
    close(saved);
    rewind(cap);
    size_t n = fread(out, 1, sizeof out - 1u, cap);
    out[n] = '\0';
    fclose(cap);
}

static int has(const char *s)
{
    return strstr(out, s) != NULL;
}

static int all_lines_carry_their_crc(void)
{
    char copy[sizeof out];
    memcpy(copy, out, sizeof out);
    int ok = 1;
    for (char *l = strtok(copy, "\n"); l != NULL; l = strtok(NULL, "\n")) {
        if (strncmp(l, "#v1", 3) != 0) {
            continue;
        }
        char *comma = strrchr(l, ',');
        ok &= comma != NULL && strncmp(comma, ",0x", 3) == 0 &&
              strtoul(comma + 3, NULL, 16) == slip_crc16((const uint8_t *)l, (size_t)(comma - l));
    }
    return ok;
}

int main(void)
{
    bench_platform_init();
    bench_init();

    /* the library without V1 entries: the short ek cannot be expressed, nothing is called for it */
    run_captured();
    CHECK(has("#v1,0,WP,1,encaps,valid,valid,kem_derand,accepted,0,"));
    CHECK(has("#v1,1,WP,2,encaps,K1,invalid,kem_derand,rejected,-4,"));
    CHECK(has("#v1,2,WP,3,encaps,K2,invalid,-,not_expressible,0,"));
    CHECK(has("#v1,3,WP,4,encaps,valid,valid,kem_derand,wrong_output,0,"));
    CHECK(has("#v1,4,ACVP,5,check_ek,K1,invalid,kem_derand,rejected,-4,"));
    CHECK(!has(",check_pk,"));  /* no separate check in this library */
    CHECK(n_encaps_derand == 4u && n_v1_encaps == 0u);
    CHECK(has("#v1_begin,2,WP,3,"));
    CHECK(all_lines_carry_their_crc());

    /* with the length entry and a separate check: the short ek reaches the library, which refuses it; the key check
     * gives two rows */
    alg.v1_caps = CRYPTO_V1_CAP_PKLEN;
    alg.v1_kem_encaps = f_v1_encaps;
    alg.v1_kem_check_pk = f_check_pk;
    run_captured();
    CHECK(has("#v1,2,WP,3,encaps,K2,invalid,v1_encaps,rejected,-9,"));
    CHECK(has("#v1,4,ACVP,5,check_ek,K1,invalid,check_pk,rejected,-4,"));
    /* the separate check runs for every test that takes the ek: the four encaps tests and the check_ek test */

    CHECK(n_v1_encaps == 1u && n_check_pk == 5u);
    CHECK(has("#v1,1,WP,2,encaps,K1,invalid,check_pk,rejected,-4,"));
    CHECK(has("#v1,2,WP,3,encaps,K2,invalid,check_pk,rejected,-4,"));
    CHECK(has("#v1,0,WP,1,encaps,valid,valid,check_pk,accepted,0,"));

    /* a library that accepts an invalid input: the row carries the evidence (FNV-1a 64 of its output) */
    alg.v1_kem_encaps = f_v1_encaps_lax;
    run_captured();
    {
        static const uint8_t ss_lax[4] = {0x44, 0x44, 0x44, 0x44};
        char want[96];
        snprintf(want, sizeof want, "#v1,2,WP,3,encaps,K2,invalid,v1_encaps,accepted,0,%016llx,",
                 (unsigned long long)bench_fnv1a64(ss_lax, 4));
        CHECK(has(want));
    }
    CHECK(all_lines_carry_their_crc());

    /* no entry at all: nothing is called, the row says not_expressible */
    alg.kem_encaps_derand = NULL;
    alg.v1_kem_encaps = NULL;
    run_captured();
    CHECK(has("#v1,2,WP,3,encaps,K2,invalid,-,not_expressible,0,"));
    CHECK(has("#v1,0,WP,1,encaps,valid,valid,-,not_expressible,0,"));

    /* an adapter's own entry name, and its refusal of a call it could not make faithfully: the row names the entry
     * and says harness_error */
    alg.v1_kem_encaps = f_v1_encaps_harness;
    alg.v1_kem_encaps_name = "enc_coins_rb";
    run_captured();
    CHECK(has("#v1,0,WP,1,encaps,valid,valid,enc_coins_rb,harness_error,-32767,"));
    CHECK(all_lines_carry_their_crc());

    if (failures) {
        fprintf(stderr, "test_v1_suite: %d failure(s)\n", failures);
        return 1;
    }
    fprintf(stderr, "test_v1_suite: ok\n");
    return 0;
}
