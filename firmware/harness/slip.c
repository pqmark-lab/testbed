/*
 * slip.c - SLIP encoder and incremental decoder with a CRC-16 per frame;
 * see slip.h.
 */
#include "slip.h"

uint16_t slip_crc16(const uint8_t *p, size_t len)
{
    uint16_t crc = 0xFFFFu;
    size_t i;
    int b;
    for (i = 0; i < len; i++) {
        crc = (uint16_t)(crc ^ ((uint16_t)p[i] << 8));
        for (b = 0; b < 8; b++) {
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

/* Append one byte, escaped; returns 0 if it does not fit before the closing END. */
static int put(uint8_t *out, size_t cap, size_t *n, uint8_t b)
{
    if (b == SLIP_END || b == SLIP_ESC) {
        if (*n + 2 > cap - 1) {
            return 0;
        }
        out[(*n)++] = SLIP_ESC;
        out[(*n)++] = (b == SLIP_END) ? SLIP_ESC_END : SLIP_ESC_ESC;
    } else {
        if (*n + 1 > cap - 1) {
            return 0;
        }
        out[(*n)++] = b;
    }
    return 1;
}

size_t slip_encode(uint8_t *out, size_t cap, const uint8_t *in, size_t len)
{
    size_t n = 0;
    size_t i;
    uint16_t crc = slip_crc16(in, len);

    if (cap < 2) {
        return 0;
    }
    out[n++] = SLIP_END;
    for (i = 0; i < len; i++) {
        if (!put(out, cap, &n, in[i])) {
            return 0;
        }
    }
    if (!put(out, cap, &n, (uint8_t)(crc >> 8)) || !put(out, cap, &n, (uint8_t)crc)) {
        return 0;
    }
    out[n++] = SLIP_END;
    return n;
}

static void reset(slip_decoder_t *d)
{
    d->len = 0;
    d->escaped = 0;
    d->corrupt = 0;
}

void slip_decoder_init(slip_decoder_t *d, uint8_t *buf, size_t cap)
{
    d->buf = buf;
    d->cap = cap;
    d->errors = 0;
    d->crc_errors = 0;
    d->last_bad_len = 0;
    reset(d);
}

size_t slip_decode_byte(slip_decoder_t *d, uint8_t byte)
{
    if (byte == SLIP_END) {
        size_t len = d->len;
        if (d->corrupt) {
            d->errors++;
            len = 0;
        } else if (len > 0) {
            if (len <= SLIP_CRC_BYTES ||
                slip_crc16(d->buf, len - SLIP_CRC_BYTES) !=
                    (uint16_t)(((uint16_t)d->buf[len - 2u] << 8) | d->buf[len - 1u])) {
                d->crc_errors++;
                d->last_bad_len = len;
                len = 0;
            } else {
                len -= SLIP_CRC_BYTES;
            }
        }
        reset(d);
        return len;
    }
    if (d->corrupt) {
        return 0;
    }
    if (d->escaped) {
        d->escaped = 0;
        if (byte == SLIP_ESC_END) {
            byte = SLIP_END;
        } else if (byte == SLIP_ESC_ESC) {
            byte = SLIP_ESC;
        } else {
            d->corrupt = 1;
            return 0;
        }
    } else if (byte == SLIP_ESC) {
        d->escaped = 1;
        return 0;
    }
    if (d->len >= d->cap) {
        d->corrupt = 1;
        return 0;
    }
    d->buf[d->len++] = byte;
    return 0;
}
