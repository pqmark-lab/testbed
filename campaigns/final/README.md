# campaigns/final/: the frozen E1–E4 matrix

**Status: measured.** All 17 files here say `draft: false`, and every run of this release's E1 to E4 tables comes from
them. `orchestrator.run` refuses a file still in draft (exit 6).

## What is frozen, and why

The final campaigns re-run every experiment's definitive matrix **at one commit, under one set of rules**, so the
tables come from one firmware and one ground. Each file is a frozen copy of an earlier campaign (its header names the
source), with `valid_from_commit` set and, where a rule changed after the source ran, that rule applied:

| experiment | files | what is fixed |
|---|---|---|
| E1, NUCLEO-L4R5ZI-P and NUCLEO-L552ZE-Q | `final_e1_l4r5_*`, `final_e1_l552_*` (open, lcx, wc) | every library and parameter set, CLOCK=ref and nominal, 400 iterations (cycles) / 100 (energy), seed 1, 59 B messages, **STACK_REGION sram1** on both boards |
| E1, board-to-board | `final_e1_l552b_open` | the second NUCLEO-L552ZE-Q against the first, on the identical image, paired |
| E1, Raspberry Pi Pico 2 | `final_e1_pico2_m33`, `final_e1_pico2_m33_energy`, `final_e1_pico2_rv` | the open libraries on the Cortex-M33 and Hazard3 cores, CLOCK=ref (20 MHz) and nominal (150 MHz), 400 iterations, seed 1; energy on the M33 (100 iterations) |
| E2 | `final_e2_main` | cells a–h × ideal, leo_broad (phases 0 / 120 / 240), ot_serial, nb_iot (RTO 2 s), leo_narrow (RTO 5 s, phases 0 / 120 / 240), 100 trials, cookie on, CRYPTO=asm, **THROTTLE on**, the Raspberry Pi 4 ground |
| E3 | `final_e3_main`, `final_e3b_main`, `final_e3b_lp` | the session energy matrix, Stop 1 and stop1lp, the Pi ground, energy on |
| E4 | `final_e4_main_g1`, `final_e4_main_g2`, `final_e4_resume40` | five verifiers × ideal / leo_broad 240 / leo_narrow 240, 20 trials, the last corrupted; resume after a 40 s gap |

Every run pairs with its source run by seed (`seed_base` 1, `link_seed` 1), so a final run can be checked against the
earlier run trial by trial.

**Not in the matrix:** the cross-check and calibration campaigns, and the extensions in `campaigns/ext/`.

## How the files ran

- **The ground's FTDI timer.** Every E2–E4 file carries `ground_ftdi_latency_ms: 1`: the runner refuses one of their
  runs unless the ground's FTDI reads exactly that value before the run.
- **The E1 data link on the L552.** The `final_e1_l552_*` files ran the first L552 on `uart: vcp` (the ST-LINK's
  virtual COM port), because its FTDI adapter served the Pi ground for E2–E4; each manifest's make command records
  `UART=vcp`.
- **Resumes.** A run interrupted part-way resumes from the runner's state file, with the next trial's seed and index.
- **Two E3b files ran after the others** (`final_e3b_main`, 4 runs; `final_e3b_lp`, 1 run), unchanged, on the same rig
  and ground. `tests/orchestrator/test_final_matrix_complete.py` counts every file's runs in `data/raw` against its
  plan, so the tests fail on an incomplete matrix.

## Stale comments in two files

The files' SHA-256 is what each run recorded (`EXPORT_CHANGES.md` lists the files whose wording this release changed,
with both hashes), so their settings stay as frozen, and two comments are out of date:

- `final_e1_l552b_open.yaml` says the second L552 "is not qualified yet" and mentions `allow_unqualified`. The board
  was qualified before the file ran; the file has no `allow_unqualified` key, and its runs record `qualified: true`.
- `final_e1_l4r5_open.yaml` says `pqclean_m4keccak` is unqualified. It was qualified before the runs were built. The
  file keeps `allow_unqualified: true`, so all its runs carry the campaign-level `qualified: false`; every component
  of those runs was qualified at the run's commit.
