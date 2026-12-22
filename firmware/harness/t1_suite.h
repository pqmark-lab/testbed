/*
 * t1_suite.h - T1, timing dependence on secret inputs (the extension plan section 2; the decision of 2026-11-21
 * 15:40Z): a dudect-style fixed-against-random test of one operation of one parameter set in one library.
 *
 * Per measurement the class (0 fixed, 1 random) is drawn from the suite's own generator (seeded by cfg.seed), the
 * input is prepared OUTSIDE the timed window, and only the operation is timed with bench_counter_now(). The
 * library's own randomness (randombytes, which every adapter draws from) is restored to one saved state before every
 * timed call, so hedged signing uses the same rnd for every measurement (the plan's deterministic signing, for every
 * library alike); the random class's inputs come from a separate, advancing randombytes state.
 *
 * The pair preparation (2026-11-25; the decision of 2026-11-24): the path into the timed window is the
 * same for both classes. Every measurement prepares the random class's next input, whichever class it is; the fixed
 * class discards it (the preparation's randombytes state, the class generator's state and the table index are put
 * back, so the random class sees the input sequence the earlier harness gave it). The class selects only the input
 * buffers' addresses. Then a fixed settling sequence: both classes' inputs read in one order, the timed randombytes
 * state restored, T1_SETTLE_SPIN counted iterations. The info line carries ",pair". Null B prepares two fresh
 * ciphertexts per measurement, one per class's buffer.
 *
 * Tests (both classes valid inputs, so implicit rejection is not a confound):
 *   kem_ct   decapsulation; one key pair; fixed = one ciphertext, random = a fresh encapsulation per measurement
 *   kem_key  decapsulation; fixed = one key pair and its ciphertext, random = a fresh key pair and ciphertext
 *   dsa_msg  signing; one key pair; fixed = one 32-byte message, random = a fresh message
 *   dsa_key  signing; one 32-byte message; fixed = one key pair, random = a fresh key pair
 *   kem_rej  decapsulation, the reject path against the accept path (the decision of 2026-11-21): one key
 *            pair; fixed = one valid ciphertext, random = fresh random bytes of the ciphertext's length (invalid, so
 *            decapsulation takes FIPS 203's implicit-rejection path); kem_ct's two classes are both valid ciphertexts
 * Controls (the decision of 2026-11-22), each with kem_ct's key pair and fixed ciphertext:
 *   kem_null_ff  null A, fixed against fixed: both classes decapsulate the fixed ciphertext; class 1 still does
 *                kem_ct's random-class work outside the window (a fresh encapsulation, discarded), so the null also
 *                shows whether that work, the class sequence or anything but the input reaches the timed window
 *   kem_null_rr  null B, random against random: both classes a fresh valid ciphertext (a new encapsulation each)
 *   kem_ct_f2    kem_ct with a second fixed ciphertext (the second encapsulation after the key pair, at the same key)
 * kem_rej_bit (the decision of 2026-11-24): one key pair;
 * fixed = one valid ciphertext; the other class = a fresh valid ciphertext with one bit flipped (rejected, but shaped
 * like a real ciphertext):
 *   kem_rej_b0   bit 0 of the first byte flipped
 *   kem_rej_bl   bit 0 of the last byte flipped
 * kem_rej_otherkey (the decision of 2026-11-24): fixed = one valid ciphertext for our key; the other class =
 * a fresh valid ciphertext for a second, unrelated public key of the same set (made once, at setup): an encryption in
 * every structural respect, rejected under our key, decrypting to an unrelated value under our secret key
 * kem_rej_b0_f2 (the decision of 2026-11-27): kem_rej_b0 with the second fixed ciphertext (the next
 * encapsulation at the same key, as kem_ct_f2)
 * The signing controls (the decision of 2026-11-27), table mode only for the screened runs:
 *   dsa_msg_f2 / dsa_key_f2  as dsa_msg / dsa_key with the second first-attempt fixed input (the table differs only in
 *                            its fixed entry; the random class is dsa_msg's / dsa_key's)
 *   dsa_null_ff              null A: both classes sign the fixed message; the other class's message is still prepared
 *                            (and its table entry consumed) and discarded
 *   dsa_null_rr              null B: both classes sign a fresh first-attempt message, one table entry per measurement
 *                            (the table holds 2N entries)
 *
 * Output, each line with the row CRC (",0x<crc16>" over the text before it):
 *   #t1_info,<alg>,<impl>,<test>,<n per class>,<seed>,<counter overhead>
 *   #t1,<k>,<class>,<cycles>,<rc>[,<sig_fnv64>]   one per measurement, k = 0 .. 2n-1, interleaved as drawn;
 *                                           signing tests add the signature's FNV-1a 64 (all sig_bytes)
 * With T1_TABLE (make T1_SRC=..., orchestrator/t1_inputs.py) the signing tests take their inputs from a table screened
 * on the host to first-attempt signatures: the key pairs from 32-byte seeds fed through randombytes, the messages as
 * given (the decision of 2026-11-21).
 * The function returns the number of measurements whose operation returned non-zero (0 when all succeeded).
 */
#ifndef T1_SUITE_H
#define T1_SUITE_H

#include <stdint.h>

#include "crypto_iface.h"

typedef enum {
    T1_KEM_CT = 0,
    T1_KEM_KEY,
    T1_DSA_MSG,
    T1_DSA_KEY,
    T1_KEM_REJ,
    T1_KEM_NULL_FF,
    T1_KEM_NULL_RR,
    T1_KEM_CT_F2,
    T1_KEM_REJ_B0,
    T1_KEM_REJ_BL,
    T1_KEM_REJ_OTHERKEY,
    T1_KEM_REJ_B0_F2,
    T1_DSA_MSG_F2,
    T1_DSA_KEY_F2,
    T1_DSA_NULL_FF,
    T1_DSA_NULL_RR
} t1_test_t;

typedef struct {
    const char *alg;   /* "ML-KEM-768", "ML-DSA-44", ... */
    t1_test_t test;
    uint32_t n;        /* measurements per class */
    uint64_t seed;     /* the class sequence, the messages, and the library's randomness */
} t1_cfg_t;

/* "kem_ct" ... "dsa_null_rr" -> 0 and *out, or -1 for an unknown name */
int t1_test_from_name(const char *name, t1_test_t *out);
const char *t1_test_name(t1_test_t t);

unsigned t1_suite_run(const t1_cfg_t *cfg);

#endif /* T1_SUITE_H */
