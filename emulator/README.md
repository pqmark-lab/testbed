# emulator: serial ⇄ UDP link emulator

Bridges SLIP-framed packets on a serial port (the MCU under test) to UDP
datagrams (the ground station) and back. Every frame, in each direction, goes
through an emulated link defined by a YAML profile:

- fixed one-way **delay**
- **data rate** with queueing: a frame occupies the link for `length / rate`
  seconds and waits behind earlier frames
- **MTU**: larger frames are dropped and logged as `oversize`, never fragmented
- optional **transmit buffer** (`queue_limit_bytes`): a frame that does not
  fit is dropped and logged as `drop_queue_full`
- two-state **Gilbert-Elliott loss**, seeded with `--seed`
- optional **pass**: rate, loss (and delay) vary over time along breakpoints,
  and the link closes after `duration_s`

Python 3.12 to 3.14. Runtime dependencies are numpy, PyYAML and pyserial (only
needed in hardware mode); pytest is needed for the tests. No hardware is
needed for the demo or the tests.

## Five-minute start (no hardware)

From the repo root:

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m pytest tests/emulator -q        # ~7 s, 64 tests

# 10 s of echo traffic through a 9600 bps, 50 ms, 2 % loss serial link
python -m emulator --profile ot_serial --seed 1 --loop --duration 10 --log runs/ot_serial.csv
```

On a fresh clone, setup plus the test suite took 17 s on the development
laptop. The demo prints (actual output from one run):

```
emulator: profile ot_serial (continuous), seed 1, loopback
profile ot_serial, seed 1: ran 10.021 s, ended by duration_limit
  mcu_to_ground  total    101  forward    100  drop      1  oversize      0  queue full      0  bytes forwarded 6400  (1 of the drops were queued at link close)
  ground_to_mcu  total     99  forward     96  drop      3  oversize      0  queue full      0  bytes forwarded 6144
demo: sent 101, echoed 96 (95.0 %), RTT min 207.2 ms, median 207.5 ms, max 208.7 ms
```

The expected RTT is 2 × (50 ms delay + 64 B ÷ 1200 B/s) = 206.7 ms. Frame
counts can differ by one or two between runs, because the demo traffic runs
in real time and the number of frames sent in 10 s varies. For a given frame
sequence, the loss pattern is fixed by the seed.

In `--loop` mode a fake MCU sends a 64-byte frame every 100 ms
(`--loop-frame-bytes`, `--loop-interval`) and a fake ground station echoes
everything back. Try `--profile leo_narrow`. At the horizon that link carries
only 300 B/s, so the queue builds up and the round-trip time grows visibly.
With `--loop-frame-bytes 200` the offered load (2000 B/s) exceeds the link
for the whole run, so the 64 KiB transmit buffer fills and frames start to
be logged as `drop_queue_full`.

## Hardware mode

```sh
python -m emulator --profile leo_narrow --seed 1 --log data/raw/e2/run01.csv \
    --serial /dev/ttyUSB0 --baud 115200 \
    --udp-bind 0.0.0.0:5000 --udp-peer 192.168.50.2:5000
```

- **Serial side:** each SLIP frame (RFC 1055, `END`=0xC0, `ESC`=0xDB) is one
  packet, followed inside the frame by its CRC-16/CCITT-FALSE (poly 0x1021,
  init 0xFFFF, high byte first, escaped like the payload; since stage 9,
  both directions). A frame with an invalid escape is discarded rather than
  passed on altered; a frame failing its CRC is discarded, logged as
  `crc_drop` and counted (`crc drop` in the summary). Frames the emulator
  sends to the serial side carry the CRC too; the board counts its own
  failures (`rx_crc_dropped`). The time a frame spends on the physical UART (`10 × length /
  baud`) comes on top of the emulated link.
- **UDP side:** one datagram is one frame. Datagrams are accepted from any
  source, and every frame is sent to `--udp-peer`.
- A **pass** profile exits by itself at `duration_s` and prints the summary.
  A continuous profile runs until `--duration` or Ctrl-C.

## Profiles

| Profile      | Kind       | Rate              | Delay   | Loss                                   | MTU  | Queue  |
| ------------ | ---------- | ----------------- | ------- | -------------------------------------- | ---- | ------ |
| `leo_narrow` | 8 min pass | 2400→9600→2400 bps | 8→3→8 ms | bursty GE, 8 % at horizon → 2 % at peak | 256  | 64 KiB |
| `leo_broad`  | 8 min pass | 100 k→1 M→100 kbps | 8→3→8 ms | 1 %, plus 30 % for 50 ms at t = 240 s    | 1500 | 64 KiB |
| `nb_iot`     | continuous | 20 kbps           | 200 ms  | 5 % independent                        | 1280 | 4 KiB  |
| `ot_serial`  | continuous | 9600 bps          | 50 ms   | 2 % independent                        | 256  | 4 KiB  |
| `ideal`      | continuous | 1 Gbps            | 0       | none                                   | 1500 | none   |

Values marked "Assumption" in the YAML comments (the MTUs, the queue
limits, and the leo_broad delay) are placeholders, not measurements. Pass profiles follow
elevation `e(t) = sin(π t / 480)`; the comments in each file show how the
breakpoints were derived.

RTO check (stage 8c): with `--rto-ms R` (and `--mtu M`, default the
profile's MTU) the emulator refuses to start, exit status 2, when one
datagram takes longer than R/2 to serialise at the profile's slowest rate:
`M x 8 / min(rate_bps) > R / 2`. Past that point a sender's retransmission
timer fires while its own flight is still on the wire, and copies queue
behind the original. `--allow-rto-collapse` runs anyway; the meta sidecar
then records `tags: [allow_rto_collapse]`. `--check` only runs the check.
At RTO 1000 ms, leo_narrow (256 B at 2400 bit/s: 853 ms) and nb_iot
(1280 B at 20 kbit/s: 512 ms) are refused; leo_broad (120 ms) passes.

Flight check (2026-10-23): `--flight SIDE:RTO_MS:BYTES` (repeatable, SIDE
client or server) compares that side's largest handshake flight with its
RTO, `BYTES x 8 / min(rate_bps) > RTO_MS`. It is reported (`emulator:
flight_collapse_SIDE: ...`) and recorded in the meta sidecar
(`flight_check`, and `tags: [flight_collapse_SIDE]`), not refused: refusal
stays on the datagram rule above. `scripts/e2_run.sh` passes both sides'
flights when the cell, cookie and MTU are in
`data/processed/e2/e2_flight_size.csv` (`orchestrator/e2_flight_size.py`,
measured from the link logs), and the datagram rule alone otherwise. At
MTU 256 on leo_narrow, cell b's second ClientHello (1576 B) takes 5253 ms
and its server flight (8965 B) 29.9 s.

Schema (all keys required unless marked optional):

```yaml
name: my_link
description: optional free text
delay_ms: 50
rate_bps: 9600              # bits per second
mtu_bytes: 256
queue_limit_bytes: 4096     # optional; or {mcu_to_ground: 4096, ground_to_mcu: 8192}
drop_frames: {ground_to_mcu: [5]}  # optional: drop these frames (1-based, per direction) on top of the loss model
gilbert_elliott:
  p_good_to_bad: 0.02       # per-frame transition probabilities
  p_bad_to_good: 0.2
  p_loss_good: 0.01         # per-frame loss probability in each state
  p_loss_bad: 0.5
pass:                       # optional
  duration_s: 480
  breakpoints:              # mappings, or lists [t_s, rate_bps, p_loss_good, p_loss_bad(, delay_ms)]
    - {t_s: 0,   rate_bps: 2400, p_loss_good: 0.038, p_loss_bad: 0.5, delay_ms: 8}
    - {t_s: 240, rate_bps: 9600, p_loss_good: 0.007, p_loss_bad: 0.15, delay_ms: 3}
```

`queue_limit_bytes` is the transmit buffer for each direction separately.
An integer applies to both directions; in the mapping form, a direction that
is left out is unbounded. It must be at least `mtu_bytes`. Without the key,
the queue is unbounded, which was the behaviour before v0.2.

Breakpoints are interpolated linearly and held constant outside their
range. Two breakpoints at the same `t_s` make a step. `delay_ms` per
breakpoint is an extension beyond the four required fields; it falls back to
the top-level value when absent. The transition probabilities stay fixed over
a pass, and only the per-state loss probabilities follow the breakpoints.
Stationary loss is `(1 − π_B)·p_loss_good + π_B·p_loss_bad`, where `π_B =
p_good_to_bad / (p_good_to_bad + p_bad_to_good)`.

## Link semantics, precisely

For each direction, independently (implemented in `link.py`):

1. `length > mtu_bytes` → `oversize`. The frame does not enter the queue or
   occupy the link.
2. If `queue_limit_bytes` is set and the bytes buffered at `arrival` plus
   `length` exceed it → `drop_queue_full`. The buffer holds every accepted
   frame until its transmission ends, including the one being sent. A
   rejected frame does not occupy the link and does not advance the loss
   model, since it never reached the channel.
3. `start = max(arrival, link_free_at)`. The rate, loss and delay used are the
   values in force at `start`. Then `link_free_at = start + length / rate`.
4. If the link closes before the transmission ends, the frame is dropped. The
   summary counts these as "queued at link close", separately from channel
   loss.
5. Otherwise the Gilbert-Elliott model decides: `drop`, or delivery at
   `start + length / rate + delay`. A lost frame still used its link time.

Delay is pipelined (frames in flight do not block
the next transmission). When a pass closes, frames already in flight are
still delivered. Each direction draws from its own random stream (spawned
from `--seed` with `numpy.random.SeedSequence`), so given the same frame
sequence, a run reproduces the same loss pattern exactly.

## Logs

`--log run.csv` writes one row per frame:

| column           | meaning                                                         |
| ---------------- | --------------------------------------------------------------- |
| `timestamp`      | seconds since the bridge started (frame arrival at the emulator) |
| `direction`      | `mcu_to_ground` or `ground_to_mcu`                              |
| `length`         | decoded frame length in bytes                                   |
| `action`         | `forward`, `drop`, `oversize`, `drop_queue_full`, `crc_drop` (serial frame failed its CRC; `length` includes the 2 CRC bytes), `trial_start` / `trial_end` (a trial marker, below) or `flushed` (in flight at a trial marker, never delivered) |
| `queue_delay_ms` | time spent waiting for the link; empty for `oversize`, `drop_queue_full` and `crc_drop` |

and `run.csv.meta.json`, which records the seed, profile name, path and
SHA-256, command line, start time (UTC, milliseconds), the trial phase mode,
Python/numpy/emulator versions and the final summary.

## Trials and the pass phase

A client that runs trials back to back (the E2 client) sends a 14-byte
**trial marker** on the serial side before each trial and an end marker
after the last; the bridge consumes them (format in `emulator/trials.py`).
At each trial marker, unless the mode is `continuous`, the bridge starts the
pass over at the trial's phase, reseeds both loss models from
(`--seed`, trial index) and drops the previous trial's frames still in
flight. So trial *k* of two runs with the same seed sees the same link
(rate, delay, loss draws for the same frame sequence), wherever earlier
trials left the pass.

`--trial-phase MODE` (or `trial_phase:` at the top of a profile; the command
line wins):

| mode | trial *k* starts at |
| --- | --- |
| `restart` (default) | pass time 0 (for leo_narrow: the horizon, 2400 bit/s) |
| `SECONDS` | that pass time, e.g. `240` for leo_narrow's peak |
| `seeded` | a pass time drawn uniformly from (seed, *k*) |
| `continuous` | wherever the single pass from bridge start has got to (no reset; the behaviour before stage 9) |

Until the first marker a pass profile runs from bridge start as before.
After it, a trial outliving its pass finds the link closed (frames dropped)
until the next marker, and the bridge keeps running until stopped.

`--log run.csv` also writes `run_trials.csv` (`link_trials.csv` for
`link.csv`): a row when each trial starts (`end` = `open`, counters
empty) and its complete row when it ends (readers take the last row per
trial; a killed run keeps the start rows). `link.csv` is flushed row by
row. Columns: `trial`, `t_s` (marker time), `pass_phase_s`,
`rate_bps`, `delay_ms`, `p_loss_good`, `p_loss_bad` (the link at trial start),
`mode`, `loss_seed` (`seed:trial`), frame counts per direction
(`up_frames`, `up_forward`, `up_drop`, `up_crc_drop`, `down_frames`,
`down_forward`, `down_drop`), `flushed`, `crc_drop_down` (from the client's
own count, carried in the markers) and `end` (`next_trial`, `end_marker` or
`bridge_stop`).

## Python API

```python
from emulator import Bridge, FrameLog, load_profile, loopback_pair

profile = load_profile("leo_broad")            # bundled name or a path
bridge_mcu, mcu = loopback_pair()              # give one end to the bridge, keep the other
bridge_gnd, ground = loopback_pair()
bridge = Bridge(profile, bridge_mcu, bridge_gnd, seed=7, log=FrameLog("run.csv"))
summary = bridge.run()                         # blocks until the pass ends; use threads for traffic
```

`LinkDirection` is pure and takes explicit times, so you can study a profile
offline without running the bridge:

```python
import numpy as np
from emulator import GilbertElliott, LinkDirection, load_profile

p = load_profile("leo_narrow")
link = LinkDirection(p, GilbertElliott(p.loss, np.random.default_rng(1)), close_at=p.pass_duration_s)
decisions = [link.submit(t, 200) for t in np.arange(0, 480, 1.0)]
```

The public names are listed in `emulator/__init__.py` (`__all__`).

## Tests

`python -m pytest tests/emulator` covers:

- rate limiting and queueing, delay, MTU drop, transmit-buffer limit, and
  pass expiry (exact, in virtual time, plus end-to-end through loopback)
- Gilbert-Elliott statistics over 100k frames (fixed seed): loss rate and
  bad-state fraction within 1 %
- bundled profile values, SLIP framing, the CLI and log sidecar
- Python 3.11 syntax compatibility and the allowed-imports rule

Why the 1 % bound uses a fast-mixing channel: over 100k frames, the loss
estimate for leo_narrow's bursty parameters spreads by about 1.8 % (relative)
across seeds. So that case is tested at 5 %, together with its burst lengths.

The end-to-end tests run in real time with 100 ms of upper slack. Under a
fully saturated CPU, 1 run in 110 failed with the earlier 50 ms slack.

## Layout

| module         | role                                                      |
| -------------- | --------------------------------------------------------- |
| `profile.py`   | YAML schema, validation, time interpolation (`LinkProfile`) |
| `loss.py`      | Gilbert-Elliott model, per-direction seeded streams       |
| `link.py`      | per-direction MTU/buffer/rate/loss/close decisions (pure) |
| `slip.py`      | SLIP encoder and incremental decoder, CRC-16 per frame    |
| `endpoints.py` | serial, UDP and in-process loopback endpoints             |
| `bridge.py`    | threads, delivery heap, run summary                       |
| `framelog.py`  | per-frame CSV and JSON sidecar                            |
| `demo.py`      | loopback echo traffic for `--loop`                        |
| `cli.py`       | `python -m emulator`                                      |
