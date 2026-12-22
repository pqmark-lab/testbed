# docs/

Every document here, one line each, with the command that regenerates its tables where it has generated ones.
A report's tables come from `data/raw` (never edited); a test fails when a committed report's tables differ from
what its generator makes (`@pytest.mark.report_freshness`), so regenerate after any data change. Hand-written means
no generated tables: the text cites runs and commits.

## Reports

| document | what it reports | generator |
|---|---|---|
| [`e1_combined_report.md`](e1_combined_report.md) | E1: every library behind the harness (cycles, stack, flash, energy) on the boards (stage 12) | `python -m orchestrator.index --summaries` (with `orchestrator.e1_combined`) |
| [`leo_broad_validation.md`](leo_broad_validation.md) | `leo_broad` against Kwon & Yoon's stated link parameters: what matches, what differs, what E2 trials meet (the ground; no profile change) | `python -m orchestrator.leo_broad_validation` |
| [`e2_report.md`](e2_report.md) | E2 on the final campaign: the handshake over nine link conditions, the five failures | `python -m orchestrator.e2_final_report` (`--check`); the ideal-link shift block, paired: `python -m orchestrator.e2_ideal_shift` (`--check`) |
| [`e3_report.md`](e3_report.md) | E3 / E3b: energy per session on the Pi ground, the idle states, Stop 1 and stop1lp (stage 16) | `python -m orchestrator.e3_report --campaign final_e3_main --report` (then `final_e3b_main`, `final_e3b_lp` with their baselines; `--check` checks all six blocks; earlier campaigns `e3_main` and the E3b campaigns) |
| [`e4_report.md`](e4_report.md) | E4: firmware-signature delivery and verification on the board, resume across passes (stage 17) | `python -m orchestrator.e4_report --final --write docs/e4_report.md` (`--check` checks both blocks; final; without `--final` the earlier campaigns' block; sizes: `--sizes`) |

## The wolfSSL findings

| document | what it is | generator |
|---|---|---|
| [`wolfssl_ack_loop.md`](wolfssl_ack_loop.md) | DTLS 1.3 endless Finished/ACK loop on a slow link: host reproduction | hand-written; reproduce with `python -m orchestrator.e2_host --cell a --profile docs/wolfssl_ack_loop.yaml ...` |
| [`wolfssl_hrr_loss.md`](wolfssl_hrr_loss.md) | DTLS 1.3, cookie off: a lost HelloRetryRequest stalls the handshake | hand-written; `python -m orchestrator.e2_host --cell a --profile docs/wolfssl_hrr_loss.yaml ...` |
| [`wolfssl_repro/`](wolfssl_repro/) | the reproduction scripts the drafts cite (`repro.sh`, `hrr_repro.sh`, `slowlink.py`) | — |

## Procedures and the rig

| document | what it is | generator |
|---|---|---|
| [`wiring_l552zeq.md`](wiring_l552zeq.md) | NUCLEO-L552ZE-Q wiring: the PPK2 (E3) and the FTDI data link | hand-written |
| [`wiring_pico2.md`](wiring_pico2.md) | Raspberry Pi Pico 2 wiring: Debug Probe (SWD), the FTDI data link, the PPK2 (3V3 injection, later); checked against the Pico 2 datasheet and the 3-pin debug connector specification | hand-written (diagram `wiring_pico2.svg`) |

## Elsewhere

- `data/processed/`: the summaries (`python -m orchestrator.index --summaries`; `--check` compares them with a
  regeneration), and the per-experiment tables.
- `emulator/profiles/README.md`: the link profiles.
