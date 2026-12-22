# The DTLS 1.3 reliability paper: where each number comes from

This folder maps every result number of the paper, as submitted on 19 December 2026, to the file of this release that
states it, the runs behind it and the generator that writes the file. Every file named here is regenerated from
`data/raw` by the commands in the top-level README ("How to run"), except the recorded inputs listed below.

The paper, "Beyond Packet Counts: How DTLS 1.3 Reliability Mechanisms Fail Under Post-Quantum Handshakes on Narrow Satellite Links", is submitted and not yet published. It cites release 1.0 as its dataset: DOI
10.5281/zenodo.25175173 (https://doi.org/10.5281/zenodo.25175173). Every number it maps is identical in release 1.0.1.

Where the paper refers to "the dataset documentation", it means [`DOCUMENTATION.md`](DOCUMENTATION.md) in this folder:
the stack's implementation details, the link model and experimental details, the disclosure record, the artifact
description, and how the paper's flight sizes relate to the dataset's byte counts. Its numbers are mapped in the
second table below.

## Reproducing

- **Board results** (Tables 3 to 5, Fig. 4, Sections 4.1 to 4.5): `data/processed/e2/paper1_pairs.md`,
  `paper1_finished_cause.md`, `paper1_fragment_age.md`, `paper1_hrr.md`, `late_server.csv` and the E2 report's
  generated block, rewritten by `bash scripts/regen_reports.sh`; `e2_summary.md` and `e2_link.csv`, rewritten by
  `python -m orchestrator.index --db data/index.sqlite --summaries`. Each generator's `--check` tests its file, except
  `orchestrator.e2_fragment_age` (`paper1_fragment_age.md`), which has none: rerun it and compare with `git diff`.
- **Host reproductions** (the lossless 2,400 bit/s loop and the lost HelloRetryRequest): `bash scripts/reproduce_host.sh`
  rebuilds the ground server and both host clients, runs each case five times and requires each run's outcome and error
  code to equal `data/processed/e2/paper1_p3.csv`. Times are wall clock and differ by milliseconds.

## Runs

- **The dedicated run:** `campaigns/ext/paper1_run.yaml`, runs `paper1_run-85230a6-0000` to `-0022` (23), on the Raspberry
  Pi 4 ground (`docs/ground.md`).
- **The earlier campaign** whose medians Table 4's last column reproduces: 18 run segments of October 2026 on the laptop
  ground, at four firmware commits: `e2_throttle-225f951` (12), `e2_main-a5837dd` (3), `e2_main_mldsa-9589961` (2)
  and `e2_rn255-cea97b1` (1). They ship as recorded inputs; `paper1_pairs` pairs them by trial (rows marked `october`).

## Recorded inputs

Files the commands do not regenerate from this release's runs; each ships as recorded.

- `data/processed/e2/paper1_p3/`: the host reproduction runs as recorded (`paper1_p3.csv` is derived from them by
  `orchestrator.paper1_p3`, and `reproduce_host.sh` checks new runs against it).
- `data/processed/e2/wolfssl_report/host_repro/` and `hrr_repro/`: the host logs the two cases rest on;
  `hrr_repro_master_20261115/`: the HelloRetryRequest case on wolfSSL's development branch (Section 4.4),
  at the commit its log names.
- `data/processed/e2/e2_flight_size.csv`: each cell's largest handshake flight at each MTU, measured by
  `orchestrator/e2_flight_size.py` from the October frame logs; the runner reads it for each run's `--flight` check,
  and Table 2's flight sizes and ρ values come from it. `python -m orchestrator.e2_flight_size --crosscheck` compares
  it with every flight this release's runs recorded; cells f and g with the cookie off at MTU 256 have no run here.

## Map

Section: the paper's section, table or figure, numbered as in the submitted text. Numbers the paper takes from the
standards or the literature it cites, and the paper's own section, table and reference numbers, are not mapped. Status:
`exact`, the value as printed in the file (rounded as the paper prints it); `derived`, a sum, ratio or difference of
printed values; `input`, from a recorded input above; `setting`, a link, board or run setting stated as a result;
`record`, a date or identifier of the record; `open`, listed under "Numbers this release does not back". ρ (Table 2,
Fig. 1, Sections 3 to 5) and the times computed with it are the paper's own quantities, defined in the paper; this
release ships their inputs (the flight sizes in `e2_flight_size.csv` and the link settings in `emulator/profiles/`), not
a file that states them.

| section | number | file | runs | generator | status |
| --- | --- | --- | --- | --- | --- |
| Abstract | 13 of 100 ... none | `data/processed/e2/paper1_pairs.md`, `data/processed/e2/paper1_pairs.csv` | paper1_run-85230a6-0006 → paper1_run-85230a6-0007 | `orchestrator/paper1_pairs.py` | exact |
| Abstract | about three times slower | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004 → 0005; paper1_run-85230a6-0006 → 0007 | `orchestrator/paper1_pairs.py` | derived |
| 1 | 8,965 bytes; 919 bytes | `data/processed/e2/e2_flight_size.csv` (cells b and f, server, MTU 256, cookie on) | e2 flight sizes (October 2026 frame logs) | – | input |
| 1 | almost ten times | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes (October 2026 frame logs) | – | derived (8,965 / 919 = 9.8) |
| 1 | three seconds and thirty seconds | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` (2,400 bit/s) | e2 flight sizes (October 2026 frame logs) | – | derived (8 · 919 / 2,400 = 3.1 s; 8 · 8,965 / 2,400 = 29.9 s) |
| 1 | 2,400 bit/s | `emulator/profiles/leo_narrow.yaml` (`rate_bps` at the horizon) | – | – | setting |
| 1 | wolfSSL 5.9.4 | `.gitmodules`, `libs/wolfssl` (the pinned commit); each E2 manifest (`libs`) | paper1_run-85230a6-0000..0022 | – | setting |
| 1 | 13 of 100 ... none; about three times | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005; paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact; derived (Table 4) |
| 2.2 | under 1 KB; about 9 KB; about 12 KB; 256 bytes | `data/processed/e2/e2_flight_size.csv` (cells f, b and c, server, MTU 256, cookie on: 919, 8,965 and 11,757 B) | e2 flight sizes (October 2026 frame logs) | – | derived |
| 2.3 | about 30 s at 2,400 bit/s | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` | e2 flight sizes (October 2026 frame logs) | – | derived (29.9 s, Table 2) |
| Table 2 | F and n: 919 / 7; 1,391 / 7; 2,132 / 12; 8,908 / 37; 8,965 / 38; 11,757 / 49 | `data/processed/e2/e2_flight_size.csv` (cells f, g, a, h, b, c; server; MTU 256; cookie on) | e2 flight sizes (October 2026 frame logs) | `orchestrator/e2_flight_size.py` (recorded input) | input |
| Table 2 | Ts and ρ (τ 1 s and 5 s; 2.4 and 9.6 kbit/s) | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` (2,400 and 9,600 bit/s) | – | – | derived, the paper's formulas (2) and (3) |
| 3.1, Fig. 1 | ρ over the pass; a factor of six to eight at the horizon | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` (`pass.breakpoints`) | – | – | derived (cells h, b, c at τ = 5 s, 2.4 kbit/s: 5.9, 6.0, 7.8) |
| 3.3 | 110 MHz | `orchestrator/registry/boards.yaml` (`clocks_hz.nominal`); each run's clock check | paper1_run-85230a6-0000..0022 | – | setting |
| 3.3 | 256 KB SRAM | `firmware/l552zeq/l552zeq.ld` | – | – | setting |
| 3.3 | 256 bytes | `emulator/profiles/leo_narrow.yaml` (`mtu_bytes`) | – | – | setting |
| 3.3, 5.2 | 0.1 to 0.33 s | `data/processed/e2/e2_summary.csv` (`handshake_ms_median`, l552zeq, ideal, MTU 1400: 96.8 ms in cell f to 329.8 ms in cell c) | final_e2_main (ideal rows, 100 trials each) | `orchestrator/e2_summary.py` | derived: whole handshakes on the ideal link, sending included, so an upper bound on the computation |
| 3.3, Fig. 1 | 2,400 to 9,600 bit/s; 8% to 2%; bursty loss; 64 KiB queues; eight minutes | `emulator/profiles/leo_narrow.yaml` (header, `queue_limit_bytes`, `gilbert_elliott`, `pass.duration_s` 480) | – | – | setting |
| 3.3 | 0 s and 240 s; at most four minutes | `campaigns/ext/paper1_run.yaml` (`pass_phase`); `emulator/profiles/leo_narrow.yaml` | – | – | setting |
| 3.4 | w ∈ {3, 16, 255}; τ 1 s or 5 s; 30 trials, 100 in cell b at 240 s; 30 s | `campaigns/ext/paper1_run.yaml` (`client_retrans_rn` and `server_retrans_rn`, `client_rto_ms` and `server_rto_ms`, `trials`, `app_timeout_ms` 30000) | paper1_run-85230a6-0000..0022 | – | setting |
| 3.4 | 95% bootstrap interval | `data/processed/e2/paper1_pairs.md`; `orchestrator/paper1_pairs.py` (200,000 resamples, fixed seed) | – | `orchestrator/paper1_pairs.py` | setting |
| Table 3 | about a third | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005; paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | derived |
| Table 3 | 5% or not measurably | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0000→0002; paper1_run-85230a6-0001→0003 | `orchestrator/paper1_pairs.py` | derived |
| Table 3 | 0.588 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0021→0022; paper1_run-85230a6-0020→0002 | `orchestrator/paper1_pairs.py` | exact |
| Table 3 | 13 of 100 ... none | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| Table 3 | p = 0.00024 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| Table 3 | 20.3 s | `data/processed/e2/paper1_p3.csv` | paper1 P-3 host loop2400 / loop2400_on (runs 1-5) | `orchestrator/paper1_p3.py` | exact |
| Table 3 | about a third | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0016; paper1_run-85230a6-0006→0017 | `orchestrator/paper1_pairs.py` | derived |
| Table 3 | all six | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0017 | `orchestrator/paper1_pairs.py` | exact |
| Table 3 | 2% at most | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0002/0003/0005/0007 → 0008..0015 | `orchestrator/paper1_pairs.py` | derived |
| Table 3 | all four ... fail | `data/processed/e2/late_server.csv`, `data/processed/e2/paper1_pairs.csv` | paper1_run-85230a6-0018 → paper1_run-85230a6-0019 | `orchestrator/e2_late_server.py; orchestrator/paper1_pairs.py` | derived |
| 4.1 | 13 ... none ... 100 trials per arm | `data/processed/e2/paper1_pairs.md`, `data/processed/e2/paper1_pairs.csv` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| 4.1 | p = 0.00024 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| 4.1 | a quarter of the size | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes (several campaigns) | – | input |
| 4.1 | 5% | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0000→0002; paper1_run-85230a6-0001→0003 | `orchestrator/paper1_pairs.py` | derived |
| 4.1 | nearly all | `data/processed/e2/paper1_fragment_age.md` | paper1_run-85230a6-0016; paper1_run-85230a6-0017 | `orchestrator/e2_fragment_age.py` | exact |
| 4.1 | almost all | `data/processed/e2/paper1_fragment_age.md` | paper1_run-85230a6-0016 + 0017 | `orchestrator/e2_fragment_age.py` | exact |
| 4.1 | 1.5 s | `data/processed/e2/paper1_finished_cause.md` | – | – | setting |
| 4.1 | about nine copies in ten | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0004; paper1_run-85230a6-0006 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 4.1 | more than nine in ten | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0004; paper1_run-85230a6-0006 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 4.1 | 13 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 (failed) | `orchestrator/paper1_finished_cause.py` | exact |
| 4.1 | 128 ... 16.5 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 failed / ok | `orchestrator/paper1_finished_cause.py` | exact |
| 4.1 | at most 1.3% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0005; paper1_run-85230a6-0007 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 4.1 | 60 to 80-fold | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0004 vs 0005; paper1_run-85230a6-0006 vs 0007 | `orchestrator/paper1_finished_cause.py` | derived |
| 4.1 | 2,400 bit/s; 256-byte; 1 s | `data/processed/e2/paper1_p3/README.md` | paper1 P-3 host | – | setting |
| 4.1 | five repeated runs | `data/processed/e2/paper1_p3.csv` | loop2400 1-5; loop2400_on 1-5 | `orchestrator/paper1_p3.py` | exact |
| 4.1 | 180 s | `data/processed/e2/paper1_p3.csv` | loop2400 1-5 | `orchestrator/paper1_p3.py` | setting |
| 4.1 | about 595 | `data/processed/e2/paper1_p3.csv` | loop2400 1-5 | `orchestrator/paper1_p3.py` | exact |
| 4.1 | 20.3 s | `data/processed/e2/paper1_p3.csv` | loop2400_on 1-5 | `orchestrator/paper1_p3.py` | exact |
| Table 4 | 0.358 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 0.311 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | two ... one in each arm | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 30; 30/0/0/0 (1); 30/0/0/0 (1); 28 (2): 23 of 28; 0.949 (0.837 to 0.993) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0000→0002 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 0.940 | `data/processed/e2/paper1_pairs.md` | e2_main-a5837dd-0048→e2_throttle-225f951-0000 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 30; 30/0/0/0 (1); 30/0/0/0 (1); 29 (1): 9 of 29; 1.000 (1.000 to 1.000) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0001→0003 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 0.999 | `data/processed/e2/paper1_pairs.md` | e2_main-a5837dd-0050→e2_throttle-225f951-0001 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 30; 30/0/0/0 (1); 28/1/1/0 (1); 23 (5): 23 of 23; 0.358 (0.338 to 0.493) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 0.354 | `data/processed/e2/paper1_pairs.md` | e2_main-a5837dd-0051→e2_throttle-225f951-0002 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 100; 87/0/13/0 (0.00024); 87/0/13/0 (0.00024); 79 (8): 79 of 79; 0.311 (0.296 to 0.331) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| Table 4 | 0.309 | `data/processed/e2/paper1_pairs.md` | e2_main_mldsa-9589961-0007→e2_throttle-225f951-0003 | `orchestrator/paper1_pairs.py` | exact |
| Fig. 4 | 0.95 (28 + 2 late); 1.00 (29 + 1); 0.36 (23 + 5); 0.31 (79 + 8) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005, 0006→0007, 0000→0002, 0001→0003 | `orchestrator/paper1_pairs.py` | exact |
| Fig. 5 | 1,229 frames | `data/processed/e2/paper1_p3.csv` | loop2400 run 1 | `orchestrator/paper1_p3.py` | derived |
| Fig. 5 | 64 frames; 20.3 s | `data/processed/e2/paper1_p3.csv` | loop2400_on run 1 | `orchestrator/paper1_p3.py` | derived |
| 4.2 | 16 or 255 ... all eight pairs | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0002/0003/0005/0007 → 0008..0015 | `orchestrator/paper1_pairs.py` | derived |
| 4.2 | 2% at most | `data/processed/e2/paper1_pairs.md` | as above | `orchestrator/paper1_pairs.py` | derived |
| 4.2 | 0.338 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0016 | `orchestrator/paper1_pairs.py` | exact |
| 4.2 | six; p = 0.031 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0017 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 27 (2): 27 of 27; 0.338 (0.315 to 0.506) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0016 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 24/0/6/0 (0.031); 23 (1): 23 of 23; 0.306 (0.285 to 0.320) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0017 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 28 (2): 10 of 28; 1.000 (1.000 to 1.000) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0002→0008 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 29 (1): 14 of 29; 1.000 (1.000 to 1.000) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0003→0009 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 25 (4): 24 of 25; 0.994 (0.970 to 0.998) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0005→0010 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 30 (0): 29 of 30; 0.989 (0.988 to 0.992) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0007→0011 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 28 (2): 13 of 28; 1.000 (1.000 to 1.000) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0002→0012 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 29 (1): 7 of 29; 1.000 (1.000 to 1.000) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0003→0013 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 24 (5): 23 of 24; 0.980 (0.953 to 0.981) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0005→0014 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 30 (0): 30 of 30; 0.989 (0.988 to 0.990) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0007→0015 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 26 (4): 20 of 26; 0.588 (0.459 to 0.916) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0021→0022 | `orchestrator/paper1_pairs.py` | exact |
| Table 5 | 30; 30/0/0/0 (1); 26 (4): 17 of 26; 0.957 (0.850 to 1.021) | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0020→0002 | `orchestrator/paper1_pairs.py` | exact |
| 4.3 | ρ = 3.1 to 0.6 | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes | – | input, the paper's formula |
| 4.3 | ρ 7.1 to 1.4 | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes | – | input, the paper's formula |
| 4.3 | 0.588; 20 of 26; p = 0.0094 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0021→0022 | `orchestrator/paper1_pairs.py` | exact |
| 4.3 | 17 of 26; p = 0.17; 0.850 to 1.021 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0020→0002 | `orchestrator/paper1_pairs.py` | exact |
| 4.4 | 256 bytes | `emulator/profiles/leo_narrow.yaml` (`mtu_bytes`) | – | – | setting |
| 4.4 | 47-byte | `data/processed/e2/paper1_p3/hrr/1/link.csv`, `data/processed/e2/wolfssl_report/hrr_repro/hrr_repro.out` | paper1 P-3 hrr run 1; host repro v5.9.4-stable | emulator link.csv (paper1_p3/run_p3.sh); hrr_repro.sh | exact |
| 4.4 | -308 | `data/processed/e2/paper1_p3.csv` | paper1 P-3 hrr 1-5 | `orchestrator/paper1_p3.py` | exact |
| 4.4 | 9,600 bit/s | `emulator/profiles/leo_narrow.yaml` (the rate at 240 s) | – | – | setting |
| 4.4 | 127.2 s; five | `data/processed/e2/paper1_p3.csv` | paper1 P-3 hrr 1-5 | `orchestrator/paper1_p3.py` | exact |
| 4.4 | v5.9.4-stable | `data/processed/e2/wolfssl_report/hrr_repro/hrr_repro.out` | host repro | hrr_repro.sh | exact |
| 4.4 | its development branch | `data/processed/e2/wolfssl_report/hrr_repro_master_20261115/hrr_repro.out` | host repro master | hrr_repro.sh | input |
| 4.4 | 100 trials per arm | `data/processed/e2/paper1_pairs.csv`, `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0018→0019 | `orchestrator/paper1_pairs.py` | exact |
| 4.4 | four | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0018 | `orchestrator/paper1_hrr.py` | exact |
| 4.4 | 63 | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0018 | `orchestrator/paper1_hrr.py` | exact |
| 4.4 | four ... in 100 trials | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0018 | `orchestrator/paper1_hrr.py` | exact |
| 4.4 | all five complete | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0019 | `orchestrator/paper1_hrr.py` | exact |
| 4.4 | five | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0019 | `orchestrator/paper1_hrr.py` | exact |
| 4.4 | 155 s | `data/processed/e2/paper1_hrr.md` | paper1_run-85230a6-0018 | `orchestrator/paper1_hrr.py` | exact |
| 4.5 | 4,400 trials | `docs/e2_report.md`, `data/processed/e2/late_server.csv` | final_e2_main (72 runs) | `orchestrator/e2_final_report.py; orchestrator/e2_late_server.py` | exact |
| 4.5 | 4,397 handshakes | `data/processed/e2/late_server.csv` | final_e2_main | `orchestrator/e2_late_server.py` | derived |
| 4.5 | 4,395 sessions | `docs/e2_report.md` | final_e2_main | `orchestrator/e2_final_report.py` | exact |
| 4.5 | three | `data/processed/e2/late_server.csv`, `data/processed/e2/e2_link.csv` | final_e2_main-86b1a06-0019 | `orchestrator/e2_late_server.py; orchestrator/e2_link.py` | exact |
| 4.5 | 27 of 30 | `data/processed/e2/e2_summary.md`, `docs/e2_report.md` | final_e2_main-86b1a06-0019 | `orchestrator/e2_summary.py; orchestrator/e2_final_report.py` | exact |
| 4.5 | about 199 s | `data/processed/e2/e2_link.csv` | final_e2_main-86b1a06-0019 trials 0, 22, 28 | `orchestrator/e2_link.py` | exact |
| 4.5 | two | `data/processed/e2/late_server.csv`, `docs/e2_report.md` | final_e2_main (0048, 0051) | `orchestrator/e2_late_server.py` | derived |
| 5.2 | ρ = 3.1 | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` | – | – | derived (cell f, τ = 1 s, 2.4 kbit/s) |
| 5.2 | 155 s, about a third of the pass | `data/processed/e2/paper1_hrr.md`; `emulator/profiles/leo_narrow.yaml` (480 s) | paper1_run-85230a6-0018 | `orchestrator/paper1_hrr.py` | exact; derived (155 / 480) |
| 5.2 | about 30 s; 39 s | `data/processed/e2/e2_flight_size.csv`, `emulator/profiles/leo_narrow.yaml` | e2 flight sizes (October 2026 frame logs) | – | derived (τ ≥ 8 F_max / R_min: 29.9 s and 39.2 s) |
| 5.3 | 9 s | – | – | – | setting |
| 5.3 | ρ of 3.3 to 4.4 | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes | – | input, the paper's formula |
| 5.3 | 29.9 s and 39.2 s | `data/processed/e2/e2_flight_size.csv` | e2 flight sizes | – | input, the paper's formula |
| 5.5 | 30 trials; below about 10% at 95% confidence | `campaigns/ext/paper1_run.yaml` (`trials`) | paper1_run-85230a6-0000..0022 | – | derived (rule of three: 3 / 30) |
| 5.5 | 2 December 2026 | `data/processed/e2/paper1_pairs.md` (the review of 2026-12-02) | paper1_run-85230a6-0000..0022 | `orchestrator/paper1_pairs.py` | record |
| 5.5 | 90 to 95% | – | – | – | setting |
| 5.5 | three | `data/processed/e2/late_server.csv`, `data/processed/e2/e2_link.csv` | final_e2_main-86b1a06-0019 | `orchestrator/e2_late_server.py; orchestrator/e2_link.py` | exact |
| Responsible disclosure | #12022, 5 November 2026; #12136, 15 November 2026; pull requests #12205 and #12224; 1 December 2026 (1732ec31); 9 December 2026 (245f21d) | [`DOCUMENTATION.md`](DOCUMENTATION.md), section 3; `docs/wolfssl_ack_loop.md` (#12022); `docs/wolfssl_hrr_loss.md` (#12136) | – | – | record |
| Data availability | 10.5281/zenodo.25175173; CC BY 4.0; Apache-2.0 | `README.md` (the top paragraph; Licence); `release/sources/1.0.json` (`options.dataset_doi`) | – | – | record |

## The documentation file

Every number of [`DOCUMENTATION.md`](DOCUMENTATION.md), by its section. Status as above; `source`, read from the
stack's source at the pinned commit.

| section | number | file | runs | generator | status |
| --- | --- | --- | --- | --- | --- |
| 1 | 1,000 ms (`DTLS13_MIN_RTX_INTERVAL`); `#ifndef NO_ASN_TIME` | `libs/wolfssl` (v5.9.4-stable, 3c5eead4): `src/dtls13.c` (`DTLS_TIMEOUT_INIT` 1 × 1000, `wolfssl/internal.h`) | – | – | source |
| 1 | `DTLS13_RETRANS_RN_SIZE` 3; one to three entries after the wrap; 255 | `libs/wolfssl` (v5.9.4-stable, 3c5eead4): `wolfssl/internal.h`, `src/dtls13.c` (`rnIdx`, `Dtls13RtxIsTrackedByRn`); `firmware/e2_client/user_settings.h` | – | – | source |
| 1 | 47-byte ACK; −308; `DTLS_TIMEOUT_MAX` | `data/processed/e2/paper1_p3.csv`, `data/processed/e2/wolfssl_report/hrr_repro/`; `libs/wolfssl` (v5.9.4-stable, 3c5eead4) (`wolfssl/internal.h`) | paper1 P-3 hrr 1-5 | `orchestrator/paper1_p3.py` | exact; source |
| 1 | v5.9.4-stable, `3c5eead4`; MTU 256; the assembly list; 13.3, `-O3` | `.gitmodules`; `firmware/e2_client/user_settings.h` (CRYPTO=asm), `firmware/e2_client/Makefile` (`BOARD_OPT`); each E2 manifest | paper1_run-85230a6-0000..0022 | – | setting |
| 2 | CRC-16 per frame | `emulator/README.md` (SLIP framing) | – | – | setting |
| 2 | 2,400 + 7,200·e; 8 − 5·e ms; 0.08 − 0.06·e; 0.02 and 0.2; 0.5 to 0.15; 64 KiB | `emulator/profiles/leo_narrow.yaml` (header, `gilbert_elliott`, `pass`, `queue_limit_bytes`) | – | – | setting |
| 2 | 100 ms | `orchestrator/e2_late_server.py` (`flag_ms`); `data/processed/e2/paper1_pairs.md` | – | `orchestrator/e2_late_server.py` | setting |
| 2 | 13 and 6 in step; 24 further failures among late trials | `data/processed/e2/paper1_pairs.csv`, `paper1_pairs.md` (B1, B2, B3: `hs_in_step_*`, `hs_knock_on_a` 24) | paper1_run-85230a6-0006→0007; 0006→0017; 0018→0019 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 15 pairs late | `data/processed/e2/paper1_pairs.csv`, `paper1_pairs.md` (B3, `dur_late_dropped`) | paper1_run-85230a6-0018→0019 | `orchestrator/paper1_pairs.py` | exact |
| 2 | the first 30 seeds | `data/processed/e2/paper1_pairs.md` (B1 notes) | e2_main-a5837dd-0048/0050/0051 | `orchestrator/paper1_pairs.py` | setting |
| 2 | 1 s arms, guard overridden | `campaigns/ext/paper1_run.yaml` (`allow_rto_collapse: true`) | paper1_run-85230a6-0020, 0021 | – | setting |
| 2 | 921,600 bit/s | `campaigns/ext/paper1_run.yaml` (`baud`) | – | – | setting |
| 2 | two orders of magnitude | `campaigns/ext/paper1_run.yaml`, `emulator/profiles/leo_narrow.yaml` (921,600 against 9,600 bit/s) | – | – | derived |
| 2 | 9.1%; bursts of five | `emulator/profiles/leo_narrow.yaml` (header: 9.09 %, mean bad burst 5 frames) | – | – | setting |
| 2 | 23 runs | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0000..0022 | `orchestrator/paper1_pairs.py` | derived |
| 2 | 200,000 | `data/processed/e2/paper1_pairs.md` | – | `orchestrator/paper1_pairs.py` | setting |
| 2 | 0.338 over 29 pairs and over 27 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0016 | `orchestrator/paper1_pairs.py` | exact (as measured over 29; late pairs dropped over 27) |
| 2 | within 0.005 | `data/processed/e2/paper1_pairs.md` | as Table 4 | `orchestrator/paper1_pairs.py` | derived |
| 2 | same six | `data/processed/e2/paper1_pairs.md` | e2_main_mldsa-9589961-0007 → paper1_run-85230a6-0006 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 28 of 30, 0.999 | `data/processed/e2/paper1_pairs.md` | e2_main-a5837dd-0050 → e2_throttle-225f951-0001 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 9 of 29, 1.000 | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0001→0003 | `orchestrator/paper1_pairs.py` | exact |
| 2 | a tenth of a percent | `data/processed/e2/paper1_pairs.md` | as above | `orchestrator/paper1_pairs.py` | derived |
| 2 | 241 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004→0005 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 41 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0006→0007 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 1.5 s | `data/processed/e2/paper1_finished_cause.md` | – | – | setting |
| 2 | 95.4% and 100% | `data/processed/e2/paper1_fragment_age.md` | paper1_run-85230a6-0016; paper1_run-85230a6-0017 | `orchestrator/e2_fragment_age.py` | exact |
| 2 | 98.7% (6,071 of 6,153) | `data/processed/e2/paper1_fragment_age.md` | paper1_run-85230a6-0016 + 0017 | `orchestrator/e2_fragment_age.py` | exact |
| 2 | 11.3% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 (ok) | `orchestrator/paper1_finished_cause.py` | derived |
| 2 | 92.8% of 72,999 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0004 | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 88.7% of the 62,644 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 95.8% and 91.7% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0004; 0006 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 87.7% of their 24,744; 93.3% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 (failed) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | q is 128 against 16.5 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0006 | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 0.1 to 1.3% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0005; 0007 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 56 against 3,441; 8 against 618 | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0005/0004; 0007/0006 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 85.9% and 65.1% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0005; 0007 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 95.5% and 94.1% | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0005; 0007 (ok) | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 685 over the 30 trials | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0000 | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | once | `data/processed/e2/paper1_finished_cause.md` | paper1_run-85230a6-0001 | `orchestrator/paper1_finished_cause.py` | exact |
| 2 | 6.9 s; 1.5 s; none | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0004; paper1_run-85230a6-0006 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 40.0 s and 6.6 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0005; paper1_run-85230a6-0007 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 29.4 s against 8.2 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0005; paper1_run-85230a6-0004 | `orchestrator/paper1_pairs.py` | exact |
| 2 | 7.5 s against 1.4 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0007; paper1_run-85230a6-0006 | `orchestrator/paper1_pairs.py` | exact |
| 2 | up to 68 s | `data/processed/e2/paper1_pairs.md` | paper1_run-85230a6-0005 | `orchestrator/paper1_pairs.py` | exact |
| 3 | #12022, 5 November 2026; #12136, 15 November 2026; #12205 and #12224 merged; closed 9 December 2026 (`245f21d8`) and 1 December 2026 (`1732ec31`) | `docs/wolfssl_ack_loop.md` (#12022); `docs/wolfssl_hrr_loss.md` (#12136); the rest from wolfSSL's public tracker, read 2026-12-21 | – | – | record |
| 3 | once, twice or three times; −308 | wolfSSL's merged change (#12224) tested against `docs/wolfssl_repro/hrr_repro.sh` | – | – | record |
| 5 | 8,965 B in 38 datagrams; 7,990 B in 8; 851 and 1,939 B | `data/processed/e2/e2_flight_size.csv` (MTU 256 and 1400, server, cookie on) | e2 flight sizes | `orchestrator/e2_flight_size.py` (recorded input) | input |
| 5 | 160 + 7,990 + 40 = 8,190 B; 1,051 B; 2,139 B | `data/processed/e2/e2_summary.csv` (`bytes_down`, `flight_bytes`; l552zeq, ideal, MTU 1400) | final_e2_main-86b1a06-0000, 0001, 0005 | `orchestrator/e2_summary.py` | exact; derived |
| 5 | 30 extra datagrams; 200 B; 68 B | `data/processed/e2/e2_flight_size.csv`, `data/processed/e2/e2_summary.csv` | – | – | derived (38 − 8; 160 + 40; 919 − 851) |

## Numbers this release does not back

None. Every number of the submitted text and of `DOCUMENTATION.md` has a row above.
