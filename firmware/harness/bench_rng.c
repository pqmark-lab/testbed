/*
 * bench_rng.c - xoshiro256** (Blackman & Vigna, public domain reference
 * algorithm) seeded with SplitMix64. Benchmark use only; see bench_rng.h.
 */
#include "bench_rng.h"

static uint64_t s[4];
static uint64_t current_seed;

static uint64_t splitmix64(uint64_t *x)
{
    uint64_t z = (*x += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

static uint64_t rotl(uint64_t x, int k)
{
    return (x << k) | (x >> (64 - k));
}

static uint64_t next(void)
{
    const uint64_t result = rotl(s[1] * 5, 7) * 9;
    const uint64_t t = s[1] << 17;
    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = rotl(s[3], 45);
    return result;
}

void bench_rng_seed(uint64_t seed)
{
    uint64_t x = seed;
    int i;
    current_seed = seed;
    for (i = 0; i < 4; i++) {
        s[i] = splitmix64(&x);
    }
}

uint64_t bench_rng_current_seed(void)
{
    return current_seed;
}

void bench_rng_save(bench_rng_state_t *st)
{
    int i;
    for (i = 0; i < 4; i++) {
        st->s[i] = s[i];
    }
    st->seed = current_seed;
}

void bench_rng_restore(const bench_rng_state_t *st)
{
    int i;
    for (i = 0; i < 4; i++) {
        s[i] = st->s[i];
    }
    current_seed = st->seed;
}

/* T1's feed (bench_rng.h): while set, randombytes serves exactly these bytes, in order, across one or more calls;
 * a call past the end is a harness error. */
static const uint8_t *feed_p;
static size_t feed_n, feed_used;
static unsigned feed_bad;

void bench_rng_feed(const uint8_t *p, size_t n)
{
    feed_p = p;
    feed_n = n;
    feed_used = 0u;
    feed_bad = 0u;
}

int bench_rng_feed_end(void)
{
    int ok = feed_used == feed_n && feed_bad == 0u;
    feed_p = 0;
    return ok;
}

int randombytes(uint8_t *out, size_t outlen)
{
    if (feed_p != 0) {
        size_t i;
        if (outlen > feed_n - feed_used) {
            feed_bad++;
            for (i = 0; i < outlen; i++) {
                out[i] = 0u;
            }
            return 0;
        }
        for (i = 0; i < outlen; i++) {
            out[i] = feed_p[feed_used + i];
        }
        feed_used += outlen;
        return 0;
    }
    /* Little-endian byte order on every target, so streams match across boards. */
    while (outlen > 0) {
        uint64_t r = next();
        int i;
        for (i = 0; i < 8 && outlen > 0; i++, outlen--) {
            *out++ = (uint8_t)(r >> (8 * i));
        }
    }
    return 0;
}
