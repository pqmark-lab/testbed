# E3 report: energy per session on the Pi ground

## The final campaign (tag `final-2026-11-07-complete-2`)

**Correction, 2026-11-16: late-server trials.** From 2026-11-05 to 2026-11-16 the ground could start a trial's server
after the trial's first datagram (the late swap; `docs/e2_report.md`, "Correction, 2026-11-16"). By the rule
(2026-11-16 23:39Z; `orchestrator/server_late.py`) such a trial is not a valid sample of handshake time or energy,
and the per-run medians, the pairs and the budgets below leave it out (`server_late` in the trial tables; the
as-measured handshake medians beside them in the run tables). In `final_e3_main` it touches one trial in each of
3 runs; their median handshake times move by under 0.1 ms (`final_e3_main-a842f5f-0004` 3,512.585 → 3,512.510 ms; `final_e3_main-a842f5f-0005` 2,994.580 → 2,994.570 ms; `final_e3_main-a842f5f-0006` 1,383.575 → 1,383.510 ms), and no figure quoted below
changes. The other E3 campaigns have none.

Three frozen groups on NUCLEO-L552ZE-Q #1 at 110 MHz, supplied and measured by the PPK2 at 3.3 V, against the
Pi ground (`pi4b`, FTDI at 1 ms): `final_e3_main` (9 runs, wfi and busy, cells a, g, f, h, ideal and leo_narrow,
asm crypto), `final_e3b_main` (4 runs, Stop 1, cells a, g, f, h, ideal) and `final_e3b_lp` (1 run, Stop 1 with
the USART's HSI16 on demand and the ground's 20 ms wake preamble, cell a, ideal). 30 trials per run, seeded, so the
idle states pair trial by trial. The E3b groups ran after the first `-complete` tag (`campaigns/final/README.md`,
"Completed after the -complete tag").

### The idle states, paired (cell a, ideal, 30 of 30 pairs on every line)

<!-- prose-check begin -->
stop1lp (`final_e3b_lp`) against each other idle state on the same 30<!-- lit: trials per run, the campaign files --> seeds; B − A per trial, median:

| stop1lp against | idle current | handshake time | handshake energy | echo energy | key update time |
| --- | --: | --: | --: | --: | --: |
| busy (`final_e3_main`) | −12.11 mA<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=idle_mean_ma | median_diff | .2f --> | +8.21 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=hs_ms | median_diff | +.2f --> | −0.612 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=hs_mj | median_diff | .3f --> | −0.045 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=echo_mj | median_diff | .3f --> | +2.67 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=key_update_ms | median_diff | +.2f --> |
| wfi (`final_e3_main`) | −5.078 mA<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=idle_mean_ma | median_diff | .3f --> | +8.275 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=hs_ms | median_diff | +.3f --> | −0.147 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=hs_mj | median_diff | .3f --> | +0.025 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=echo_mj | median_diff | +.3f --> | +2.73 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=key_update_ms | median_diff | +.2f --> |
| Stop 1 (`final_e3b_main`) | −0.238 mA<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=idle_mean_ma | median_diff | .3f --> | +8.175 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=hs_ms | median_diff | +.3f --> | +0.198 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=hs_mj | median_diff | +.3f --> | +0.044 mJ<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=echo_mj | median_diff | +.3f --> | +2.76 ms<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=key_update_ms | median_diff | +.2f --> |

Idle power: busy 40.49<!-- src: e3/final_e3b_lp_runs.csv | idle=busy | idle_mw | .2f --> mW, wfi 17.27<!-- src: e3/final_e3b_lp_runs.csv | idle=wfi | idle_mw | .2f --> mW, Stop 1 1.30<!-- src: e3/final_e3b_lp_runs.csv | idle=stop1 | idle_mw | .2f --> mW, stop1lp 0.51<!-- src: e3/final_e3b_lp_runs.csv | idle=stop1lp | idle_mw | .2f --> mW.
<!-- prose-check end -->

<!-- prose-check begin -->
- **Idle dominates, and deep idle cuts it 13<!-- calc: src(e3/final_e3b_lp_runs.csv | idle=wfi | idle_mw)/src(e3/final_e3b_lp_runs.csv | idle=stop1 | idle_mw) | .0f -->–34<!-- calc: src(e3/final_e3b_lp_runs.csv | idle=wfi | idle_mw)/src(e3/final_e3b_lp_runs.csv | idle=stop1lp | idle_mw) | .0f -->×:** wfi to Stop 1 is 17.3<!-- src: e3/final_e3b_lp_runs.csv | idle=wfi | idle_mw | .1f --> → 1.30<!-- src: e3/final_e3b_lp_runs.csv | idle=stop1 | idle_mw | .2f --> mW, and stop1lp cuts Stop 1 by 2.5<!-- calc: src(e3/final_e3b_lp_runs.csv | idle=stop1 | idle_mw)/src(e3/final_e3b_lp_runs.csv | idle=stop1lp | idle_mw) | .1f -->×
  again (0.51<!-- src: e3/final_e3b_lp_runs.csv | idle=stop1lp | idle_mw | .2f --> mW; it said "halves" until 2026-11-14).
- **Stop 1 costs no handshake time on cells a, g and f, and 1.25<!-- src: e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_ms | median_diff | .2f --> ms on cell h** (0<!-- src: e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_ms | b_lower | .0f --> of 29<!-- src: e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_ms | n | .0f --> pairs faster, +0.15<!-- src: e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_ms | min_diff | +.2f --> to
  +2.7<!-- src: e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_ms | max_diff | +.1f --> ms), the cell with the most down-going datagrams of the four (10<!-- src: e2/e2_summary.csv | campaign=final_e2_main & cell=h & profile=ideal | datagrams_down | .0f -->). It lowers the handshake's energy by 0.17<!-- calc: -max(src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell a, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell g, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell f, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_mj | median_diff)) | .2f -->–0.37<!-- calc: -min(src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell a, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell g, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell f, & metric=hs_mj | median_diff), src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_mj | median_diff)) | .2f --> mJ (3.6<!-- calc: min((-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell a, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=a & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell g, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=g & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell f, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=f & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=h & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100)) | .1f -->–7.3<!-- calc: max((-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell a, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=a & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell g, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=g & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell f, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=f & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100), (-src(e3/final_e3b_main_pairs.csv | comparison~=vs wfi & comparison~=cell h, & metric=hs_mj | median_diff)/src(e3/final_e3_main_runs.csv | cell=h & profile=ideal & idle=wfi & crypto=asm | hs_mj)*100)) | .1f --> % of the wfi handshake; corrected 2026-11-14),
  the idle current inside the handshake's waits.
- **stop1lp pays for its lower idle:** every wake costs about 8.2<!-- calc: (src(e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=hs_ms | median_diff) + src(e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=hs_ms | median_diff) + src(e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=hs_ms | median_diff))/3 | .1f --> ms of handshake time and 2.7<!-- calc: (src(e3/final_e3b_lp_pairs.csv | comparison~=vs busy & metric=key_update_ms | median_diff) + src(e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=key_update_ms | median_diff) + src(e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=key_update_ms | median_diff))/3 | .1f --> ms of key update
  against every other state, and 0.198<!-- src: e3/final_e3b_lp_pairs.csv | comparison~=vs stop1 & metric=hs_mj | median_diff | .3f --> mJ more handshake energy than Stop 1, while still 0.147<!-- calc: -src(e3/final_e3b_lp_pairs.csv | comparison~=vs wfi & metric=hs_mj | median_diff) | .3f --> mJ less than wfi.
  Over a 15-minute pass (one handshake, one key update, an echo every 10<!-- lit: the session schedule, every campaign file --> s, idle the rest; the
  `final_e3b_lp` budget table below) it still wins clearly: 484<!-- src: e3/final_e3b_lp_budget.csv | idle=stop1lp | pass_mj | .0f --> mJ per pass against 1,187<!-- src: e3/final_e3b_lp_budget.csv | idle~=e3b_main | pass_mj | ,.0f --> mJ in Stop 1, 15,553<!-- src: e3/final_e3b_lp_budget.csv | idle~=wfi | pass_mj | ,.0f --> mJ in
  wfi and 36,442<!-- src: e3/final_e3b_lp_budget.csv | idle~=busy | pass_mj | ,.0f --> mJ busy.
- **The handshake's share of a pass grows as idle shrinks:** 0.018<!-- calc: src(e3/final_e3b_lp_budget.csv | idle~=busy | handshake_share)*100 | .3f --> % busy, 0.040<!-- calc: src(e3/final_e3b_lp_budget.csv | idle~=wfi | handshake_share)*100 | .3f --> % wfi, 0.49<!-- calc: src(e3/final_e3b_lp_budget.csv | idle~=e3b_main | handshake_share)*100 | .2f --> % Stop 1, and
  **1.24<!-- calc: src(e3/final_e3b_lp_budget.csv | idle=stop1lp | handshake_share)*100 | .2f --> % in stop1lp**. These are cell a on the ideal link. The statement "idle dominates; the handshake is at most 1<!-- lit: the threshold the statement names --> % of a pass" holds
  on the ideal link for busy, wfi and Stop 1 (the largest, cell h in Stop 1, 0.81<!-- calc: src(e3/final_e3b_main_budget.csv | idle=stop1 & cell=h | handshake_share)*100 | .2f --> %), but not for stop1lp, where the
  handshake is 1.24<!-- calc: src(e3/final_e3b_lp_budget.csv | idle=stop1lp | handshake_share)*100 | .2f --> % and idle 94.7<!-- calc: src(e3/final_e3b_lp_budget.csv | idle=stop1lp | idle_share)*100 | .1f --> %, nor for cell h on leo_narrow, where its handshake is 1.93<!-- calc: src(e3/final_e3_main_budget.csv | cell=h & profile=leo_narrow & idle=wfi | handshake_share)*100 | .2f --> % of a pass in wfi (cells a, g and f there: 0.41<!-- calc: src(e3/final_e3_main_budget.csv | cell=a & profile=leo_narrow & idle=wfi | handshake_share)*100 | .2f -->, 0.35<!-- calc: src(e3/final_e3_main_budget.csv | cell=g & profile=leo_narrow & idle=wfi | handshake_share)*100 | .2f --> and
  0.17<!-- calc: src(e3/final_e3_main_budget.csv | cell=f & profile=leo_narrow & idle=wfi | handshake_share)*100 | .2f --> %; scoped to cell h 2026-11-15, a review)
  (`final_e3_main` budget; qualified 2026-11-14, a review).
<!-- prose-check end -->

### Tables (generated)

`python -m orchestrator.e3_report --campaign final_e3_main --report`, then `final_e3b_main --baseline final_e3_main`,
then `final_e3b_lp --baseline final_e3_main final_e3b_main`:

<!-- e3_report final_e3_main begin -->
Generated by `python -m orchestrator.e3_report --campaign final_e3_main --report` from data/raw/e3 (data/processed/e3/final_e3_main_*.csv). NUCLEO-L552ZE-Q at 110 MHz (nominal), supplied by the PPK2 at 3.3 V; the E2 client (wolfSSL DTLS 1.3) on the Pi ground pi4b. Each trial: a handshake, the first echo, then a 60 s session from the handshake's end with an echo every 10 s and a DTLS 1.3 key update (RFC 9147 §5.8) at 30 s, then close. Median (min–max) over the used trials of each run.

Trials: 270, ok 270; 2 left out for a PPK2 sample gap inside the trial (pulse shorter than the counter time by more than 50 ms beyond the run's drift: whole 64-sample blocks lost, invisible to the PPK2's 6-bit sample counter).

## Per cell: energy per event and idle power

| cell | link | crypto | idle | used | handshake mJ | handshake ms | echo mJ | key update mJ | key update ms | idle mA | idle mW |
|---|---|---|---|---|---|---|---|---|---|---|---|
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | wfi | 30/30 | 6.14 (6.12–6.18) | 161 (160–162) | 0.189 (0.154–0.204) | 0.513 (0.374–0.548) | 13.8 (13.3–14.1) | 5.233 (5.220–5.242) | 17.27 |
| g (PSK + pure ML-KEM-768) | ideal | asm | wfi | 28/30 | 4.38 (4.36–4.41) | 121 (120–121) | 0.172 (0.139–0.203) | 0.483 (0.314–0.538) | 13.7 (13.3–14.4) | 5.235 (5.226–5.244) | 17.27 |
| f (classical X25519 + P-256) | ideal | asm | wfi | 30/30 | 3.87 (3.86–3.89) | 97 (96–97) | 0.172 (0.138–0.207) | 0.511 (0.348–0.544) | 13.7 (13.3–14.2) | 5.244 (5.231–5.258) | 17.30 |
| h (hybrid + ML-DSA-44 cert) | ideal | asm | wfi | 30/30 | 10.12 (10.07–10.17) | 251 (249–252) | 0.184 (0.144–0.203) | 0.515 (0.377–0.551) | 13.8 (13.2–14.2) | 5.252 (5.245–5.264) | 17.33 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | busy | 30/30 | 6.62 (6.57–6.68) | 161 (160–162) | 0.257 (0.248–0.270) | 0.568 (0.547–0.589) | 13.8 (13.2–14.3) | 12.270 (12.245–12.320) | 40.49 |
| a (hybrid X25519MLKEM768 + P-256 cert) | leo_narrow | asm | wfi | 29/30 | 64.50 (64.33–180.98) | 3513 (3510–10212) | 2.825 (2.792–2.908) | 2.149 (1.984–111.302) | 107.8 (107.0–6394.1) | 5.255 (5.248–5.261) | 17.34 |
| g (PSK + pure ML-KEM-768) | leo_narrow | asm | wfi | 29/30 | 54.24 (54.07–183.23) | 2995 (2993–10403) | 2.824 (2.794–2.910) | 2.145 (2.024–2.190) | 107.8 (107.3–108.5) | 5.254 (5.244–5.265) | 17.34 |
| f (classical X25519 + P-256) | leo_narrow | asm | wfi | 29/30 | 26.30 (26.18–682.22) | 1384 (1382–39192) | 2.827 (2.792–2.984) | 2.144 (2.037–2.187) | 107.8 (107.1–114.4) | 5.263 (5.254–5.272) | 17.37 |
| h (hybrid + ML-DSA-44 cert) | leo_narrow | asm | wfi | 30/30 | 301.19 (298.74–1413.21) | 16707 (16599–78689) | 2.878 (2.833–3.462) | 2.214 (2.042–110.523) | 110.0 (109.1–6355.0) | 5.258 (5.250–5.267) | 17.35 |

## Paired comparisons (B − A per trial, same seeds)

| comparison | metric | n | B lower | sign test p | median diff | range |
|---|---|---|---|---|---|---|
| busy vs wfi, cell a, ideal | hs_mj | 30 | 0/30 | 1.9e-09 | +0.4663 | +0.4208 to +0.5381 |
| busy vs wfi, cell a, ideal | hs_ms | 30 | 15/30 | 1 | +0.015 | -1.47 to +1.81 |
| busy vs wfi, cell a, ideal | echo_mj | 30 | 0/30 | 1.9e-09 | +0.0701 | +0.0494 to +0.109 |
| busy vs wfi, cell a, ideal | key_update_mj | 30 | 0/30 | 1.9e-09 | +0.0589 | +0.0098 to +0.2062 |
| busy vs wfi, cell a, ideal | key_update_ms | 30 | 17/29 | 0.46 | -0.1 | -0.74 to +0.9 |
| busy vs wfi, cell a, ideal | idle_mean_ma | 30 | 0/30 | 1.9e-09 | +7.036 | +7.013 to +7.082 |

## Pass and day budget at 3.3 V

A 15-minute pass: one handshake, one key update, an echo every 10 s (90 echoes), idle the rest. A day: 6 passes; 'with idle between' adds the rest of the day at the same idle power (an upper bound: no deeper sleep was measured).

| cell | link | crypto | idle | pass mJ | pass mAh | idle share | handshake share | day (passes) mAh | day with idle between mAh |
|---|---|---|---|---|---|---|---|---|---|
| a | ideal | asm | busy | 36442 | 3.067 | 99.92 % | 0.018 % | 18.41 | 294.5 |
| a | ideal | asm | busy (idle power of the busy run; events as measured with wfi) | 36435 | 3.067 | 99.93 % | 0.017 % | 18.40 | 294.5 |
| a | ideal | asm | wfi | 15553 | 1.309 | 99.85 % | 0.040 % | 7.86 | 125.6 |
| g | ideal | asm | busy (idle power of the busy run; events as measured with wfi) | 36433 | 3.067 | 99.94 % | 0.012 % | 18.40 | 294.5 |
| g | ideal | asm | wfi | 15556 | 1.309 | 99.87 % | 0.028 % | 7.86 | 125.6 |
| f | ideal | asm | busy (idle power of the busy run; events as measured with wfi) | 36434 | 3.067 | 99.94 % | 0.011 % | 18.40 | 294.5 |
| f | ideal | asm | wfi | 15583 | 1.312 | 99.87 % | 0.025 % | 7.87 | 125.9 |
| h | ideal | asm | busy (idle power of the busy run; events as measured with wfi) | 36434 | 3.067 | 99.92 % | 0.028 % | 18.40 | 294.5 |
| h | ideal | asm | wfi | 15612 | 1.314 | 99.82 % | 0.065 % | 7.88 | 126.1 |
| a | leo_narrow | asm | busy (idle power of the busy run; events as measured with wfi) | 36037 | 3.033 | 99.11 % | 0.179 % | 18.20 | 294.3 |
| a | leo_narrow | asm | wfi | 15617 | 1.315 | 97.94 % | 0.413 % | 7.89 | 126.1 |
| g | leo_narrow | asm | busy (idle power of the busy run; events as measured with wfi) | 36048 | 3.034 | 99.14 % | 0.150 % | 18.21 | 294.3 |
| g | leo_narrow | asm | wfi | 15615 | 1.314 | 98.01 % | 0.347 % | 7.89 | 126.1 |
| f | leo_narrow | asm | busy (idle power of the busy run; events as measured with wfi) | 36086 | 3.038 | 99.22 % | 0.073 % | 18.23 | 294.3 |
| f | leo_narrow | asm | wfi | 15640 | 1.317 | 98.19 % | 0.168 % | 7.90 | 126.3 |
| h | leo_narrow | asm | busy (idle power of the busy run; events as measured with wfi) | 35734 | 3.008 | 98.43 % | 0.843 % | 18.05 | 294.1 |
| h | leo_narrow | asm | wfi | 15634 | 1.316 | 96.40 % | 1.927 % | 7.90 | 126.2 |
<!-- e3_report final_e3_main end -->

<!-- e3_report final_e3b_main begin -->
Generated by `python -m orchestrator.e3_report --campaign final_e3b_main --baseline final_e3_main --report` from data/raw/e3 (data/processed/e3/final_e3b_main_*.csv). NUCLEO-L552ZE-Q at 110 MHz (nominal), supplied by the PPK2 at 3.3 V; the E2 client (wolfSSL DTLS 1.3) on the Pi ground pi4b. Each trial: a handshake, the first echo, then a 60 s session from the handshake's end with an echo every 10 s and a DTLS 1.3 key update (RFC 9147 §5.8) at 30 s, then close. Median (min–max) over the used trials of each run.

With the runs of final_e3_main (same seeds) as baselines; the counts include them. Trials: 270, ok 270; 3 left out for a PPK2 sample gap inside the trial (pulse shorter than the counter time by more than 50 ms beyond the run's drift: whole 64-sample blocks lost, invisible to the PPK2's 6-bit sample counter).

## Per cell: energy per event and idle power

| cell | link | crypto | idle | used | handshake mJ | handshake ms | echo mJ | key update mJ | key update ms | idle mA | idle mW |
|---|---|---|---|---|---|---|---|---|---|---|---|
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | wfi | 30/30 | 6.14 (6.12–6.18) | 161 (160–162) | 0.189 (0.154–0.204) | 0.513 (0.374–0.548) | 13.8 (13.3–14.1) | 5.233 (5.220–5.242) | 17.27 |
| g (PSK + pure ML-KEM-768) | ideal | asm | wfi | 28/30 | 4.38 (4.36–4.41) | 121 (120–121) | 0.172 (0.139–0.203) | 0.483 (0.314–0.538) | 13.7 (13.3–14.4) | 5.235 (5.226–5.244) | 17.27 |
| f (classical X25519 + P-256) | ideal | asm | wfi | 30/30 | 3.87 (3.86–3.89) | 97 (96–97) | 0.172 (0.138–0.207) | 0.511 (0.348–0.544) | 13.7 (13.3–14.2) | 5.244 (5.231–5.258) | 17.30 |
| h (hybrid + ML-DSA-44 cert) | ideal | asm | wfi | 30/30 | 10.12 (10.07–10.17) | 251 (249–252) | 0.184 (0.144–0.203) | 0.515 (0.377–0.551) | 13.8 (13.2–14.2) | 5.252 (5.245–5.264) | 17.33 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | stop1 | 30/30 | 5.80 (5.78–5.83) | 161 (160–162) | 0.167 (0.160–0.170) | 0.477 (0.468–0.481) | 13.8 (13.2–14.2) | 0.393 (0.391–0.399) | 1.30 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | busy | 30/30 | 6.62 (6.57–6.68) | 161 (160–162) | 0.257 (0.248–0.270) | 0.568 (0.547–0.589) | 13.8 (13.2–14.3) | 12.270 (12.245–12.320) | 40.49 |
| g (PSK + pure ML-KEM-768) | ideal | asm | stop1 | 30/30 | 4.06 (4.04–4.09) | 120 (120–121) | 0.167 (0.162–0.169) | 0.476 (0.470–0.480) | 13.7 (13.3–14.1) | 0.396 (0.392–0.401) | 1.31 |
| f (classical X25519 + P-256) | ideal | asm | stop1 | 30/30 | 3.71 (3.69–3.73) | 97 (96–98) | 0.168 (0.165–0.170) | 0.477 (0.471–0.481) | 13.8 (13.2–14.3) | 0.397 (0.394–0.400) | 1.31 |
| h (hybrid + ML-DSA-44 cert) | ideal | asm | stop1 | 29/30 | 9.75 (9.72–9.79) | 252 (251–253) | 0.167 (0.161–0.171) | 0.476 (0.465–0.480) | 13.7 (13.3–14.1) | 0.397 (0.394–0.400) | 1.31 |

## Paired comparisons (B − A per trial, same seeds)

| comparison | metric | n | B lower | sign test p | median diff | range |
|---|---|---|---|---|---|---|
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | hs_mj | 30 | 30/30 | 1.9e-09 | -0.3445 | -0.3625 to -0.3233 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | hs_ms | 30 | 15/30 | 1 | +0.035 | -0.87 to +1.4 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | echo_mj | 30 | 25/30 | 0.00032 | -0.0213 | -0.0381 to +0.0054 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | key_update_mj | 30 | 22/30 | 0.016 | -0.0364 | -0.0704 to +0.1019 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | key_update_ms | 30 | 18/30 | 0.36 | -0.05 | -0.71 to +0.73 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell a, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -4.839 | -4.849 to -4.826 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | hs_mj | 28 | 28/28 | 7.5e-09 | -0.3189 | -0.3395 to -0.3045 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | hs_ms | 28 | 16/28 | 0.57 | -0.13 | -1.02 to +0.58 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | echo_mj | 28 | 21/28 | 0.013 | -0.0049 | -0.0374 to +0.0286 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | key_update_mj | 28 | 17/28 | 0.34 | -0.0073 | -0.0607 to +0.1576 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | key_update_ms | 28 | 13/28 | 0.85 | +0.04 | -0.69 to +0.55 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell g, ideal | idle_mean_ma | 28 | 28/28 | 7.5e-09 | -4.839 | -4.848 to -4.833 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | hs_mj | 30 | 30/30 | 1.9e-09 | -0.1676 | -0.1891 to -0.1428 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | hs_ms | 30 | 13/30 | 0.58 | +0.095 | -0.66 to +1.09 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | echo_mj | 30 | 22/30 | 0.016 | -0.0044 | -0.0374 to +0.0315 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | key_update_mj | 30 | 20/30 | 0.099 | -0.035 | -0.0728 to +0.1293 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | key_update_ms | 30 | 12/29 | 0.46 | +0.08 | -0.81 to +1.02 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell f, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -4.849 | -4.861 to -4.831 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | hs_mj | 29 | 29/29 | 3.7e-09 | -0.3652 | -0.4085 to -0.3361 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | hs_ms | 29 | 0/29 | 3.7e-09 | +1.25 | +0.15 to +2.7 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | echo_mj | 29 | 25/29 | 0.0001 | -0.0186 | -0.035 to +0.0174 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | key_update_mj | 29 | 24/29 | 0.00055 | -0.0375 | -0.076 to +0.0977 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | key_update_ms | 29 | 14/29 | 1 | +0.06 | -0.56 to +0.69 |
| stop1 (final_e3b_main) vs wfi (final_e3_main), cell h, ideal | idle_mean_ma | 29 | 29/29 | 3.7e-09 | -4.856 | -4.867 to -4.847 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | hs_mj | 30 | 30/30 | 1.9e-09 | -0.8092 | -0.8765 to -0.7731 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | hs_ms | 30 | 12/29 | 0.46 | +0.085 | -1.13 to +1.33 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | echo_mj | 30 | 30/30 | 1.9e-09 | -0.0919 | -0.1067 to -0.0796 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | key_update_mj | 30 | 30/30 | 1.9e-09 | -0.0902 | -0.1136 to -0.0708 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | key_update_ms | 30 | 14/30 | 0.86 | +0.06 | -0.87 to +0.77 |
| stop1 (final_e3b_main) vs busy (final_e3_main), cell a, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -11.88 | -11.92 to -11.85 |

## Pass and day budget at 3.3 V

A 15-minute pass: one handshake, one key update, an echo every 10 s (90 echoes), idle the rest. A day: 6 passes; 'with idle between' adds the rest of the day at the same idle power (an upper bound: no deeper sleep was measured).

| cell | link | crypto | idle | pass mJ | pass mAh | idle share | handshake share | day (passes) mAh | day with idle between mAh |
|---|---|---|---|---|---|---|---|---|---|
| a | ideal | asm | busy (final_e3_main) | 36442 | 3.067 | 99.92 % | 0.018 % | 18.41 | 294.5 |
| a | ideal | asm | stop1 | 1187 | 0.100 | 98.19 % | 0.489 % | 0.60 | 9.4 |
| a | ideal | asm | wfi (final_e3_main) | 15553 | 1.309 | 99.85 % | 0.040 % | 7.86 | 125.6 |
| g | ideal | asm | stop1 | 1194 | 0.101 | 98.35 % | 0.340 % | 0.60 | 9.5 |
| g | ideal | asm | wfi (final_e3_main) | 15556 | 1.309 | 99.87 % | 0.028 % | 7.86 | 125.6 |
| f | ideal | asm | stop1 | 1198 | 0.101 | 98.37 % | 0.309 % | 0.60 | 9.5 |
| f | ideal | asm | wfi (final_e3_main) | 15583 | 1.312 | 99.87 % | 0.025 % | 7.87 | 125.9 |
| h | ideal | asm | stop1 | 1202 | 0.101 | 97.88 % | 0.811 % | 0.61 | 9.5 |
| h | ideal | asm | wfi (final_e3_main) | 15612 | 1.314 | 99.82 % | 0.065 % | 7.88 | 126.1 |
<!-- e3_report final_e3b_main end -->

<!-- e3_report final_e3b_lp begin -->
Generated by `python -m orchestrator.e3_report --campaign final_e3b_lp --baseline final_e3_main final_e3b_main --report` from data/raw/e3 (data/processed/e3/final_e3b_lp_*.csv). NUCLEO-L552ZE-Q at 110 MHz (nominal), supplied by the PPK2 at 3.3 V; the E2 client (wolfSSL DTLS 1.3) on the Pi ground pi4b. Each trial: a handshake, the first echo, then a 60 s session from the handshake's end with an echo every 10 s and a DTLS 1.3 key update (RFC 9147 §5.8) at 30 s, then close. Median (min–max) over the used trials of each run.

With the runs of final_e3_main, final_e3b_main (same seeds) as baselines; the counts include them. Trials: 120, ok 120; 0 left out for a PPK2 sample gap inside the trial (pulse shorter than the counter time by more than 50 ms beyond the run's drift: whole 64-sample blocks lost, invisible to the PPK2's 6-bit sample counter).

## Per cell: energy per event and idle power

| cell | link | crypto | idle | used | handshake mJ | handshake ms | echo mJ | key update mJ | key update ms | idle mA | idle mW |
|---|---|---|---|---|---|---|---|---|---|---|---|
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | wfi | 30/30 | 6.14 (6.12–6.18) | 161 (160–162) | 0.189 (0.154–0.204) | 0.513 (0.374–0.548) | 13.8 (13.3–14.1) | 5.233 (5.220–5.242) | 17.27 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | stop1lp | 30/30 | 6.00 (5.98–6.07) | 169 (168–170) | 0.211 (0.205–0.228) | 0.523 (0.505–0.538) | 16.4 (15.0–17.7) | 0.154 (0.152–0.163) | 0.51 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | busy | 30/30 | 6.62 (6.57–6.68) | 161 (160–162) | 0.257 (0.248–0.270) | 0.568 (0.547–0.589) | 13.8 (13.2–14.3) | 12.270 (12.245–12.320) | 40.49 |
| a (hybrid X25519MLKEM768 + P-256 cert) | ideal | asm | stop1 | 30/30 | 5.80 (5.78–5.83) | 161 (160–162) | 0.167 (0.160–0.170) | 0.477 (0.468–0.481) | 13.8 (13.2–14.2) | 0.393 (0.391–0.399) | 1.30 |

## Paired comparisons (B − A per trial, same seeds)

| comparison | metric | n | B lower | sign test p | median diff | range |
|---|---|---|---|---|---|---|
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | hs_mj | 30 | 30/30 | 1.9e-09 | -0.147 | -0.1797 to -0.1053 |
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | hs_ms | 30 | 0/30 | 1.9e-09 | +8.275 | +6.14 to +9.66 |
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | echo_mj | 30 | 0/30 | 1.9e-09 | +0.0247 | +0.0039 to +0.0603 |
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | key_update_mj | 30 | 6/30 | 0.0014 | +0.0157 | -0.0324 to +0.1352 |
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | key_update_ms | 30 | 0/30 | 1.9e-09 | +2.73 | +1.36 to +4.18 |
| stop1lp (final_e3b_lp) vs wfi (final_e3_main), cell a, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -5.078 | -5.085 to -5.064 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | hs_mj | 30 | 30/30 | 1.9e-09 | -0.6117 | -0.6963 to -0.5702 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | hs_ms | 30 | 0/30 | 1.9e-09 | +8.21 | +6.86 to +10.18 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | echo_mj | 30 | 30/30 | 1.9e-09 | -0.0452 | -0.0603 to -0.0276 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | key_update_mj | 30 | 30/30 | 1.9e-09 | -0.0496 | -0.0777 to -0.0098 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | key_update_ms | 30 | 0/30 | 1.9e-09 | +2.665 | +1.01 to +4.06 |
| stop1lp (final_e3b_lp) vs busy (final_e3_main), cell a, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -12.11 | -12.16 to -12.09 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | hs_mj | 30 | 0/30 | 1.9e-09 | +0.1979 | +0.1662 to +0.2502 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | hs_ms | 30 | 0/30 | 1.9e-09 | +8.175 | +6.26 to +10.11 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | echo_mj | 30 | 0/30 | 1.9e-09 | +0.0444 | +0.0368 to +0.0679 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | key_update_mj | 30 | 0/30 | 1.9e-09 | +0.0458 | +0.0292 to +0.0665 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | key_update_ms | 30 | 0/30 | 1.9e-09 | +2.755 | +1.47 to +3.92 |
| stop1lp (final_e3b_lp) vs stop1 (final_e3b_main), cell a, ideal | idle_mean_ma | 30 | 30/30 | 1.9e-09 | -0.2382 | -0.2438 to -0.2347 |

## Pass and day budget at 3.3 V

A 15-minute pass: one handshake, one key update, an echo every 10 s (90 echoes), idle the rest. A day: 6 passes; 'with idle between' adds the rest of the day at the same idle power (an upper bound: no deeper sleep was measured).

| cell | link | crypto | idle | pass mJ | pass mAh | idle share | handshake share | day (passes) mAh | day with idle between mAh |
|---|---|---|---|---|---|---|---|---|---|
| a | ideal | asm | busy (final_e3_main) | 36442 | 3.067 | 99.92 % | 0.018 % | 18.41 | 294.5 |
| a | ideal | asm | stop1 (final_e3b_main) | 1187 | 0.100 | 98.19 % | 0.489 % | 0.60 | 9.4 |
| a | ideal | asm | stop1lp | 484 | 0.041 | 94.69 % | 1.238 % | 0.24 | 3.7 |
| a | ideal | asm | wfi (final_e3_main) | 15553 | 1.309 | 99.85 % | 0.040 % | 7.86 | 125.6 |
<!-- e3_report final_e3b_lp end -->

