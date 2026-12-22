/* e2_prim.h - per-primitive timing of the E2 client's wolfCrypt code (e2_prim.c). */
#ifndef E2_PRIM_H
#define E2_PRIM_H

#include <stdint.h>

/* Time every primitive `iters` times, emitting #prim lines; the RNG is the
 * harness's seeded stream (TEST ONLY). Returns the number of rows not ok. */
unsigned e2_prim_run(unsigned iters, uint64_t seed);

#endif /* E2_PRIM_H */
