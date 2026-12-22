/*
 * e2_cells.c - the stage 8 / 8b spike matrix.
 *
 *   a  X25519MLKEM768  ECDSA P-256 server certificate
 *   b  X25519MLKEM768  ML-DSA-44
 *   c  X25519MLKEM768  ML-DSA-65
 *   d  ML-KEM-768      ECDSA P-256
 *   e  X25519MLKEM768  PSK (psk_dhe_ke), no certificate
 *   f  X25519          ECDSA P-256 (classical reference)
 *   g  ML-KEM-768      PSK (psk_dhe_ke), no certificate
 *   h  ML-KEM-768      ML-DSA-44
 *
 * A board image carries only its cell (E2_CELL='a' etc.), so the flash
 * figure holds one trust anchor; the host build carries all eight.
 */
#include "e2_client.h"

#include <wolfssl/wolfcrypt/settings.h>
#include <wolfssl/ssl.h>

#include "e2_ca.h" /* generated: e2_ca_p256, e2_ca_mldsa44, e2_ca_mldsa65 */

#define CA(n) e2_ca_##n, sizeof e2_ca_##n

static const e2_cell_t cells[] = {
#if !defined(E2_CELL) || E2_CELL == 'a'
    {'a', "X25519MLKEM768", WOLFSSL_X25519MLKEM768, "p256", CA(p256)},
#endif
#if !defined(E2_CELL) || E2_CELL == 'b'
    {'b', "X25519MLKEM768", WOLFSSL_X25519MLKEM768, "mldsa44", CA(mldsa44)},
#endif
#if !defined(E2_CELL) || E2_CELL == 'c'
    {'c', "X25519MLKEM768", WOLFSSL_X25519MLKEM768, "mldsa65", CA(mldsa65)},
#endif
#if !defined(E2_CELL) || E2_CELL == 'd'
    {'d', "ML-KEM-768", WOLFSSL_ML_KEM_768, "p256", CA(p256)},
#endif
#if !defined(E2_CELL) || E2_CELL == 'e'
    {'e', "X25519MLKEM768", WOLFSSL_X25519MLKEM768, "psk", NULL, 0},
#endif
#if !defined(E2_CELL) || E2_CELL == 'f'
    {'f', "X25519", WOLFSSL_ECC_X25519, "p256", CA(p256)},
#endif
#if !defined(E2_CELL) || E2_CELL == 'g'
    {'g', "ML-KEM-768", WOLFSSL_ML_KEM_768, "psk", NULL, 0},
#endif
#if !defined(E2_CELL) || E2_CELL == 'h'
    {'h', "ML-KEM-768", WOLFSSL_ML_KEM_768, "mldsa44", CA(mldsa44)},
#endif
};

const e2_cell_t *e2_cell(char id)
{
    size_t i;
    for (i = 0; i < sizeof cells / sizeof cells[0]; i++) {
        if (cells[i].id == id) {
            return &cells[i];
        }
    }
    return NULL;
}
