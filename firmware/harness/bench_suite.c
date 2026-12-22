/*
 * bench_suite.c - see bench_suite.h.
 */
#include "bench_suite.h"

#include <string.h>

#include "bench.h"
#include "bench_rng.h"
#include "crypto_iface.h"

static uint8_t pk[BENCH_MAX_PK];
static uint8_t sk[BENCH_MAX_SK];
static uint8_t ct[BENCH_MAX_CT];
static uint8_t ss_enc[BENCH_MAX_SS];
static uint8_t ss_dec[BENCH_MAX_SS];
static uint8_t ss_bad[BENCH_MAX_SS];
static uint8_t sig[BENCH_MAX_SIG];
static uint8_t msg[BENCH_MAX_MSG];
static uint8_t sig_mu_out[BENCH_MAX_SIG];
static uint8_t mu[CRYPTO_MU_BYTES];

typedef struct {
    const crypto_alg_t *alg;
    size_t siglen;
    size_t msglen;
    size_t siglen_mu;
} op_ctx_t;

static int op_kem_keypair(void *p) { op_ctx_t *c = p; return kem_keypair(c->alg, pk, sk); }
static int op_kem_encaps(void *p) { op_ctx_t *c = p; return kem_encaps(c->alg, ct, ss_enc, pk); }
static int op_kem_decaps(void *p) { op_ctx_t *c = p; return kem_decaps(c->alg, ss_dec, ct, sk); }
static int op_kem_decaps_bad(void *p) { op_ctx_t *c = p; return kem_decaps(c->alg, ss_bad, ct, sk); }
static int op_sig_keypair(void *p) { op_ctx_t *c = p; return sig_keypair(c->alg, pk, sk); }
static int op_sig_sign(void *p) { op_ctx_t *c = p; return sig_sign(c->alg, sig, &c->siglen, msg, c->msglen, sk); }
static int op_sig_verify(void *p) { op_ctx_t *c = p; return sig_verify(c->alg, sig, c->siglen, msg, c->msglen, pk); }
static int op_sig_sign_mu(void *p) { op_ctx_t *c = p; return sig_sign_mu(c->alg, sig_mu_out, &c->siglen_mu, mu, sk); }

static void init_row(bench_result_t *r, const char *alg_name, const crypto_alg_t *alg,
                     const bench_suite_cfg_t *cfg)
{
    memset(r, 0, sizeof *r);
    r->lib = crypto_adapter.name;
    r->lib_commit = crypto_adapter.lib_commit;
    r->alg = alg_name;
    r->seed = cfg->seed;
    r->status = "ok";
    if (alg != NULL) {
        r->impl = alg->impl;
        r->security_level = alg->security_level;
        r->pk_bytes = alg->pk_bytes;
        r->sk_bytes = alg->sk_bytes;
        r->ct_bytes = alg->ct_bytes;
        r->sig_bytes = alg->sig_bytes;
    }
}

static unsigned emit(const bench_result_t *r)
{
    bench_emit(r);
    return strcmp(r->status, "ok") != 0;
}

static unsigned setup_row(const char *name, const crypto_alg_t *alg, const bench_suite_cfg_t *cfg,
                          const char *status)
{
    bench_result_t r;
    init_row(&r, name, alg, cfg);
    r.op = "setup";
    r.status = status;
    return emit(&r);
}

static int fits(const crypto_alg_t *a, size_t msg_bytes)
{
    return a->pk_bytes <= BENCH_MAX_PK && a->sk_bytes <= BENCH_MAX_SK && a->ct_bytes <= BENCH_MAX_CT &&
           a->ss_bytes <= BENCH_MAX_SS && a->sig_bytes <= BENCH_MAX_SIG && msg_bytes <= BENCH_MAX_MSG;
}

static unsigned run_kem(const crypto_alg_t *alg, const bench_suite_cfg_t *cfg, uint32_t iter)
{
    op_ctx_t c = {alg, 0, 0, 0};
    bench_result_t r;
    unsigned bad = 0;

    init_row(&r, alg->name, alg, cfg);
    r.iter = iter;

    r.op = "keypair";
    bench_measure(op_kem_keypair, &c, &r);
    bad += emit(&r);

    r.op = "encaps";
    bench_measure(op_kem_encaps, &c, &r);
    bad += emit(&r);

    r.op = "decaps";
    bench_measure(op_kem_decaps, &c, &r);
    if (r.rc == 0 && memcmp(ss_enc, ss_dec, alg->ss_bytes) != 0) {
        r.status = "mismatch";
    }
    bad += emit(&r);

    /* An invalid ciphertext (one bit of its last byte flipped): FIPS 203
     * implicit rejection returns 0 and a pseudorandom key, never ss_enc. The
     * FO re-encryption comparison fails, so this times the rejection path. */
    r.op = "decaps_invalid";
    ct[alg->ct_bytes - 1u] ^= 0x01u;
    bench_measure(op_kem_decaps_bad, &c, &r);
    ct[alg->ct_bytes - 1u] ^= 0x01u;
    if (r.rc == 0 && memcmp(ss_enc, ss_bad, alg->ss_bytes) == 0) {
        r.status = "mismatch";
    }
    bad += emit(&r);
    return bad;
}

static unsigned run_sig(const crypto_alg_t *alg, const bench_suite_cfg_t *cfg, uint32_t iter)
{
    op_ctx_t c = {alg, 0, cfg->msg_bytes, 0};
    bench_result_t r;
    bench_rng_state_t before_sign, after_sign;
    unsigned bad = 0;

    init_row(&r, alg->name, alg, cfg);
    r.iter = iter;

    r.op = "keypair";
    bench_measure(op_sig_keypair, &c, &r);
    bad += emit(&r);

    randombytes(msg, cfg->msg_bytes);
    r.msg_bytes = cfg->msg_bytes;

    r.op = "sign";
    bench_rng_save(&before_sign);
    bench_measure(op_sig_sign, &c, &r);
    bench_rng_save(&after_sign);
    r.sig_bytes = c.siglen; /* actual length of this signature */
    r.out_fnv64 = (r.rc == 0) ? bench_fnv1a64(sig, c.siglen) : 0u;
    bad += emit(&r);
    r.out_fnv64 = 0u;

    r.op = "verify";
    bench_measure(op_sig_verify, &c, &r);
    if (r.rc == 0 && c.siglen > 0) {
        /* Not measured: a corrupted signature must be rejected. */
        sig[0] ^= 0x01u;
        if (sig_verify(alg, sig, c.siglen, msg, c.msglen, pk) == 0) {
            r.status = "mismatch";
        }
        sig[0] ^= 0x01u;
    }
    bad += emit(&r);

    if (alg->sig_sign_mu != NULL) {
        int rc_mu = sig_mu(alg, mu, msg, c.msglen, sk); /* preparation, not measured */
        r.op = "sign_mu";
        bench_rng_restore(&before_sign);
        bench_measure(op_sig_sign_mu, &c, &r);
        bench_rng_restore(&after_sign);
        r.sig_bytes = c.siglen_mu;
        r.out_fnv64 = (r.rc == 0) ? bench_fnv1a64(sig_mu_out, c.siglen_mu) : 0u;
        if (rc_mu != 0) {
            r.rc = rc_mu;
            r.status = "fail";
        } else if (r.rc == 0 && (c.siglen_mu != c.siglen || memcmp(sig_mu_out, sig, c.siglen) != 0)) {
            r.status = "mismatch";
        }
        bad += emit(&r);
        r.out_fnv64 = 0u;
    }
    return bad;
}

unsigned bench_suite_run(const bench_suite_cfg_t *cfg)
{
    unsigned bad = 0;
    size_t a;
    for (a = 0; a < cfg->n_algs; a++) {
        const crypto_alg_t *alg = crypto_find(cfg->algs[a]);
        uint32_t i;
        if (alg == NULL) {
            bad += setup_row(cfg->algs[a], NULL, cfg, "unsupported");
            continue;
        }
        if (!fits(alg, cfg->msg_bytes)) {
            bad += setup_row(cfg->algs[a], alg, cfg, "buffer_too_small");
            continue;
        }
        bench_rng_seed(cfg->seed);
        for (i = 0; i < cfg->iterations; i++) {
            bad += (alg->kind == CRYPTO_KIND_KEM) ? run_kem(alg, cfg, i) : run_sig(alg, cfg, i);
        }
    }
    return bad;
}
