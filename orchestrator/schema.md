# Data schemas consumed by the orchestrator

This file mirrors the formats that the other layers produce, as the host
side reads them. The authoritative definitions sit next to the code that
writes each format. `python -m pytest tests/harness` checks that the
harness section below matches `firmware/harness/README.md` and the binary.

## Harness results CSV (schema version 4)

Source: `firmware/harness/bench.c` (`bench_csv_header`, `bench_format_csv`);
authoritative description in [`firmware/harness/README.md`](../firmware/harness/README.md#csv-schema-version-3).

**Transport.**
- From a board built with `SLIP=1`: on the FTDI serial link, each CSV line
  is one SLIP frame (RFC 1055, a CRC-16 after the payload, no trailing
  newline). The first frame of a run is the header.
  Decode the stream with `emulator.slip.SlipDecoder`.
- From the host build: text lines, or SLIP with `harness_host --slip`.

**Parsing rules.**
- Start at the header line: a raw board capture may begin with a few
  lines from the image that ran before the reset.
- Lines starting with `#` are not rows: a board run ends with the trailer
  `#end,<rows not ok>`, which is also the capture terminator. Since
  2026-10-21 the header is followed by `#vdd,<mV>,<sum>,<n>,<cal>`: the
  supply measured at boot from VREFINT (VDDA = 3000 mV · cal · n / sum;
  mV = 0 where the board does not measure it, as on the L4R5ZI).
- Fields are never quoted.
- Split on `,` and check that the first field is `schema` (the header),
  `2`, `3` or `4`. If a data row has another schema number, stop: the layout
  changed. Version 5 (2026-11-20) appends `crc` (column 26, a CRC-16 of the row before it; checked by every parser). Version 4 (2026-10-23) appends `out_fnv64` (column 25, the
  signature digest of `sign` / `sign_mu` rows) and adds the
  `decaps_invalid` op; columns 1-24 are those of version 3. Version 3 appends `energy_mj` and `v_supply` (columns 23-24),
  empty as the board writes them and filled by `orchestrator/energy.py` in
  the run's `energy.csv`; columns 1-22 are those of version 2, so v2 data
  (runs before the bump, converted pqm4 data) is read the same way. Version 1 (no `counter_wraps`; `dwt_cyccnt` modulo 2^32) was
  only ever produced by host builds.
- Store the raw frames under `data/raw/<experiment>/` as received. Parse
  into `data/processed/` only.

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

**Allowed `impl` values** (the authoritative list).

| `lib` | `impl` | meaning |
| ----- | ------ | ------- |
| `pqclean` | `pqclean_c` | PQClean as shipped, with its portable C Keccak (`fips202.c`, heap-allocated contexts). What an integrator gets by dropping PQClean into firmware; the reference-C baseline in E1 |
| `pqclean` | `pqclean_m4keccak` | PQClean scheme code with pqm4's assembly Keccak (`FIPS202=pqm4`), i.e. what pqm4 calls `clean`. Cross-validation row against pqm4 `clean` |
| `pqm4` | `clean` | pqm4's own build of PQClean (pqm4 Keccak); converted pqm4 data only |
| `pqm4` | `m4f`, `m4fspeed`, `m4fstack` | pqm4's optimized implementations, names unchanged |
| `mlkem_native`, `mldsa_native` | `c` | portable C backend |

E1 tables carry three rows per algorithm on the L4R5ZI: `pqclean_c`,
`pqclean_m4keccak`, and pqm4's optimized `m4f` / `m4fspeed` / `m4fstack`.
`(pqclean_c − pqclean_m4keccak) / pqclean_c` is reported as the Keccak
share of each operation.

**Legacy labels.** Harness runs at fw `d8a9dfcb730c` wrote `impl=clean`
(now `pqclean_c`) and `impl=clean_pqm4keccak` (now `pqclean_m4keccak`).
Their raw CSVs are not edited; the run's `manifest.json` carries an
`impl_label_map` (`{"<as written>": "<current>"}`), and readers
(`orchestrator/e1_summary.py`) apply it before grouping. Processed CSVs
carry the current names.

**`sign_mu`.** FIPS 204 Algorithm 2, external-μ variant. The harness
computes μ = SHAKE256(tr ‖ 0x00 ‖ 0x00 ‖ msg, 64) for the row's message
outside the measurement, rewinds the RNG to where `sign` started (so
`sign_mu` draws the same `rnd` and follows the same rejection path), and
measures signing from μ. Status `ok` means the signature is byte-identical
to the same iteration's `sign`; otherwise `mismatch`. The RNG is then put
back, so a run with `sign_mu` has the same other rows as one without.
`sign` − `sign_mu` per iteration is the cost of computing μ. In E1 only
mldsa-native provides it (`signature_extmu`): ML-DSA-65 since 2026-10-19,
ML-DSA-44 and -87 since 2026-10-23.

**Signing attempts (`attempts.csv`, `attempts.json` in an E1 run directory).**
`orchestrator/e1_attempts.py`, run by `scripts/e1_harness.sh` before the
manifest, replays each ML-DSA set of the run on the host
(`firmware/harness/replay/mldsa_attempts.c`) and writes one row per `sign`
iteration: `alg,iter,attempts,board_fnv64,replay_fnv64,match`, where
`attempts` is the number of rejection-loop iterations of that signature and
`match` is `yes` when the replayed signature's FNV-1a 64 equals the board
row's `out_fnv64`, `no` when it differs, `no_board_digest` when the sign row
is not `ok`. Only `yes` rows are counted. `attempts.json`: per alg `n`,
`matched`, `mismatched`, `mean_attempts`, the replay command and binary
sha256, and the mldsa-native commit.

**Converted pqm4 data.** `orchestrator/parse_pqm4.py` writes pqm4's own
benchmark output (raw under `data/raw/e1/<board>/pqm4/<commit>/`) in this
schema, so both sources load the same way: `lib` = `pqm4`, `impl` =
pqm4's implementation name (`clean`, `m4f`, `m4fspeed`, ...), `fw` =
`pqm4-<commit>`, empty `seed`, `counter` = `pqm4_systick`. Speed and stack
come from separate pqm4 binaries, so a row carries `elapsed` or
`stack_bytes`, never both. pqm4 signs with `crypto_sign` (attached) and
verifies with `crypto_sign_open`, over a 59-byte message. Code size, which
is per implementation, goes to a sidecar `<board>_pqm4_<commit>_size.csv`
(`impl, alg, text, data, bss, total`).

**Analysis notes.**
- **Units.** Treat `elapsed` as cycles only when `counter` is
  `dwt_cyccnt` or `riscv_mcycle`.
- **DWT wrap.** The hardware `dwt_cyccnt` wraps at 2^32 cycles. The
  harness extends it to 64 bits, so `elapsed` is already the full count, and
  `counter_wraps` says how many wraps it absorbed. A large `counter_wraps`
  is normal for SLH-DSA-s; do not add 2^32 × `counter_wraps` again. The
  extension relies on the board's SysTick poll. As a sanity check for
  operations longer than 2^32 cycles, compare `elapsed` / f_cpu with the
  PPK2 pulse width.
- **Energy (E1/E3).** The n-th high pulse on the PPK2 trigger channel (D0)
  corresponds to the n-th data row of the same run. `setup` rows raise no
  pulse. `energy_mj` is the total energy over the pulse at `v_supply`; the
  run's `energy_segments.csv` adds the dynamic energy (total − `idle_ma` ×
  V × pulse width, `idle_ma` from the run's manifest `energy` block), the
  pulse width and lost PPK2 samples. A run of N rows has 2N trigger edges.
- **Reproducibility.** A row is identified by
  `(board, fw, lib, lib_commit, impl, alg, op, iter, seed)`. Rerunning the
  same firmware with the same seed reproduces the random inputs exactly.

## E1 summary CSV

Source: `orchestrator/e1_summary.py`, written as
`data/processed/e1/<name>.csv` (default `e1_summary.csv`; the 2026-10-18
L4R5ZI-only version was `l4r5zi_summary.csv`, without the columns after
`stack_max` and without `board`), one row per
`(board, lib, impl, alg, op)` over `status = ok` rows:

```
board,lib,impl,alg,op,n,median,mean,sem,min,max,stack_mode,stack_max,clock_hz,clock_measured,median_ms,ratio_ref,flash_scheme,flash_fips202,keccak,energy_mj_ref,energy_mj_nominal,p99
```

- `n`, `median`, `mean`, `sem`, `min`, `max`: over `elapsed`, in the
  unit of `counter`. Empty for groups with stack figures only (pqm4 stack
  runs).
- `stack_mode`: the most frequent `stack_bytes`, the operation's own depth.
  This is the figure comparable with pqm4.
- `stack_max`: the largest `stack_bytes`, including iterations where an
  interrupt frame landed at the deepest point. This is the figure to size a
  stack from, since E2/E3 firmware runs with interrupts live.
- `clock_hz`: the board's core clock used for `median_ms`; the measured
  value (`orchestrator/clockcheck.py`, via the run's `manifest.json` or
  `--clock-check`) when `clock_measured` = 1, the nominal one when 0.
- `median_ms`: `median` / `clock_hz`, in milliseconds.
- `ratio_ref`: `median` / the median of pqm4's optimized implementation on
  the L4R5ZI for the same operation (`m4f` for ML-DSA, `m4fspeed` for
  ML-KEM, which has no `m4f`); empty when no pqm4 run of that parameter set
  is among the inputs.
- `flash_scheme`: flash bytes of the algorithm's own code and constants,
  without FIPS202 / Keccak (`orchestrator/flash_size.py`, from the linker
  map after `--gc-sections`); for pqm4, the `.text` of its size benchmark.
- `flash_fips202`: flash bytes of the FIPS202 / Keccak code linked for it
  (shared by all algorithms in a PQClean build); empty for pqm4.
- `keccak`: which Keccak the build uses (the long form is in the run's
  `manifest.json`, `keccak`).
- `energy_mj_ref`, `energy_mj_nominal`: median *total* energy per operation
  in mJ at CLOCK=ref (20 MHz) and CLOCK=nominal (110 MHz), from `--energy`
  runs (`orchestrator/energy.py`) of the same (board, lib, impl, alg, op);
  empty when there is none. (The 2026-10-19 pilot summary had one column,
  `energy_mj`, = today's `energy_mj_ref`.) Energy runs are
  separate from the cycle runs (fewer iterations, idle window) and never
  feed `n`, `median`, ...; the dynamic energy is only in the markdown/JSON
  `energy` section.
- `p99`: 99th percentile of `elapsed`, nearest rank (the smallest value
  with at least 99 % of the samples at or below it); added 2026-10-23.

`<name>.json` (same source) carries the same content as data: `groups`
(one object per CSV row, same field names, numbers unformatted, null for
empty), and one key per markdown section: `per_algorithm`,
`pqm4_vs_published`, `pqclean_vs_pqm4_clean`, `across_boards`,
`native_vs_pqclean_c`, `external_mu` (`sign` vs `sign_mu` medians and the
paired per-iteration μ cost), `sign_attempts` (ML-DSA `sign` / `sign_mu`:
mean and p99 cycles, mean signing attempts over the matched replay rows,
against the stage 9e reference), `measured_peak_stack` (stack_max per op
and the secret key's seed / expanded size), `ram_stack_plus_buffer` (peak
stack + the registry `membuf_bytes` work buffer, for a library that has one),
`cycles_by_clock` (harness runs at a non-ref clock, `--harness-clock`: median
cycles there vs the same build at CLOCK=ref, sign mean / p99 / attempts),
`keccak_share`, `energy` (one object per
(board, lib, impl, alg, op, sysclk_hz): median cycles and ms, total and
dynamic energy, nJ/cycle, idle_ma) and `energy_clock_ratio`; plus `inputs`,
`reference` and `clock`.

A run whose own `e1_attempts` failed (exit status in its manifest notes) may
have its attempts recomputed later into `data/processed/e1/attempts/<run>/`
(`e1_attempts --out-dir`; `attempts.json` `recovered_from` names the run and
its serial.csv SHA-256); e1_summary reads that copy when the run directory
has none.

A run's `manifest.json` may carry `algs` (the image's ALGS) and
`unsupported` (`{alg: reason}`) when a parameter set cannot run on a board:
the image does not link (RAM) or an operation's stack exceeds the painted
region. Nothing is shrunk to make it fit.

## Emulator frame log

Source: `emulator/framelog.py`; authoritative description in
[`emulator/README.md`](../emulator/README.md#logs).

- **Columns:** `timestamp,direction,length,action,queue_delay_ms`.
- **`action`:** one of `forward`, `drop`, `oversize`, `drop_queue_full`, `crc_drop` (a serial frame that failed its SLIP CRC-16; `length` includes the CRC).
- **Sidecar:** each log has a `<log>.meta.json` next to it with the seed,
  profile SHA-256, versions and run summary.
- **Trial markers (stage 9):** `trial_start` / `trial_end` rows mark the E2
  client's trials; `flushed` rows are frames still in flight at a trial
  start, never delivered.
- **Per-trial log `<log stem>_trials.csv`:** a row when a trial starts (`end` = `open`, counters empty) and its complete row when it ends, so a killed run keeps every trial's link; readers take the last row per trial. Per trial: the link at
  trial start (`pass_phase_s`, `rate_bps`, `delay_ms`, `p_loss_*`, `mode`,
  `loss_seed`) and the trial's frame counts including `up_crc_drop` and
  `crc_drop_down`; columns in [`emulator/README.md`](../emulator/README.md#trials-and-the-pass-phase).

## Seeded randomness

All measurement firmware and the E2 ground server use **seeded,
deterministic randomness, for reproducibility**:
- **E1 harness:** `randombytes()` is xoshiro256** seeded from `SEED` (`firmware/harness/bench_rng.c`), re-seeded at the start of each algorithm.
- **E2 client:** wolfSSL's DRBG seed comes from that stream, seeded with `SEED + trial` (`CUSTOM_RAND_GENERATE_SEED = e2_seed`, `firmware/e2_client/user_settings.h`).
- **Ground server:** the same, from `--seed`, which the controller sets to `SEED + trial` (`CUSTOM_RAND_GENERATE_SEED = e2s_seed`, `ground/e2_server`).
- **Link emulator:** its loss draws are seeded too (`link_seed`, `loss_seed`).
- **Exceptions:** pqm4's own firmware reads the hardware TRNG (empty `seed`). wolfSSL's example server (`server_impl` `example`) reads the OS RNG, so those runs are not reproducible from a seed.

What this does and does not change:
- **Wire bytes:** sizes, formats and message sequences are those of the stack with any RNG. Only the random values inside them (key shares, nonces, randoms) are fixed by the seed.
- **Timing:** operations whose running time does not depend on the random values (ML-KEM, X25519, AES-GCM, signature verification) are unaffected. Where it does (ML-DSA signing's rejection loop, ECDSA nonce generation), the seed selects which samples of the same distribution are measured, reproducibly; it does not bias them.
- **Security:** none. This breaks the requirement for an approved, unpredictable RBG (RFC 8446 Appendix C.1; FIPS 203 §3.3, FIPS 204). With the same seed and a different transcript, the server's ECDSA nonce can repeat and reveal its signing key; the test keys are public anyway (`references/README.md`).
- **Production:** production firmware must not do this. It must seed from a hardware TRNG / approved entropy source and use an approved DRBG.

## E2 rows (`e2.csv`, E2 schema version 6)

A separate schema, not a version of the harness CSV. Each row is one trial
of the E2 client (`firmware/e2_client`). A trial is:
1. a DTLS 1.3 handshake as client;
2. one 64-byte application record and its echo;
3. close.

`orchestrator/e2_capture.py` writes the rows from the client's `e2_raw`
lines (below), adding what only the host knows. One file per run directory:
`data/raw/e2/<board>/wolfssl/<commit>/<run>/e2.csv`, with `e2_flights.csv`,
`e2.json` and `manifest.json` beside it.

Header line:

```
e2_schema,run_id,cell,profile,seed,trial,result,handshake_ms,flights,bytes_up,bytes_down,datagrams_up,datagrams_down,fragments,retransmissions,peak_stack,peak_heap,flash,crypto,cookie,round_trips,rto_ms,retrans_rn,server_mode,tags,board,fw,lib,lib_commit,kex,auth,mtu,link_seed,err,app_ms,total_ms,handshake_counts,counter,clock_hz,timeouts,retx_datagrams,retx_bytes,rx_dropped,rx_overruns,flight_overflow,stack_saturated,heap_failures,static_ram,server_start_utc,server_stop_utc,hs_result,app_result,app_retries,crc_drop_up,crc_drop_down,trial_phase,pass_phase_s,rate_bps_start,loss_seed,throttle,server_impl,server_rto_ms,server_retrans_rn,server_result,server_hs_ms,server_timeouts,server_retransmissions,server_retx_datagrams,server_sessions,server_margin_ms,server_late
```

**Stage 8 columns, in its order:**

| Column | Meaning |
| --- | --- |
| `e2_schema` | `6`. Version 6 (2026-11-16) adds `server_margin_ms` and `server_late`; earlier rows lack them, and readers take them from the run's `e2.json` `server_margin` (`by_trial_ms`, `flagged_trials`). Versions 1-3 lacked the version-4 columns (below). Version 1 (stage 8) lacked `crypto`, `cookie`, `round_trips`; readers take them as `generic`, `on` and the count from `e2_flights.csv`. Versions 1-2 lacked the version-3 columns; readers take them as `1000`, `3`, `shared`, empty |
| `run_id` | the run directory's name (`<stamp>_cell<c>_<profile>_fw<fw>`) |
| `cell` | `a`..`h`: (a) X25519MLKEM768 + ECDSA P-256, (b) + ML-DSA-44, (c) + ML-DSA-65, (d) ML-KEM-768 + P-256, (e) X25519MLKEM768 + PSK, (f) X25519 + P-256, (g) ML-KEM-768 + PSK, (h) ML-KEM-768 + ML-DSA-44 |
| `profile` | link emulator profile (`emulator/profiles/<profile>.yaml`); `direct` when no emulator sits in between |
| `seed` | client RNG seed of this trial: the image's `SEED` + `trial` (TEST ONLY, see `user_settings.h`) |
| `trial` | 0-based, within the run |
| `result` | `ok`, `hs_fail`, `app_fail`, `app_timeout`, `echo_mismatch`, `setup_fail`, `stack_saturated` |
| `handshake_ms` | from just before the client key share is generated (`wolfSSL_UseKeyShare()`) to `wolfSSL_connect()` returning; `handshake_counts` / clock. Runs at fw before 2026-10-20 22:00 UTC (fw c2ac6c5, d055818, 8f0d979) started at `wolfSSL_connect()` and so left out key-share generation, except in cell (e) |
| `flights` | handshake flights. A flight is a run of datagrams in one direction, and a change of direction starts the next. Includes the server's ACK of the client Finished when it comes before `wolfSSL_connect()` returns. |
| `bytes_up`, `bytes_down` | DTLS datagram payload bytes during the handshake, client to server and back. Excludes SLIP framing and UDP/IP headers; includes retransmissions. |
| `datagrams_up`, `datagrams_down` | datagrams during the handshake |
| `fragments` | DTLS records during the handshake, both directions. Each handshake fragment travels in a record of its own, so this counts the fragments; ACK records are included. |
| `retransmissions` | client retransmission rounds: receive timeouts after which the client sent again |
| `peak_stack` | bytes, paint method over the whole trial (`bench_measure`, `firmware/harness/bench.h`) |
| `peak_heap` | bytes requested from the allocator hooks at their peak (`e2_alloc.c`); excludes malloc overhead |
| `flash` | image bytes in flash: `.text` (code + constants), `.ARM.exidx` and the `.data` load image |

**Added in version 2 (stage 8b):**

| Column | Meaning |
| --- | --- |
| `crypto` | `generic` (portable C: CURVE25519_SMALL, SP math small, C ML-KEM/Keccak) or `asm` (SP Cortex-M assembly for P-256, Thumb-2 assembly for Curve25519, ML-KEM, Keccak, SHA-2, AES); `firmware/e2_client/user_settings.h`, from the board's banner |
| `cookie` | `on`: the server sends a HelloRetryRequest with a cookie (wolfSSL's DTLS 1.3 server default); `off`: `wolfSSL_disable_hrr_cookie()` (ground server `--cookie off`, example server `-J n`) |
| `round_trips` | round trips until `wolfSSL_connect()` returned: handshake-phase server flights that answer a client flight (an up-to-down change of direction). Over `ideal`: 3 with the cookie, 2 without (cell (e): 3 either way, its CH1 carries no key share) |

**Added in version 3 (stage 8c):**

| Column | Meaning |
| --- | --- |
| `rto_ms` | the client's DTLS initial retransmission timeout, `wolfSSL_dtls_set_timeout_init()` (whole seconds; Makefile `RTO_MS`, default 1000 as shipped), from the banner. The ground server (stage 9) uses the same value (`server_rto_ms`); the example server always uses wolfSSL's default (1 s): it has no option for it |
| `retrans_rn` | `DTLS13_RETRANS_RN_SIZE` of the client image: record numbers remembered per retransmitted DTLS 1.3 message (Makefile `RETRANS_RN`, 3 as shipped, 16 or 255; `docs/wolfssl_ack_loop.md`), from the banner |
| `server_mode` | `per_trial`: a fresh example-server process per trial (`orchestrator/e2_servers.py`, `server.csv` beside the rows); `shared`: one server for the whole run (before stage 8c) |
| `tags` | run tags, `;`-separated. `allow_rto_collapse`: the run was allowed although one MTU-sized datagram takes more than RTO/2 on the profile's slowest rate (`emulator.profile.rto_collapse`) |
| `server_start_utc`, `server_stop_utc` | when this trial's server was started and stopped (`server_mode` per_trial; empty otherwise) |

**The rest:**

| Column | Meaning |
| --- | --- |
| `board`, `fw`, `lib`, `lib_commit` | as in the harness CSV; `lib` = `wolfssl`, `lib_commit` = `<tag>-<commit>` |
| `kex`, `auth` | named group (`X25519MLKEM768`, `ML-KEM-768`, `X25519`) and server authentication (`p256`, `mldsa44`, `mldsa65`, `psk`) |
| `mtu` | `wolfSSL_dtls_set_mtu()` on both sides |
| `link_seed` | the emulator's `--seed` (loss pattern) |
| `err` | wolfSSL error code when `result` is not `ok` |
| `app_ms` | handshake end to the echo's last byte |
| `total_ms` | the whole trial: context setup, handshake, echo, close, free. This is the span of the trigger pulse. |
| `handshake_counts`, `counter`, `clock_hz` | the raw count, its counter (`dwt_cyccnt`, or `clock_monotonic_ns` on the host) and the frequency used: the measured core clock from the clock check, or 1e9 for ns |
| `timeouts` | receive timeouts seen by the client's I/O callback |
| `retx_datagrams`, `retx_bytes` | what the client sent after a timeout |
| `rx_dropped` | datagrams the link discarded: corrupt SLIP, too long |
| `rx_overruns` | bytes lost below the framing: UART overrun or a full receive ring |
| `flight_overflow` | datagrams that found no free flight slot (96 slots per trial); per-flight detail is incomplete when > 0 |
| `stack_saturated` | 1 if the painted region was used up, so `peak_stack` is a lower bound |
| `heap_failures` | allocations that returned NULL |
| `static_ram` | `.data` + `.bss` of the image |

**Version 4 (stage 9):**

| Column | Meaning |
| --- | --- |
| `hs_result` | `ok` once `wolfSSL_connect()` succeeded; `hs_fail` or `setup_fail` otherwise |
| `app_result` | `ok` (echo matched), `timeout`, `fail`, `mismatch`, or `none` when the handshake did not complete. `result` stays the trial's overall outcome (`ok` only if both are). Rows from raw version 1 get both from `result` |
| `app_retries` | copies of the application record sent after the first (at most 3, every `rto_ms`; 0 before stage 9) |
| `crc_drop_up` | frames from the board that failed their SLIP CRC at the emulator during this trial (`link_trials.csv` `up_crc_drop`) |
| `crc_drop_down` | frames from the emulator that failed their CRC at the board during this trial (the client's `rx_crc_dropped`) |
| `trial_phase` | the emulator's phase mode (`restart`, `seeded`, seconds, `continuous`; `emulator/trials.py`) |
| `pass_phase_s`, `rate_bps_start` | seconds into the pass schedule and the link rate when the trial's marker arrived |
| `loss_seed` | the loss models' seed for the trial: `seed:trial` (reseeded per trial), or `seed` (continuous) |

**Version 5 (2026-10-25):**

| Column | Meaning |
| --- | --- |
| `throttle` | `on` if the client image keeps wolfSSL's DTLS 1.3 resend throttle (`DTLS13_MIN_RTX_INTERVAL`, 1000 ms, in `Dtls13RtxSendBuffered`), `off` if it was built with `NO_ASN_TIME`, which compiles the throttle out (Makefile `THROTTLE`, `firmware/e2_client/user_settings.h`), from the banner. Rows before version 5 are `off`: every E2 client image before 2026-10-25 had `NO_ASN_TIME` |

| `server_impl` | `e2_server` (ours, `ground/e2_server`) or `example` (wolfSSL's example server, `SERVER=example`) |
| `server_rto_ms`, `server_retrans_rn` | the server's initial DTLS timeout and retransmission window, from its banner; `1000` / `3` for the example server (wolfSSL's defaults) |
| `server_result` | the server's session outcome: `ok` (echo sent, close_notify received), `hs_fail`, `app_fail`, `app_idle_after_echo` (no close_notify before its DTLS timeouts ran out), `stopped_hs`, `stopped_app`, `stopped_after_echo` (SIGTERM at the end of the trial, in that phase), `closed_no_data`, `setup_fail` |
| `server_hs_ms` | server side: first datagram of the session to `wolfSSL_accept()` returning (host clock) |
| `server_timeouts`, `server_retransmissions`, `server_retx_datagrams` | as the client's `timeouts`, `retransmissions`, `retx_datagrams`, on the server |
| `server_sessions` | sessions the trial's server opened (more than 1: a stray datagram after the session, or a failed one) |
| `server_margin_ms` | how long before the trial's first datagram its server was ready, ms (server.csv `ready` against link_trials.csv `t_s` from the emulator's `started_utc`: one clock, the ground's); negative: ready after it. Empty without those inputs |
| `server_late` | `1` when `server_margin_ms` < 100 (`e2_capture.SERVER_MARGIN_FLAG_MS`): the trial's first ClientHello met the previous trial's server (the controller's late swap, 2026-11-05 to 2026-11-16). Not a valid duration sample; a failure on it is a knock-on failure (the ruling, 2026-11-16). `0` otherwise; empty without a margin |

Columns from `link_trials.csv` are empty for runs before stage 9; the
`server_*` columns are empty before stage 9 and for runs without
`server.csv`. With several sessions in one trial, the server columns
describe the last one that finished a handshake (else the last one).

**`e2_server_flights.csv`** (own server only): one row per server-side flight,
`run_id,cell,profile,trial,session,idx,phase,dir,datagrams,bytes,records,t_first_ms,t_last_ms`;
`dir` `up` is client to server as in `e2_flights.csv`; times from the
session's first datagram (host `CLOCK_MONOTONIC`).

**Server retransmissions:** with the own server (stage 9) they are the
server's own count (`server_retransmissions`, `server_retx_datagrams`). With
the example server they are not identified one by one (their records are
encrypted); they show as extra `bytes_down` / `datagrams_down` against the
same cell over `ideal`, and in the emulator's frame log.

**`e2_flights.csv`:** one row per flight. Columns are
`run_id,cell,profile,trial,idx,phase,dir,datagrams,bytes,records,t_first_ms,t_last_ms`.
- `phase`: `hs` or `app`.
- `dir`: `up` or `down`.
- Times are from handshake start to the flight's first and last datagram.

### Per-primitive timing (`prim.csv`)

`scripts/e2_run.sh prim` (image `PRIM=1`, `firmware/e2_client/e2_prim.c`) times each wolfCrypt call alone, PRIM_ITERS times, and `orchestrator/e2_prim.py` writes `prim.csv`:
`crypto,prim,iter,counter,elapsed,ms,rc,status`. `prim` is one of `x25519_keygen`, `x25519_shared`, `p256_verify` (digest precomputed), `mlkem768_keygen`, `mlkem768_encaps`, `mlkem768_decaps`, `mldsa44_verify`, `mldsa65_verify` (32-byte message, empty context). Every result is checked (`status` `fail` otherwise). `--compare` gives `data/processed/e2/e2_prim.{md,csv,json}`: the median per primitive for each variant and their ratio.

### The client's lines (`e2_raw`, version 2)

The board prints these on its VCP; the host build prints them on stdout:

```
#e2_client,board=l552zeq,fw=...,wolfssl=5.9.4,crypto=asm,cell=a,clock_hz=110000000,baud=115200,mtu=1400,heap_capacity=...,stack_paint=65536,rto_ms=1000,retrans_rn=3,throttle=off
e2_raw_schema,board,fw,lib,lib_commit,cell,kex,auth,mtu,seed,trial,counter,result,err,total,handshake,app,flights,bytes_up,bytes_down,datagrams_up,datagrams_down,records_up,records_down,app_bytes_up,app_bytes_down,timeouts,retx_rounds,retx_datagrams,retx_bytes,rx_dropped,rx_overruns,flight_overflow,peak_stack,stack_saturated,peak_heap,heap_allocs,heap_failures,hs_result,app_result,app_retries,rx_crc_dropped
#flight_header,trial,idx,phase,dir,datagrams,bytes,records,t_first,t_last
#flight,<trial>,<idx>,hs|app,up|down,...      one per flight, before its trial's row
2,l552zeq,...                                  one per trial (version 1 rows: no last four fields)
#end,<trials not ok>
```

- **Raw times:** `total`, `handshake`, `app`, `t_first` and `t_last` are in counter units.
- **Flight times:** `t_*` are relative to handshake start.

## E2 summary (`data/processed/e2/e2_summary.{csv,md,json}`)

`orchestrator/e2_summary.py` makes one row per (board, cell, profile, MTU,
baud, crypto, cookie, rto_ms, retrans_rn, server_mode, tags, server_impl, server_rto_ms, server_retrans_rn, trial_phase, throttle, campaign), from exactly one run (no pooling). `campaign` is the run's campaign (manifest `campaign` block), empty for a plain run (since 2026-10-27): two campaigns that repeat a setting keep one row each; a plain run whose settings a campaign run repeats goes to the appendix as superseded. Client-only and both-sides RTO / window runs are separate groups (`server_rto_ms`, `server_retrans_rn`; `1000` / `3` for the example server). `baud` comes from the board's
banner in the run's `e2.json`; it is empty for host runs. Rows before
stage 9 take `server_impl` `example` and `trial_phase` `continuous`.

Columns:
- **Validity:** a run is left out when its manifest says `"valid": false` (E2 runs since 2026-10-21: `valid_reason` says why) or when `data/run_validity.csv` marks it false. That ledger (`run_id,valid,reason,tags,decided`) covers runs whose manifests predate the field, since `data/raw` is never edited; its `tags` are added to the run's (e.g. `truncated`). Excluded runs are listed with their reason in an appendix of `e2_summary.md` and under `excluded` in the JSON.
- **Trials:** `trials`, `ok` (handshake and echo), `hs_ok` (handshake completed, whatever the echo did), `app_ok` (echo returned).
- **`rate_bps_start`:** the link rate at trial start: one value when every trial started at the same rate (per-trial pass phase), else min-max; empty before stage 9.
- **Handshake time:** `handshake_ms_median` / `_min` / `_max` over every completed handshake (`hs_ok` trials), whatever the echo did. Before 2026-10-21 it was over `ok` trials only.
- **`round_trips`:** median over ok trials.
- **Medians over ok trials:** `flights`, `bytes_up`, `bytes_down`, `datagrams_*`, `fragments`.
- **`flight_bytes`:** the median bytes of each handshake flight, `u` = up, `d` = down. It reads `varies` when trials differ in their flight sequence (loss).
- **Sums over all trials:** `retransmissions`, `timeouts`, `app_retries`, `server_retransmissions`, `crc_drop_up`, `crc_drop_down` (empty when the runs predate the column).
- **Maxima:** `peak_stack`, `peak_heap`.
- **Image:** `flash`, `static_ram`.
- **Provenance:** `fw`, `lib_commit`, `run_id`.

### Per-trial servers (`server.csv`)

Columns `trial,event,utc,t_s,pid,rc,note`, written by `orchestrator/e2_servers.py` while the run goes on (`--server own`, ground/e2_server, since stage 9; `example` before):
- **`event`:** `start` (process spawned), `ready` (its UDP port bound; `note` gives how long that took), `stop` (SIGTERM after the trial's `e2_raw` row appeared; `rc` is its exit status).
- **`t_s`:** seconds since the controller started.
- **Per trial:** `server_t<NN>.log` holds that server's output.

## E2 link cost per trial (`data/processed/e2/e2_link.{csv,md}`)

`orchestrator/e2_link.py` cuts each run's `link.csv` into trials at the per-trial server stops (`server.csv`; runs with one shared server are refused), so it counts datagrams the client's 96-slot flight table misses. One row per trial:
- **Identity:** `run_id`, `cell`, `profile`, `rto_ms`, `retrans_rn`, `cookie`, `trial`, `result`, `handshake_ms` (from `e2.csv`).
- **`pass_t_s`, `pass_phase_s`, `rate_bps`:** the trial's start in seconds after the link started (its marker since stage 9, else its first frame), the pass schedule's time then (stage 9: the per-trial phase; empty before), and the data rate at that moment.
- **`link_up`, `link_down`:** datagrams offered to the link per direction; **`link_drops`:** those not forwarded, both directions.
- **`finished_up`:** up datagrams of the client Finished's size (`--finished-bytes`, 82 B with TLS13-AES256-GCM-SHA384 in every cell), the first copy included. The Finished/ACK loop of `docs/wolfssl_ack_loop.md` shows here and not in `retransmissions`.
- **`client_retx`, `timeouts`:** `e2.csv` `retransmissions` (timer-driven rounds) and `timeouts`.

## The second ClientHello's first fragment (`data/processed/e2/e2_ch2_first_fragment.{csv,md}`)

`orchestrator/e2_ch2_first_fragment.py` reads the `link.csv` and `e2.csv` of every E2 run directory the data bundle's run index names (built from `release/sources/1.0.json`). One row per `e2.csv` row:
- **Identity:** `run_id` (the run directory), `trial`, `cell`, `profile`, `mtu`, `kex`, `cookie`, `result` (from `e2.csv`).
- **`status`, `reason`:** `counted` (an ML-KEM group, the cookie on, a second ClientHello in more than one datagram), or `left_out` with the reason.
- **`ch2_datagrams`, `copies`, `pattern`:** datagrams in the first copy of the second ClientHello, copies offered before the server's answer, and each copy's datagrams as `f` (forwarded) or `d` (dropped), copies separated by `|`.
- **`first_fragment_copy`:** the first copy (0-based) whose first datagram was forwarded; **`first_fragment_lost`:** 1 when the first copy's was dropped.
- **`answered_without_first_fragment`:** 1 when the server answered before any copy had delivered the first fragment.
- **`earlier_fragments_unused`:** 1 when the copies up to and including `first_fragment_copy` had together delivered every fragment and the server answered more than 0.2 s after that copy's last delivery (offer time plus queue delay), that is, after a further copy.

## Campaign runs (`orchestrator/run.py`)

A run made by the campaign runner lives in segment directories `<run_id>-s<NN>` (run_id = `<campaign>-<commit7>-<index>`), each a complete run directory of `scripts/e2_run.sh` / `scripts/e1_harness.sh`, with:
- **`segment.json`:** `campaign, commit, file_sha256, run_id, segment, index, first_trial, image_sha256`, written before the capture.
- **The manifest's `campaign` block:** the same keys.
- **E2 segments:** carry trials `first_trial..trials-1`, or fewer if interrupted. The run's rows are the union over its segments, and each trial appears in exactly one segment. A partial segment's manifest says `"valid": true` with `valid_reason` "campaign segment, partial: …" (its rows are complete trials).
- **E1 segments:** a run's data are its last segment that completed (`#end`, capture exit 0). Earlier segments are kept as captured (an interrupted one holds an `INTERRUPTED` note).

## Results index (`data/index.sqlite`, `orchestrator/index.py`)

The index is git-ignored and rebuilt from `data/raw` on every call, so it is never the record. The summaries are derived through it by rules, not hand-kept input lists:
- **Which runs:**
  - every E2 board run with an `e2.csv` (a `data/processed/e2/reparsed/<run>/` copy replaces its raw `e2.csv`);
  - E1 harness runs (`serial.csv`) and energy runs (`energy.csv`);
  - the pqm4 benchmark runs for `parse_pqm4`.
- **What is excluded:** runs marked invalid in `data/run_validity.csv` and campaigns with `summarise: false`. E2 invalid runs still go to `e2_summary`, which lists them in its appendix.
- **Campaign runs:** an E2 run's segments are merged into one run (`build/index/e2/<run_id>/`); an E1 run contributes its last complete segment.
- **Record of the choice:** `data/processed/index_selection.md` lists what each summary took and every run left out, with its reason.

Tables: `runs` (one per run directory: kind, board, fw, lib, validity from the manifest and the ledger, campaign block), `e2_trials` (every `e2.csv` row), `e1_rows` / `e1_headers` (harness rows as lines with their header).
