/*
 * slip.h - SLIP framing (RFC 1055) with a CRC-16 per frame, for the FTDI
 * data link.
 *
 * Same wire format and error policy as the link emulator (emulator/slip.py):
 *   - a frame is END escape(payload || crc) END; the leading END flushes
 *     line noise
 *   - crc is CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection,
 *     no final xor; "123456789" -> 0x29B1) over the payload, sent high
 *     byte first and escaped like the payload (stage 9: bytes lost on the
 *     UART used to merge or shorten frames undetected)
 *   - a frame whose CRC does not match, or that is shorter than the CRC,
 *     is discarded and counted in crc_errors
 *   - an ESC followed by anything other than ESC_END / ESC_ESC makes the
 *     whole frame corrupt: it is discarded and counted in errors, never
 *     passed on altered
 *   - empty frames (back-to-back END) are ignored
 *   - a frame longer than the decoder buffer is discarded and counted in errors
 *
 * No allocation, no global state: suitable for the MCU and the host.
 */
#ifndef SLIP_H
#define SLIP_H

#include <stddef.h>
#include <stdint.h>

#define SLIP_END 0xC0u
#define SLIP_ESC 0xDBu
#define SLIP_ESC_END 0xDCu
#define SLIP_ESC_ESC 0xDDu

/* Bytes of CRC after the payload, inside the frame. */
#define SLIP_CRC_BYTES 2u

/* Worst-case encoded size of an n-byte payload (every byte and the CRC
 * escaped, plus 2 END). */
#define SLIP_ENCODED_MAX(n) (2u * ((size_t)(n) + SLIP_CRC_BYTES) + 2u)

/* Decoder buffer size for payloads of up to n bytes. */
#define SLIP_DECODE_BUF(n) ((size_t)(n) + SLIP_CRC_BYTES)

/* CRC-16/CCITT-FALSE of `len` bytes. */
uint16_t slip_crc16(const uint8_t *p, size_t len);

/* Encode `len` bytes of `in` into `out` (capacity `cap`) as one frame,
 * CRC included. Returns the encoded length, or 0 if `cap` is too small
 * (nothing useful is written in that case). */
size_t slip_encode(uint8_t *out, size_t cap, const uint8_t *in, size_t len);

typedef struct {
    uint8_t *buf;          /* caller-provided frame buffer (payload + CRC) */
    size_t cap;            /* its size: SLIP_DECODE_BUF(largest payload) */
    size_t len;            /* bytes of the frame in progress */
    uint8_t escaped;
    uint8_t corrupt;
    unsigned long errors;      /* frames discarded for a bad escape or too long */
    unsigned long crc_errors;  /* frames discarded for a CRC mismatch (or shorter than the CRC) */
    size_t last_bad_len;       /* bytes (CRC included) of the last frame counted in crc_errors */
} slip_decoder_t;

void slip_decoder_init(slip_decoder_t *d, uint8_t *buf, size_t cap);

/* Feed one received byte. Returns the payload length of a frame completed
 * by this byte (the payload is in d->buf, valid until the next call; the
 * CRC is checked and not counted), or 0. */
size_t slip_decode_byte(slip_decoder_t *d, uint8_t byte);

#endif /* SLIP_H */
