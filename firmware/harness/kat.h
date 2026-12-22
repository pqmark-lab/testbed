/*
 * kat.h - known-answer self-test through crypto_iface.h (kat.c). Not part
 * of the measurement: board images run it only when built with KAT=1.
 */
#ifndef KAT_H
#define KAT_H

#include <stddef.h>
#include <stdint.h>

/* Print the "#kat,..." lines for `vectors` seeds (seed, seed + 1, ...) of
 * each algorithm; returns the number of failed checks. */
unsigned kat_run(const char *const *algs, size_t n_algs, uint32_t vectors, uint64_t seed, size_t msg_bytes);

#endif /* KAT_H */
