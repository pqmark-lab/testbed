/*
 * e2s_seed.h - the seed hook of the ground server's wolfSSL build
 * (CUSTOM_RAND_GENERATE_SEED=e2s_seed, forced into every wolfSSL unit with
 * -include by ground/e2_server/Makefile). e2_server.c implements it from
 * --seed with a deterministic stream: TEST ONLY, never for real keys.
 */
#ifndef E2S_SEED_H
#define E2S_SEED_H

int e2s_seed(unsigned char *out, unsigned int sz);

#endif /* E2S_SEED_H */
