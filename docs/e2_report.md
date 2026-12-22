# E2: the handshake over the link (final campaign)

The DTLS 1.3 handshake of the L552 client (wolfSSL, `CRYPTO=asm`, `THROTTLE=on`) against the Pi ground's server,
over the emulated links, from the final matrix: `final_e2_main`, 72 runs, tag `final-2026-11-07-complete-2`. Each cell
pairs a key exchange with an authentication (`firmware/e2_client/e2_cells.c`); each run is one cell on one link
condition, 100 trials (30 on leo_broad, nb_iot and ot_serial), seeded per trial. The ground is `pi4b` with the
FTDI at a 1 ms latency timer (lt1); its link and server run on the Pi, so the laptop–Pi network is outside the
measured path (`docs/ground.md`).

## Correction, 2026-11-16: late-server trials

From 2026-11-05 (`aaa075e9`) to 2026-11-16 (`b2338e49`) the ground's controller waited up to 2.0 s for a trial's server
session to end before starting the next trial's server, while the client starts its next trial 1 s after a row. After
a failed handshake (whose session never ends by itself) or a lost close_notify, the next trial's first ClientHello could
reach the previous trial's server; a completed trial then took one RTO longer (+5 s at RTO 5 s). Every run records it:
`e2.json` `server_margin` (the server ready less than 100 ms before the trial's first datagram, or after it). Found
while explaining the paper-1 run's B3 (2026-11-16); fixed in `b2338e49`.

**The rule** (the project, 2026-11-16; `orchestrator/server_late.py`): a late-server trial is not a valid
duration sample. The handshake medians in the tables below leave such trials out; the table "Late-server trials"
gives their counts and the medians as measured with them. A failure on one would be a knock-on failure, reported
apart. `data/raw` is unchanged.

**In `final_e2_main`:** 113 completed handshakes in 39 of its 72 runs were late-server trials; none of its
handshake failures was on one (all 3 were in step). Leaving them out moves a run's median handshake time by
−4.90 % to +1.04 %. Campaigns before 2026-11-05 predate the defect; the survey of every run is
`data/processed/e2/late_server.csv`.

## Results

<!-- e2_final_report begin -->
### Handshake time, ms (median of completed handshakes, late-server trials left out)

| cell | ideal | leo_broad 0 | leo_broad 120 | leo_broad 240 | leo_narrow 0 | leo_narrow 120 | leo_narrow 240 | nb_iot | ot_serial |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| a | 160.9 | 550.1 | 232.9 | 212.0 | 17,956 | 4,450 | 3,513 | 3,748 | 3,791 |
| b | 264.5 | 1,030 | 336.0 | 315.8 | 120,609 | 26,437 | 16,877 | 8,333 | 22,282 |
| c | 329.8 | 1,224 | 401.4 | 380.9 | 132,608 | 37,756 | 28,005 | 10,177 | 25,128 |
| d | 147.8 | 534.1 | 220.0 | 1,210 | 17,376 | 4,319 | 3,407 | 3,710 | 3,685 |
| e | 131.1 | 432.1 | 191.4 | 1,173 | 14,728 | 3,903 | 3,082 | 2,620 | 3,413 |
| f | 96.8 | 235.8 | 131.1 | 1,120 | 7,118 | 1,763 | 1,385 | 1,849 | 1,666 |
| g | 120.6 | 508.9 | 192.6 | 1,184 | 14,746 | 3,799 | 2,996 | 2,582 | 3,347 |
| h | 250.2 | 1,015 | 321.9 | 1,313 | 100,470 | 25,279 | 16,720 | 8,245 | 22,074 |

### Late-server trials: completed and left out of the medians / failed (knock-on); median as measured, ms

The ground swapped servers up to 2 s after a trial while the client waited 1 s (2026-11-05 to 2026-11-16, fixed in `b2338e49`), so a trial could start against the previous trial's server; a completed one then took one RTO longer. By the rule of 2026-11-16 (`orchestrator/server_late.py`) such a trial is not a valid duration sample: the medians above leave it out, and this table gives the counts and the median as measured with them. A failure on a late trial would be a knock-on failure.

| cell | ideal | leo_broad 0 | leo_broad 120 | leo_broad 240 | leo_narrow 0 | leo_narrow 120 | leo_narrow 240 | nb_iot | ot_serial |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| a | – | – | – | – | 11 / 0; 17,958 | 3 / 0; 4,450 | 2 / 0; 3,513 | 3 / 0; 3,785 | – |
| b | – | – | – | – | 6 / 0; 119,362 | 3 / 0; 26,453 | 3 / 0; 16,878 | – | 1 / 0; 22,517 |
| c | – | – | – | – | 3 / 0; 132,226 | 3 / 0; 37,741 | 4 / 0; 28,005 | 3 / 0; 10,702 | – |
| d | – | 1 / 0; 534.1 | 1 / 0; 220.0 | – | 4 / 0; 17,395 | 3 / 0; 4,320 | 3 / 0; 3,407 | 3 / 0; 3,747 | 1 / 0; 3,685 |
| e | – | – | – | – | 7 / 0; 15,163 | 3 / 0; 3,903 | 2 / 0; 3,082 | 1 / 0; 2,620 | – |
| f | – | 1 / 0; 235.8 | 1 / 0; 131.1 | – | 5 / 0; 7,197 | 4 / 0; 1,763 | – | 2 / 0; 1,849 | 1 / 0; 1,666 |
| g | – | – | – | – | 6 / 0; 14,925 | 2 / 0; 3,799 | 2 / 0; 2,996 | 1 / 0; 2,582 | – |
| h | – | 1 / 0; 1,015 | 1 / 0; 321.9 | – | 3 / 0; 99,922 | 2 / 0; 25,279 | 6 / 0; 16,722 | – | 1 / 0; 22,366 |

### Completion (completed / trials)

| cell | ideal | leo_broad 0 | leo_broad 120 | leo_broad 240 | leo_narrow 0 | leo_narrow 120 | leo_narrow 240 | nb_iot | ot_serial |
| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| a | 100/100 | 30/30 | 30/30 | 30/30 | 99/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| b | 100/100 | 30/30 | 30/30 | 30/30 | 99/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| c | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 27/30 |
| d | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| e | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| f | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| g | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 30/30 |
| h | 100/100 | 30/30 | 30/30 | 30/30 | 100/100 | 100/100 | 100/100 | 30/30 | 30/30 |

### Traffic of one handshake, ideal link

| cell | key exchange | authentication | round trips | datagrams up / down | bytes up / down |
| --- | --- | --- | --: | --: | --: |
| a | X25519MLKEM768 | p256 | 3 | 4 / 7 | 2,866 / 2,139 |
| b | X25519MLKEM768 | mldsa44 | 3 | 4 / 10 | 2,866 / 8,190 |
| c | X25519MLKEM768 | mldsa65 | 3 | 4 / 13 | 2,866 / 10,710 |
| d | ML-KEM-768 | p256 | 3 | 3 / 7 | 2,777 / 2,107 |
| e | X25519MLKEM768 | psk | 3 | 4 / 5 | 1,804 / 1,531 |
| f | X25519 | p256 | 3 | 3 / 7 | 473 / 1,051 |
| g | ML-KEM-768 | psk | 3 | 4 / 5 | 2,958 / 1,491 |
| h | ML-KEM-768 | mldsa44 | 3 | 3 / 10 | 2,777 / 8,158 |

Generated by `python -m orchestrator.e2_final_report` from `final_e2_main` (72 runs, 4,395 of 4,400 trials completed). Conditions: the link profile and the pass phase, the seconds into the satellite pass at which every trial starts (`restart`: each trial starts the profile over; the profiles without a pass do not change over time); RTO 1 s on ideal, leo_broad and ot_serial, 2 s on nb_iot, 5 s on leo_narrow; MTU 1400 (ideal, leo_broad), 1280 (nb_iot), 256 (leo_narrow, ot_serial).
<!-- e2_final_report end -->

## Findings

### 1. The five trials that did not complete (4,395 of 4,400)

| run | cell | link | phase | seed | result | signature |
| --- | --- | --- | --- | --: | --- | --- |
| 0019 | c | ot_serial | – | 1, 23, 29 | `hs_fail` (−308) | ~199 s, 8–9 client retransmissions |
| 0048 | a | leo_narrow | 0 | 93 | `app_timeout` | handshake ok; the echo timed out after 3 retries (~30 s) |
| 0051 | b | leo_narrow | 0 | 22 | `app_timeout` | handshake ok; the server sent the echo (`stopped_after_echo`), the board never received it |

- **The two `app_timeout` are new**; the same seeds completed in `e2_main` at the same phase. They are a property of
  seeded, time-varying links (`emulator/loss.py`): each trial seeds one Gilbert–Elliott generator per direction
  (`SeedSequence([seed, trial])`) and draws once per frame, with the loss probabilities in force at the frame's start
  time, which leo_narrow varies over the pass. The final ground answers faster, so frames start at other times; the
  same draws meet other probabilities, and after the first frame whose fate differs the sequences part. For seed 22
  (cell b) the first 144 frames match `e2_main`'s, drops included; afterwards the losses fall on 40-byte ACK frames and
  then on the 86-byte echo exchange: the ground's echo reply is lost three times and one echo retry once (`link.csv`
  frames 188-200 of trial 21; corrected 2026-11-14, a review: this said "the 40-byte echo frames"). For seed 93 (cell a) the interleaving differs from the start: the client's Finished (82 B) is dropped once and its
  resend gets through, and the trial ends with four dropped 86-byte frames, the echo and its three retries (trial 92,
  frames 38-44; corrected 2026-11-14). **A seeded link fixes the loss draws per trial and
  direction, not which packet is lost: a change in timing moves losses between packets.**

### 2. leo_broad at phase 240: a median that flips, not a different mechanism

Cells d–h show 1.1–1.3 s at phase 240 against 0.2–0.4 s for a–c. Late in the pass about half of every cell's
trials pay one 1 s client RTO: 14 of 30 in a, b and c, 19–22 of 30 in d–h (at phase 120, 2–3 of 30). With fewer than
15 slow trials the median is a fast one; with more, a slow one. So the 1 s step in the median reflects a modest
difference in the share of slow trials. For this condition the share of trials over 1 s is the better summary than the
median, and the report's paired comparisons use the trials, not the medians.

| cell | trials over 1 s, phase 120 | phase 240 | median ms, phase 240 |
| --- | --: | --: | --: |
| a | 2/30 | 14/30 | 212.0 |
| b | 2/30 | 14/30 | 315.8 |
| c | 2/30 | 14/30 | 380.9 |
| d | 3/30 | 19/30 | 1,210 |
| e | 3/30 | 19/30 | 1,173 |
| f | 3/30 | 22/30 | 1,120 |
| g | 3/30 | 19/30 | 1,184 |
| h | 3/30 | 19/30 | 1,313 |

(Counts from each run's `e2.csv`, completed trials; RTO 1 s on leo_broad.)
