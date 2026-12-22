# firmware/harness: benchmark harness

The C code that runs on every board (and on the host) to measure the crypto
libraries. It has three parts:

- **`crypto_iface.h`**: one C interface for all libraries. Each library has
  an adapter (`adapter_<lib>.c`); a build links exactly one, chosen with
  `make LIB=...`.
- **`bench.h`**: measures one operation: cycle count, stack high-water mark
  and GPIO trigger. It reports the result as one CSV line.
- **`slip.h`**: SLIP framing for the FTDI data link, with a CRC-16 per
  frame (stage 9). It uses the same wire format and error policy as
  `emulator/slip.py`. No E1 run so far has used SLIP output (`SLIP=1`):
  E1 rows went over the UART as text, so adding the CRC changed no E1
  output and there is no CRC-less variant.

It builds and runs on the host, which checks the interface, the adapters
and the output format without hardware, and on the NUCLEO-L4R5ZI-P
(`firmware/l4r5zi/`) and NUCLEO-L552ZE-Q (`firmware/l552zeq/`). The Pico 2
is not built yet.

## Quick start (host, no hardware)

From this directory:

```sh
make LIB=pqclean host        # → build/harness/host-pqclean/harness_host
make LIB=pqclean run         # ML-KEM-768 and ML-DSA-65 once each, CSV on stdout
make LIB=mldsa_native ALGS=ML-DSA-87 host   # another parameter set (one per native build)
make test                    # C unit tests: SLIP, stack meter, CSV formatting, counter wrap
```

`harness_host [--seed N] [--iterations N] [--msg-bytes N] [--slip] [--no-header] [ALG...]`.
`--slip` writes every line as a SLIP frame, byte for byte what a board sends
over the FTDI link. It exits 0 only if every row has status `ok`. Run
`python -m pytest tests/harness` from the repo root to build it, decode its
SLIP output with the emulator's decoder, and check the schema against this
file.

| `LIB=`         | library                 | algorithms            | notes |
| -------------- | ----------------------- | --------------------- | ----- |
| `pqclean`      | `libs/PQClean` (clean)  | ML-KEM-512/768/1024, ML-DSA-44/65/87 | `impl=pqclean_c`; `pqclean_m4keccak` with `FIPS202=pqm4` |
| `mlkem_native` | `libs/mlkem-native`, C backend | ML-KEM-512/768/1024, one per build | KEM only |
| `mldsa_native` | `libs/mldsa-native`, C backend | ML-DSA-44/65/87, one per build | signatures only; adds `sign_mu` (external μ; ML-DSA-65 only before 2026-10-23) |
| `pqm4`         | `libs/pqm4`             | none yet              | stub; the real adapter is Cortex-M only |

`adapter_pqshield.c` is a documented stub for a commercially licensed
library. It is not part of any build; the file explains how to add it. If
you ask a build for an algorithm its library lacks, it emits a `setup` row
with status `unsupported` instead of skipping it silently.

`ALGS=` (default `ML-KEM-768 ML-DSA-65`) lists the algorithms a build
carries and a board image runs. PQClean compiles only the listed schemes;
the native libraries build one parameter set, the `ALGS` entry of their
family. A non-default `ALGS` is part of the build directory
(`build/harness/<board>-<lib>-ml-dsa-87/`), and
`ALGS="ML-DSA-87" scripts/e1_harness.sh run ...` names the run directory
after it. `make ... elf-path` prints the ELF for given settings.

External μ (`crypto_iface.h` v2): an adapter may fill `sig_mu` (compute
μ = SHAKE256(tr ‖ 0x00 ‖ 0x00 ‖ msg), not measured) and `sig_sign_mu`; the
suite then adds a `sign_mu` row after `verify`, replaying `sign`'s
randomness, and requires the identical signature. See
`orchestrator/schema.md`.

Boards: `l4r5zi` (NUCLEO-L4R5ZI-P, `firmware/l4r5zi/`) and `l552zeq`
(NUCLEO-L552ZE-Q, `firmware/l552zeq/`). `make BOARD=<board> LIB=<lib>
[ITERATIONS=N SEED=N MSG_BYTES=N SLIP=0|1 CLOCK=ref|nominal UART=vcp|ftdi]` builds
`build/harness/<board>-<lib>/harness_<board>.elf` (and its `.map`; `ALGS=`, see above), `flash`
programs it (`STLINK_SERIAL=` picks one ST-LINK when several are attached),
and `scripts/e1_harness.sh run <board> <lib>` builds, flashes and captures
a run into `data/raw/e1/` (`scripts/e1_harness.sh clockcheck <board>`
measures the core clock first). The run is fixed at build time
(`main_board.c`). `UART=vcp` (default) sends the output over the ST-LINK
virtual COM port, `UART=ftdi` over the board's header UART to the FTDI
Friend (`l552zeq` only so far: USART2 on PD5/PD6, build directory suffix
`-ftdi`; `docs/wiring_l552zeq.md`). `IDLE_MS=<ms>` makes the image idle
that long after its header, before the first operation, for the PPK2's
idle-current window; `ENERGY=1 scripts/e1_harness.sh run ...` builds with
`IDLE_MS=8000`, powers the MCU from the PPK2 and joins the energy per
operation into `energy.csv` (`orchestrator/energy.py`). `CLOCK=ref` (default) is 20 MHz with 0 flash wait states
on both boards, so cycle counts compare across them; `CLOCK=nominal` is the
L552's 110 MHz; `CLOCK=hsi16` (L552) runs from HSI16 with the PLL off, for
the idle-floor check only. `scripts/e1_harness.sh` builds L552 runs with
`UART=ftdi` by default, so every L552 cycle run has the same code layout.
Flags follow pqm4's benchmark builds (`-O3`,
`-ffreestanding`, full newlib) so cycle counts compare. Rows say
`impl=pqclean_c`: PQClean as shipped, with its portable C Keccak.
`FIPS202=pqm4` (LIB=pqclean only) is the cross-validation build that swaps
in pqm4's Keccak (`mupq/common/fips202.c` + `common/keccakf1600.S`, read from
`libs/pqm4`), i.e. what pqm4 calls `clean`; its rows say
`impl=pqclean_m4keccak`. Runs before the renaming said `clean` and
`clean_pqm4keccak`; see `orchestrator/schema.md`. `pico2` prints its
planned flags and stops: it needs a `firmware/pico2/` with `startup.c`,
`pico2.ld` and `platform.c`.

## Files

| file | role |
| ---- | ---- |
| `crypto_iface.h/.c` | algorithm descriptor (`crypto_alg_t`), adapter registry, `kem_*` / `sig_*` wrappers |
| `adapter_*.c` | one per library; each is compiled only when `-DCRYPTO_ADAPTER_<LIB>` is set |
| `bench.h/.c` | cycle counter (with 32→64-bit wrap extension), stack painting, trigger, CSV formatter, output (text or SLIP) |
| `bench_suite.h/.c` | the measurement sequence shared by all targets |
| `bench_rng.h/.c` | seeded `randombytes()` for all libraries (**not cryptographic**) |
| `bench_platform.h` | what a board provides: init, trigger pin, UART write, board name |
| `platform_host.c`, `main_host.c` | hosted platform and entry point |
| `main_board.c` | board entry point: run fixed at build time, `#end` trailer, optional clock check |
| `slip.h/.c` | SLIP (RFC 1055) encoder and incremental decoder, CRC-16/CCITT-FALSE per frame |
| `tests/` | C unit tests run by `make test` |

## The interface

```c
typedef struct crypto_alg {
    const char *name;          /* "ML-KEM-768" */
    const char *impl;          /* "pqclean_c", "c", "m4f", ... */
    crypto_kind_t kind;        /* CRYPTO_KIND_KEM or CRYPTO_KIND_SIG */
    uint8_t security_level;    /* NIST category */
    size_t pk_bytes, sk_bytes, ct_bytes, ss_bytes, sig_bytes;
    int (*kem_keypair)(...); int (*kem_encaps)(...); int (*kem_decaps)(...);
    int (*sig_keypair)(...); int (*sig_sign)(...);   int (*sig_verify)(...);
} crypto_alg_t;

const crypto_alg_t *crypto_find(const char *name);
int kem_keypair(const crypto_alg_t *, uint8_t *pk, uint8_t *sk);
int kem_encaps (const crypto_alg_t *, uint8_t *ct, uint8_t *ss, const uint8_t *pk);
int kem_decaps (const crypto_alg_t *, uint8_t *ss, const uint8_t *ct, const uint8_t *sk);
int sig_keypair(const crypto_alg_t *, uint8_t *pk, uint8_t *sk);
int sig_sign   (const crypto_alg_t *, uint8_t *sig, size_t *siglen, const uint8_t *m, size_t mlen, const uint8_t *sk);
int sig_verify (const crypto_alg_t *, const uint8_t *sig, size_t siglen, const uint8_t *m, size_t mlen, const uint8_t *pk);
```

Rules that every adapter follows:

- Signatures are detached. ML-DSA is the pure variant with an empty
  context string.
- A function returns 0 on success. Library error codes pass through
  unchanged; interface errors are `CRYPTO_ERR_*` (≤ -1000).
- Randomness comes only from `randombytes()` in `bench_rng.c`. It is
  xoshiro256** seeded from `--seed`, so keys, signatures, ML-DSA rejection
  loops, and therefore timings, can be reproduced from the seed. **It is a
  benchmark RNG, not a secure one.** Measurement firmware uses seeded
  deterministic randomness for reproducibility; byte counts are unaffected,
  and so is the timing of operations that do not depend on the random
  values (data-dependent ones such as ML-DSA signing measure reproducible
  samples of the same distribution). Production firmware must not do this:
  it must seed an approved DRBG from a hardware TRNG
  (`orchestrator/schema.md`, "Seeded randomness"). PQClean's `PQCLEAN_randombytes` is
  routed to it in `adapter_pqclean.c`.

To add a library, write `adapter_<lib>.c` filling `crypto_adapter`, then
add a `LIB=<lib>` block to the Makefile with its sources and include paths.

## What is measured

`bench_measure()` does the following around one call:

1. It paints `BENCH_STACK_PAINT_BYTES` of stack with a pattern.
2. It raises the trigger GPIO and reads the counter.
3. It runs the operation.
4. It reads the counter again and lowers the trigger.
5. It scans the painted region for the deepest overwritten word.

| counter (`counter` column) | target | unit | notes |
| --- | --- | --- | --- |
| `dwt_cyccnt` | Cortex-M4 / M33 | core cycles | 32-bit register, extended to 64 bits in software (below) |
| `riscv_mcycle` | RP2350 Hazard3 | core cycles | 64 bit |
| `clock_monotonic_ns` | host fallback | nanoseconds | WSL2 has no perf counters; host timings are indicative only |

- **DWT overflow.** `DWT->CYCCNT` wraps every 2^32 cycles (35.8 s at
  120 MHz), which SLH-DSA-s signing can exceed. `bench_cycext_update()`
  extends it to 64 bits. Every counter read, and every
  `bench_counter_poll()`, counts a wrap when the raw value is lower than at
  the previous update. `elapsed` is the 64-bit difference, and
  `counter_wraps` counts the wraps during the operation. Each board's
  `bench_platform_init()` starts SysTick, whose handler calls
  `bench_counter_poll()` (contract in `bench_platform.h`). This is exact as
  long as no 2^32 cycles pass without a read or a poll. A SysTick period of
  2^24 cycles or less guarantees that, and costs about 3 ppm of the measured
  cycles. If a board forgets the tick, wraps are lost silently, so check
  long operations against the PPK2 pulse width. `make test` drives a
  simulated 32-bit counter (`-DBENCH_COUNTER_SIM`, counter name
  `sim_cyccnt32`, test builds only) through the same code to check single
  wraps, multi-wrap operations with polling, wraps between operations, and
  the unpolled limit.
- **Stack accuracy.** The figure is measured from the top of the painted
  region, a few words below the caller's stack pointer. It can therefore
  read low by that frame overhead (tens of bytes).
- **Interrupts.** On a board, a SysTick interrupt that fires at the deepest
  point of an operation pushes its exception frame below it (up to 104 B
  with FP context), so a few iterations read up to 104 B high.
  `orchestrator/e1_summary.py` reports both: `stack_mode` is the figure to
  compare against pqm4 (on the L4R5ZI it equals pqm4's), and `stack_max` is
  the one to size a stack from, because E2/E3 firmware runs with interrupts
  live.
- **Saturation.** If the whole region is overwritten, the status is
  `stack_saturated` and the true depth is larger than the figure.
- **Buffers.** Inputs and outputs are static buffers, not stack, so the
  figure is the operation's own usage.
- **Calibration.** `make test` checks the meter against functions with a
  known stack depth.

`bench_suite.c` runs, per algorithm and iteration:

- KEM: `keypair`, `encaps`, `decaps`, `decaps_invalid`. After
  decapsulation it checks that both shared secrets match; otherwise the
  status is `mismatch`. `decaps_invalid` then decapsulates the same
  ciphertext with one bit of its last byte flipped (restored afterwards):
  FIPS 203 implicit rejection must return 0 and a key other than the
  encapsulated one, else `mismatch`. It times the rejection path (the FO
  re-encryption comparison fails) and draws no randomness.
- Signatures: `keypair`, `sign`, `verify`. After verification it checks,
  outside the measurement, that a signature with one bit flipped is
  rejected; otherwise `mismatch`. `sign` and `sign_mu` rows carry the
  signature's FNV-1a 64 (`out_fnv64`), computed after the measurement.

The signing attempts of the rejection loop are not counted on the board
(that would change the timed code): `replay/mldsa_attempts.c` (`make replay
ALGS=ML-DSA-<n>`, host) redraws the run's bytes from its seed and signs with
mldsa-native's deterministic API and its FINISH hook, and
`orchestrator/e1_attempts.py` keeps an iteration's count only if the
replayed signature's digest equals `out_fnv64`.

The RNG is re-seeded at the start of each algorithm. An algorithm's rows
therefore do not depend on which algorithms ran before it.

## CSV schema (version 4)

The same schema is mirrored in [`orchestrator/schema.md`](../../orchestrator/schema.md)
for the host side. `python -m pytest tests/harness` fails if the two
documents and the binary disagree.

- **Encoding.** One line per measured operation, plus a header line first.
  On a board with `SLIP=1`, each line is one SLIP frame (payload, then its
  CRC-16) on the FTDI link, with no trailing newline. On the host in text mode, lines end in `\n`.
- **Before the header.** A raw board capture may start with a few lines
  from the image that ran before the reset (the port is opened before
  flashing). Readers start at the header line.
- **Trailer.** A board run ends with one line `#end,<rows not ok>` after
  the last row. It is not a CSV row: parsers skip lines that start with `#`
  (the clock-check image prints `#clk,<k>` lines the same way).
- **Quoting.** Fields are never quoted. String fields are identifiers, and
  the formatter refuses commas, quotes and newlines in them.
- **History.** Version 5 (2026-11-20) appends `crc` (column 26, a CRC-16 of the row before it; checked by every parser). Version 4 (2026-10-23, stage 9e) appended `out_fnv64`
  (column 25) and the `decaps_invalid` op; columns 1-24 are unchanged.
  Version 3 (2026-10-19) appended `energy_mj` and `v_supply`
  (columns 23-24). The board always leaves them empty; `orchestrator/energy.py`
  fills them from the PPK2 in the run's `energy.csv`, and `serial.csv` stays
  as received. Columns 1-22 are unchanged, so a v2 reader that indexes them
  by name or position still works; v2 data (every run before fw of this
  change, and parse_pqm4.py's converted pqm4 data) stays valid. Version 2
  added `counter_wraps` (column 14), and `elapsed` became a 64-bit count for
  `dwt_cyccnt`. In version 1, `dwt_cyccnt` was reported modulo 2^32. No board
  produced version 1 data.
- **Supply.** Right after the header a board prints `#vdd,<mV>,<sum>,<n>,<cal>`: VDDA measured once at boot from the internal reference (`bench_platform_vdd_mv`; L552: ADC1 channel 0, 64 conversions, VREFINT_CAL at 0x0BFA05AA, DS12737 Table 15; about 0.5 % uncertainty). The ADC is off again before the first operation. The L4R5ZI and the host report 0 (not measured). `orchestrator/energy.py` uses the value for I·V·dt.
- **Window overhead.** After `#vdd`, the E1 timing images print
  `#bench_overhead,<n>,<min>,<median>,<max>` (since 2026-12-02): `bench_measure` around an empty operation, n = 31
  times, in counter units, the trigger held off so no pulse reaches the PPK2. It is a recorded diagnostic of the
  timed window's own cost; nothing is subtracted from any row with it.
- **Idle window.** An image built with `IDLE_MS=<ms>` prints `#idle,<ms>`
  after the header and spins for that long, trigger low, before the first
  operation (the PPK2's idle-current window).

Header line:

```
schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status,energy_mj,v_supply,out_fnv64,crc
```

| # | column | type | meaning |
| - | ------ | ---- | ------- |
| 1 | `schema` | int | CSV layout version, currently `4` |
| 2 | `board` | str | `host`, `l4r5zi`, `l552zeq`, `pico2` |
| 3 | `fw` | str | `git describe --always --dirty` of this repo at build time; `pqm4-<commit>` in converted pqm4 data |
| 4 | `lib` | str | adapter: `pqclean`, `mlkem_native`, `mldsa_native`, `pqm4` |
| 5 | `lib_commit` | str | pinned submodule commit (12 hex digits) |
| 6 | `impl` | str | implementation inside the library (allowed values in `orchestrator/schema.md`); empty on a `setup` row |
| 7 | `alg` | str | FIPS name: `ML-KEM-512`, `ML-KEM-768`, `ML-KEM-1024`, `ML-DSA-44`, `ML-DSA-65`, `ML-DSA-87`, ... |
| 8 | `level` | int | NIST security category; 0 on a `setup` row |
| 9 | `op` | str | `keypair`, `encaps`, `decaps`, `decaps_invalid` (decapsulation of the iteration's ciphertext with one bit of its last byte flipped: FIPS 203 implicit rejection), `sign`, `verify`, `sign_mu` (FIPS 204 external-μ signing of a precomputed μ, where the adapter provides it), or `setup` (the algorithm could not run) |
| 10 | `iter` | int | iteration index, from 0 |
| 11 | `seed` | int | RNG seed (unsigned 64-bit decimal); empty in converted pqm4 data (hardware TRNG, no seed) |
| 12 | `counter` | str | `dwt_cyccnt`, `riscv_mcycle` or `clock_monotonic_ns`; `pqm4_systick` (core cycles, SysTick + overflow interrupt) in converted pqm4 data |
| 13 | `elapsed` | int | duration of the operation, in the unit of `counter` (cycles or ns); a full 64-bit count, also for the 32-bit `dwt_cyccnt`. Empty on pqm4 stack-run rows |
| 14 | `counter_wraps` | int | times the 32-bit hardware counter wrapped (2^32) during the operation; already included in `elapsed`. Nonzero only for `dwt_cyccnt`; 0 for 64-bit counters |
| 15 | `stack_bytes` | int | stack high-water mark in bytes. Empty on pqm4 speed-run rows (pqm4 measures speed and stack in separate binaries) |
| 16 | `pk_bytes` | int | public key size |
| 17 | `sk_bytes` | int | secret key size |
| 18 | `ct_bytes` | int | KEM ciphertext size; 0 for signatures |
| 19 | `sig_bytes` | int | `sign` / `sign_mu` row: length of this signature; other signature rows: maximum length; 0 for KEMs |
| 20 | `msg_bytes` | int | message length for `sign` / `verify` / `sign_mu` (μ is computed from it); 0 otherwise |
| 21 | `rc` | int | return code of the operation (0 = success) |
| 22 | `status` | str | `ok`, `fail` (rc ≠ 0), `mismatch` (functional check failed), `stack_saturated`, `unsupported`, `buffer_too_small` |
| 23 | `energy_mj` | float | energy of the operation in mJ, Σ I·V·Δt over its trigger pulse (PPK2, MCU supply only); always empty as the board writes it, filled by `orchestrator/energy.py` in `energy.csv`; empty on `setup` rows |
| 24 | `v_supply` | float | supply voltage V used for `energy_mj`, in V: the MCU's own boot measurement from VREFINT (`#vdd` line) when the capture has one, else the PPK2 source-meter setpoint `3.300`; `ppk2.json` `v_supply_source` says which (`vrefint` / `setpoint`) and keeps both; empty where `energy_mj` is |
| 25 | `out_fnv64` | hex | `sign` / `sign_mu` row with status `ok`: FNV-1a 64 of the signature, 16 lowercase hex digits, so the host replay (`orchestrator/e1_attempts.py`) can check it rebuilt this signature; empty otherwise |
| 26 | `crc` | hex | every row, schema 5 (2026-11-20): `0x` and 4 lowercase hex digits, the CRC-16/CCITT-FALSE (`slip_crc16`) of the row's text before this field's comma. The host refuses a row whose CRC does not match (`orchestrator/rows.py`) and counts it in the manifest (`rows_refused`) and the summary; rows of schema 4 and earlier carry no check |

Energy is measured off the board. The PPK2 records the trigger pin, and the
n-th high pulse corresponds to the n-th data row (`setup` rows raise none);
`orchestrator/energy.py` joins the two and writes `energy_mj` and
`v_supply` (columns 23-24) into `energy.csv`.

## Host output (example)

This is `make LIB=pqclean run` on the development laptop (WSL2, gcc 15.2,
`-O2`, seed 1). Times are wall-clock nanoseconds and indicative only.

```
schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-KEM-768,3,keypair,0,1,clock_monotonic_ns,160620,0,10468,1184,2400,1088,0,0,0,ok
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-KEM-768,3,encaps,0,1,clock_monotonic_ns,127918,0,13652,1184,2400,1088,0,0,0,ok
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-KEM-768,3,decaps,0,1,clock_monotonic_ns,144899,0,14692,1184,2400,1088,0,0,0,ok
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-DSA-65,3,keypair,0,1,clock_monotonic_ns,281983,0,60944,1952,4032,0,3309,0,0,ok
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-DSA-65,3,sign,0,1,clock_monotonic_ns,2045245,0,79648,1952,4032,0,3309,32,0,ok
2,host,<fw>,pqclean,0586a824fc0d,clean,ML-DSA-65,3,verify,0,1,clock_monotonic_ns,231851,0,57696,1952,4032,0,3309,32,0,ok
```
