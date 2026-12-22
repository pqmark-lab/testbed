"""PPK2 energy capture: power the board from the PPK2, record current and the trigger, join them to harness rows.

The Nordic PPK2 runs in source-meter mode and is the MCU's only supply
(JP5 on the NUCLEO-L552ZE-Q, docs/wiring_l552zeq.md). Its logic port D0
watches the harness trigger, which is high during each measured operation.

    python -m orchestrator.energy --ppk2 /dev/serial/by-id/usb-Nordic_Semiconductor_PPK2_<sn>-if01 \\
        --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --image build/.../harness_l552zeq.elf \\
        --tty /dev/serial/by-id/usb-FTDI_<sn>-if00-port0 --baud 115200 --after '#end,' --until '\\n' \\
        --clock-hz 20043521 --out-dir data/raw/e1/<board>/<lib>/<commit>/<run>

Sequence:
  1. PPK2: source meter, --vdd-mv (3300 mV), output on; the MCU gets power.
  2. OpenOCD programs the image (program verify reset exit).
  3. Power cycle: VOUT off for --off-ms (500 ms), then on. The board boots
     from power-on reset, so the debug port OpenOCD used is released (its
     clocks would otherwise add about 2 mA). Recording starts before the
     cycle; serial input from before power-on is discarded.
  4. The serial output (the FTDI link) is written to serial.csv as it
     arrives, until --until after --after.
  5. The PPK2 stream (100 kHz, 4-byte samples) is written to ppk2_raw.bin as
     it arrives.
The image must be built with IDLE_MS: after its header (the banner) it idles
with the trigger low. idle_ma is the mean current over the --idle-s window
that ends --idle-guard-s before the first trigger edge, i.e. the last 2 s of
the idle. On the L552 the current settles about 4 s after power-on (3.6 ->
2.8 mA at 20 MHz, LAB_NOTEBOOK 2026-10-19), so scripts/e1_harness.sh builds
with IDLE_MS=8000: the window is 5.9-7.9 s after boot, and the first
operation starts after the transient.

Outputs in --out-dir:
  serial.csv            raw bytes from the serial port, as received
  ppk2_raw.bin          raw PPK2 samples, as received (git-ignored; its
                        SHA-256 is in ppk2.json and in the manifest)
  energy.csv            harness rows (schema v3) with energy_mj and
                        v_supply filled: the n-th trigger pulse is the n-th
                        data row (setup rows raise no pulse)
  energy_segments.csv   one line per pulse: samples, width, mean current,
                        total and dynamic energy
  ppk2.json             PPK2 metadata and calibration, sample counts, lost
                        samples, edge count, idle window and idle_ma

Energy of a pulse: E = sum(I * V * dt) over its samples, dt = 1 / 100 kHz.
V is the supply the MCU measured at boot from VREFINT (the image's "#vdd,<mV>,..."
line after the header, bench_platform_vdd_mv(); about 0.5 % uncertainty)
when the capture has one, else the source-meter setpoint --vdd-mv (3.300 V).
ppk2.json records both (v_setpoint, vdd_measured) and which one was used
(v_supply, v_supply_source = vrefint | setpoint); energy.csv's v_supply
column is the value used. The PPK2's own current decoding keeps the
setpoint: it is the device's calibration input. Dynamic energy:
E - idle_ma * V * width.

Current is decoded as ppk2-api 0.9.2 does it (PPK2_API.get_samples: the
device's calibration, then its spike filter after range switches);
decode() reproduces it exactly and tests/orchestrator/test_energy.py checks
that against the library.

The PPK2 switches VOUT off when its port is closed. To keep the MCU powered
between captures (clock check, plain runs, the manifest's OpenOCD probe):

    python -m orchestrator.energy hold --ppk2 <port> [--vdd-mv 3300]

holds VOUT on until it is terminated (SIGTERM / SIGINT).

An E2 run with energy (scripts/e2_run.sh ENERGY=1) records the whole run instead:

    python -m orchestrator.energy record --ppk2 <port> --out-dir <run dir>

holds VOUT on and writes the stream to ppk2_raw.bin from the start; SIGUSR1
(orchestrator.capture --power-cycle-pid, right after flashing) power-cycles the
MCU once, as above, and writes power_on.json with the power-on sample; SIGUSR2
ends the recording and writes ppk2.json, VOUT staying on (the manifest's probe
follows); SIGTERM ends it all. orchestrator/e2_energy.py joins the
pulses (one per trial) to the trials.

Exit status: 0 joined; 2 timeout; 3 flashing failed; 4 a serial port (PPK2
or data link) disappeared: partial serial.csv and ppk2_raw.bin are kept,
ppk2.json says why, nothing is joined; 5 the pulses do not match the rows
(energy.csv not written).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np
import serial

from orchestrator import e1_summary
from orchestrator.capture import flash

SAMPLE_HZ = 100_000
SAMPLE_BYTES = 4
CLOCK_LOG_S = 1.0  # the recorder notes (host time, samples received) this often: ppk2_clock.csv
GAP_MIN_SAMPLES = 2000  # a lasting step of this many samples (20 ms) is a gap; USB jitter is made up next second
PPK2_BAUD = 9600  # ignored by the CDC device; what ppk2-api sets

# Sample word (Nordic pc-nrfconnect-ppk): ADC bits 0-13, range 14-16,
# counter 18-23 (+1 per sample, mod 64), logic port D0-D7 24-31.
ADC_MASK = 0x3FFF
COUNTER_SHIFT, COUNTER_MOD = 18, 64
LOGIC_SHIFT = 24
ADC_MULT = 1.8 / 163840  # ppk2-api
SPIKE_ALPHA, SPIKE_ALPHA5, SPIKE_SAMPLES = 0.18, 0.06, 3  # ppk2-api

ENERGY_COLS = ["energy_mj", "v_supply"]


class PortLost(Exception):
    """A serial port (PPK2 or data link) disappeared mid-run."""


# ---------------------------------------------------------------------------
# PPK2 stream decoding (offline, from ppk2_raw.bin)
# ---------------------------------------------------------------------------

def words(raw: bytes) -> np.ndarray:
    """Whole 4-byte little-endian sample words of a raw stream."""
    n = len(raw) // SAMPLE_BYTES
    return np.frombuffer(raw[:n * SAMPLE_BYTES], dtype="<u4")


DECODE_CHUNK = 1 << 22  # samples per decode step (2026-11-02): bounded memory for whole-run recordings


class Decoder:
    """Current in uA per sample, exactly as ppk2-api 0.9.2's get_samples(), fed in chunks.

    Calibration is vectorised; the spike filter (exponential averages, used for SPIKE_SAMPLES samples after each
    range switch) runs as a loop, as in the library, because its state carries across the whole stream: the
    decoder keeps that state between chunks, so feeding a stream in any chunks gives the same values as feeding
    it whole (2026-11-02: decoding a 35-45 min E3 recording at once needed > 15 GB, its Python lists ~32 B per
    sample, and the kernel killed orchestrator.e2_energy)."""

    def __init__(self, modifiers: dict, vdd_mv: float) -> None:
        self.tables = {k: np.array([float(modifiers[k][str(i)]) for i in range(5)]) for k in ("O", "R", "UG", "GS", "GI", "S", "I")}
        self.vdd_mv = vdd_mv
        self.ra = self.ra4 = None
        self.prev_range = None
        self.consecutive = 0
        self.after_spike = 0

    def feed(self, w: np.ndarray) -> np.ndarray:
        t = self.tables
        rng = np.minimum((w >> 14) & 7, 4).astype(np.int64)
        adc = ((w & ADC_MASK) * 4).astype(np.float64)
        r_no_gain = (adc - t["O"][rng]) * (ADC_MULT / t["R"][rng])
        val = t["UG"][rng] * (r_no_gain * (t["GS"][rng] * r_no_gain + t["GI"][rng])
                              + (t["S"][rng] * (self.vdd_mv / 1000) + t["I"][rng]))
        out = val.copy()
        a, a5 = SPIKE_ALPHA, SPIKE_ALPHA5
        ra, ra4, prev_range = self.ra, self.ra4, self.prev_range
        consecutive, after_spike = self.consecutive, self.after_spike
        for i, (x, r) in enumerate(zip(val.tolist(), rng.tolist())):
            prev_ra, prev_ra4 = ra, ra4
            ra = x if ra is None else a * x + (1 - a) * ra
            ra4 = x if ra4 is None else a5 * x + (1 - a5) * ra4
            if prev_range is None:
                prev_range = r
            if prev_range != r or after_spike > 0:
                if prev_range != r:
                    consecutive = 0
                    after_spike = SPIKE_SAMPLES
                else:
                    consecutive += 1
                if r == 4:
                    if consecutive < 2:
                        ra, ra4 = prev_ra, prev_ra4
                    out[i] = ra4
                else:
                    out[i] = ra
                after_spike -= 1
            prev_range = r
        self.ra, self.ra4, self.prev_range = ra, ra4, prev_range
        self.consecutive, self.after_spike = consecutive, after_spike
        return out * 1e6


def decode_chunks(w: np.ndarray, modifiers: dict, vdd_mv: float, chunk: int = DECODE_CHUNK):
    """(first sample, current in uA) per chunk of `w`, in order; the same values as decode(w)."""
    d = Decoder(modifiers, vdd_mv)
    for k in range(0, len(w), chunk):
        yield k, d.feed(np.asarray(w[k:k + chunk]))


def decode(w: np.ndarray, modifiers: dict, vdd_mv: float) -> np.ndarray:
    """Current in uA per sample, exactly as ppk2-api 0.9.2's get_samples() (Decoder over the whole stream)."""
    if len(w) == 0:
        return np.zeros(0)
    return np.concatenate([c for _, c in decode_chunks(w, modifiers, vdd_mv)])


def logic(w: np.ndarray, channel: int = 0) -> np.ndarray:
    return ((w >> (LOGIC_SHIFT + channel)) & 1).astype(np.int8)


def lost_samples(w: np.ndarray) -> np.ndarray:
    """Samples missing before each sample, from the 6-bit counter (a gap of
    64 or more is undercounted by a multiple of 64)."""
    c = ((w >> COUNTER_SHIFT) & (COUNTER_MOD - 1)).astype(np.int64)
    lost = np.zeros(len(w), dtype=np.int64)
    if len(w) > 1:
        lost[1:] = (np.diff(c) - 1) % COUNTER_MOD
    return lost


def timing_gaps(clock: list[tuple[float, int]], min_samples: int = GAP_MIN_SAMPLES,
                k: int = 3) -> list[tuple[int, int]]:
    """DIAGNOSTIC, NOT A LOSS DETECTOR (2026-11-02): on real recordings 10 of 11 flagged trials had lost no samples
    (their pulses as long as their run's others); only a 3.3 s loss was real. The host's receive timing is not the
    stream's. Kept to show when the host fell behind; sample loss is judged by pulse against counter time.

    Samples the stream lost, from the recorder's clock log (host seconds, samples received): (sample index where
    the step happened, missing samples) for every lasting step down of at least `min_samples` in the cumulative
    residual (samples received minus the stream's median rate x host time). A lasting step: the median residual
    of the k entries after the interval, minus that of the k entries up to it. USB delivery jitters by ~2 % per
    second, but a short interval is made up by the next, so jitter is no step; a loss stays (2026-11-02: the first
    version flagged single short intervals, 11-17 ms, on a bench recording without loss)."""
    if len(clock) < 2 * k + 1:
        return []
    t = np.array([c[0] for c in clock])
    n = np.array([c[1] for c in clock], dtype=np.float64)
    dt, dn = np.diff(t), np.diff(n)
    ok = dt > 0
    rate = float(np.median(dn[ok] / dt[ok]))
    r = n - rate * (t - t[0])
    out: list[tuple[int, int]] = []
    i = k - 1
    while i < len(r) - k:
        step = float(np.median(r[i + 1:i + 1 + k]) - np.median(r[i + 1 - k:i + 1]))
        if -step >= min_samples:
            # where: of the intervals around the window's edge, the one that fell shortest of its time
            cand = [m for m in range(max(0, i - 1), min(len(dn), i + 2))]
            m = max(cand, key=lambda m: rate * dt[m] - dn[m])
            out.append((int(n[m]), int(round(-step))))
            i += k  # one step, not each window that contains it
        else:
            i += 1
    return out


def read_clock(path: Path) -> list[tuple[float, int]]:
    with path.open() as fh:
        next(fh)
        return [(float(t), int(n)) for t, n in (line.strip().split(",") for line in fh if line.strip())]


def pulses(d0: np.ndarray, start: int = 0) -> tuple[list[tuple[int, int]], int]:
    """High pulses of the trigger from sample `start` on, as [first, end)
    sample ranges, and the number of edges seen. A pulse still high at the
    end of the trace is not a pulse (its edge is counted)."""
    seg = d0[start:]
    diff = np.diff(seg.astype(np.int16))
    rises = list(np.flatnonzero(diff == 1) + 1 + start)
    falls = list(np.flatnonzero(diff == -1) + 1 + start)
    n_edges = len(rises) + len(falls)
    if seg.size and seg[0] == 1 and falls and (not rises or falls[0] < rises[0]):
        falls.pop(0)  # high at the start: not a pulse of this run
    out = [(int(r), int(f)) for r, f in zip(rises, falls)]
    return out, n_edges


def idle_window(first_rise: int, after: int, idle_s: float, guard_s: float) -> tuple[int, int] | None:
    """[a, b) samples: idle_s long, ending guard_s before the first rise, and
    starting after `after` (power-on + boot)."""
    b = first_rise - int(guard_s * SAMPLE_HZ)
    a = b - int(idle_s * SAMPLE_HZ)
    return (a, b) if a >= after else None


# ---------------------------------------------------------------------------
# Joining pulses to harness rows
# ---------------------------------------------------------------------------

def harness_lines(serial_bytes: bytes) -> tuple[list[str], list[str]]:
    """(header fields, data lines) of a text-mode harness capture: from the
    last header line on, '#' lines skipped."""
    text = serial_bytes.decode("ascii", errors="replace")
    lines = e1_summary.from_header(text.splitlines())
    if lines is None:
        return [], []
    head = lines[0].split(",")
    body = [l for l in lines[1:] if l.strip() and not l.startswith("#")]
    return head, body


def vdd_line(serial_bytes: bytes) -> dict | None:
    """The image's "#vdd,<mV>,<sum>,<n>,<cal>" line (harness main_board.c), or None;
    mv = 0 means the board did not measure."""
    for line in serial_bytes.decode("ascii", errors="replace").splitlines():
        if line.startswith("#vdd,"):
            f = line.strip().split(",")[1:]
            if len(f) == 4 and all(x.isdigit() for x in f):
                return {"mv": int(f[0]), "sum": int(f[1]), "n": int(f[2]), "cal": int(f[3])}
    return None


def supply(meta: dict, serial_bytes: bytes) -> float:
    """Set v_setpoint, vdd_measured, v_supply, v_supply_source in `meta`; return V for I*V*dt."""
    meta["v_setpoint"] = meta["vdd_mv"] / 1000
    vd = vdd_line(serial_bytes)
    meta["vdd_measured"] = vd
    if vd is not None and vd["mv"] > 0:
        meta["v_supply"], meta["v_supply_source"] = vd["mv"] / 1000, "vrefint"
    else:
        meta["v_supply"], meta["v_supply_source"] = meta["v_setpoint"], "setpoint"
    return meta["v_supply"]


def join(head: list[str], body: list[str], segs: list[dict], v_supply: float,
         trigger_ops: list[str] | None = None) -> list[dict[str, str]]:
    """Harness rows with energy_mj and v_supply; segs[i] belongs to the i-th
    non-setup row (with trigger_ops: the i-th row of those operations, the only ones that raised the trigger; R1,
    2026-11-18). Raises ValueError when the counts differ."""
    rows = list(csv.DictReader(io.StringIO("\n".join([",".join(head), *body]))))
    for c in ENERGY_COLS:
        if c not in head:
            raise ValueError(f"header has no {c} column (schema v3 needed)")
    measured = [r for r in rows if r["op"] != "setup" and (not trigger_ops or r["op"] in trigger_ops)]
    if len(measured) != len(segs):
        raise ValueError(f"{len(segs)} trigger pulses for {len(measured)} measured rows")
    for r, s in zip(measured, segs):
        r["energy_mj"] = f"{s['energy_mj']:.6f}"
        r["v_supply"] = f"{v_supply:.3f}"
    return rows


def segment_table(w: np.ndarray, current_ua: np.ndarray, spans: list[tuple[int, int]], v_supply: float,
                  idle_ma: float | None) -> list[dict]:
    dt = 1.0 / SAMPLE_HZ
    lost = lost_samples(w)
    cum = np.concatenate([[0.0], np.cumsum(current_ua)])
    cum_lost = np.concatenate([[0], np.cumsum(lost)])
    out = []
    for a, b in spans:
        n = b - a
        e_mj = (cum[b] - cum[a]) * 1e-6 * v_supply * dt * 1e3
        width_s = n * dt
        out.append({
            "first_sample": a, "samples": n, "width_us": width_s * 1e6,
            "mean_ma": (cum[b] - cum[a]) / n / 1e3 if n else float("nan"),
            "energy_mj": e_mj,
            "energy_dyn_mj": e_mj - idle_ma * 1e-3 * v_supply * width_s * 1e3 if idle_ma is not None else None,
            "lost_samples": int(cum_lost[b] - cum_lost[a + 1]) if n else 0,
        })
    return out


# ---------------------------------------------------------------------------
# PPK2 device
# ---------------------------------------------------------------------------

class PPK2:
    """The PPK2 in source-meter mode, through ppk2-api's command set."""

    def __init__(self, port: str):
        from ppk2_api.ppk2_api import PPK2_API  # imported here: decoding needs only numpy
        self.api = PPK2_API(port, timeout=0.05, write_timeout=1, exclusive=True)
        self.port = port
        # A previous process may have left it streaming: stop and drain first,
        # or the metadata read sees sample bytes.
        self.api.stop_measuring()
        self._drain()
        meta_ok = False
        for _ in range(3):
            try:
                meta_ok = bool(self.api.get_modifiers())
            except UnicodeDecodeError:
                meta_ok = False
            if meta_ok:
                break
            self.api.stop_measuring()
            self._drain()
        if not meta_ok:
            raise RuntimeError(f"PPK2 on {port}: no metadata (is this the PPK2's first interface?)")
        self.modifiers = self.api.modifiers

    def _drain(self) -> None:
        time.sleep(0.2)
        while self.api.ser.read(65536):
            pass

    def source(self, mv: int) -> None:
        self.api.use_source_meter()
        self.api.set_source_voltage(mv)

    def power(self, on: bool) -> None:
        self.api.toggle_DUT_power("ON" if on else "OFF")

    def start(self) -> None:
        self.api.start_measuring()

    def stop(self) -> None:
        try:
            self.api.stop_measuring()
        except Exception:  # noqa: BLE001 - the port may be gone
            pass

    def read(self) -> bytes:
        try:
            return self.api.ser.read(65536)
        except (serial.SerialException, OSError) as e:
            raise PortLost(f"PPK2 {self.port}: {e}") from e


class Recorder(threading.Thread):
    """Reads the PPK2 stream into a file as it arrives; remembers why it stopped. Every CLOCK_LOG_S it notes the
    host's monotonic time and the samples received so far (`clock`), from which timing_gaps() finds samples the
    stream lost in whole 64-sample blocks: the 6-bit sample counter cannot see those (2026-11-02, E3)."""

    def __init__(self, ppk: PPK2, path: Path):
        super().__init__(daemon=True)
        self.ppk, self.path = ppk, path
        self.quit = threading.Event()
        self.nbytes = 0
        self.error: str | None = None
        self.clock: list[tuple[float, int]] = []

    def run(self) -> None:
        t0 = time.monotonic()
        next_log = t0
        with self.path.open("wb") as f:
            while not self.quit.is_set():
                try:
                    chunk = self.ppk.read()
                except PortLost as e:
                    self.error = str(e)
                    return
                if chunk:
                    f.write(chunk)
                    self.nbytes += len(chunk)
                now = time.monotonic()
                if now >= next_log:
                    self.clock.append((now - t0, self.nbytes // SAMPLE_BYTES))
                    next_log += CLOCK_LOG_S
            f.flush()

    def write_clock(self, path: Path) -> None:
        with path.open("w") as fh:
            fh.write("host_s,samples\n")
            fh.writelines(f"{t:.6f},{n}\n" for t, n in self.clock)

    def sample_index(self) -> int:
        return self.nbytes // SAMPLE_BYTES


def read_serial(port: serial.Serial, out: Path, until: bytes, after: bytes, timeout: float,
                rec: Recorder) -> tuple[bytes, bool, int | None]:
    """Append the port's bytes to `out` as they arrive, until `until` after
    `after`. Returns (bytes, complete, sample index when the header arrived)."""
    buf = bytearray()
    banner_at = None
    deadline = time.monotonic() + timeout
    with out.open("wb") as f:
        while time.monotonic() < deadline:
            if rec.error:
                raise PortLost(rec.error)
            try:
                chunk = port.read(4096)
            except (serial.SerialException, OSError) as e:
                raise PortLost(f"data link {port.port}: {e}") from e
            if not chunk:
                continue
            buf += chunk
            f.write(chunk)
            f.flush()
            if banner_at is None and b"schema," in buf:
                banner_at = rec.sample_index()
            i = buf.find(after) if after else 0
            if i >= 0 and buf.find(until, i + len(after)) >= 0:
                return bytes(buf), True, banner_at
    return bytes(buf), False, banner_at


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def analyse(out_dir: Path, meta: dict, idle_s: float, guard_s: float, clock_hz: float | None,
            trigger_ops: list[str] | None = None) -> int:
    """Decode ppk2_raw.bin, segment by D0, join with serial.csv; write
    energy.csv, energy_segments.csv; fill `meta`. Returns the exit status."""
    raw = (out_dir / "ppk2_raw.bin").read_bytes()
    w = words(raw)
    serial_bytes = (out_dir / "serial.csv").read_bytes()
    v = supply(meta, serial_bytes)
    cur = decode(w, meta["modifiers"], meta["vdd_mv"])
    d0 = logic(w, 0)
    on = meta["power_on_sample"]
    spans, n_edges = pulses(d0, on)
    lost = lost_samples(w)
    meta.update({"samples": int(len(w)), "lost_samples": int(lost.sum()),
                 "lost_samples_after_power_on": int(lost[on + 1:].sum()) if len(w) > on + 1 else 0,
                 "trigger_edges": n_edges, "trigger_pulses": len(spans)})

    head, body = harness_lines(serial_bytes)
    idle_ma = None
    if spans:
        win = idle_window(spans[0][0], meta.get("banner_sample") or on, idle_s, guard_s)
        if win is not None:
            idle_ma = float(cur[win[0]:win[1]].mean() / 1e3)
            meta["idle_window_samples"] = list(win)
            meta["idle_sd_ma"] = float(cur[win[0]:win[1]].std() / 1e3)
        else:
            meta["idle_window_samples"] = None
            meta["idle_note"] = (f"no {idle_s} s idle window between the banner and the first pulse: "
                                 "image built without IDLE_MS?")
    meta["idle_ma"] = idle_ma

    segs = segment_table(w, cur, spans, v, idle_ma)
    rows = [r for r in csv.DictReader(io.StringIO("\n".join([",".join(head), *body])))] if head else []
    measured = [r for r in rows if r["op"] != "setup" and (not trigger_ops or r["op"] in trigger_ops)]
    with (out_dir / "energy_segments.csv").open("w", newline="") as f:
        cols = ["pulse", "alg", "op", "iter", "first_sample", "samples", "width_us", "elapsed_us",
                "mean_ma", "energy_mj", "energy_dyn_mj", "lost_samples"]
        wr = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        wr.writeheader()
        for i, s in enumerate(segs):
            r = measured[i] if i < len(measured) else {}
            el = (1e6 * int(r["elapsed"]) / clock_hz) if r and clock_hz else None
            wr.writerow({"pulse": i, "alg": r.get("alg", ""), "op": r.get("op", ""), "iter": r.get("iter", ""),
                         "first_sample": s["first_sample"], "samples": s["samples"],
                         "width_us": f"{s['width_us']:.0f}", "elapsed_us": "" if el is None else f"{el:.1f}",
                         "mean_ma": f"{s['mean_ma']:.4f}", "energy_mj": f"{s['energy_mj']:.6f}",
                         "energy_dyn_mj": "" if s["energy_dyn_mj"] is None else f"{s['energy_dyn_mj']:.6f}",
                         "lost_samples": s["lost_samples"]})
    lost_in = sum(s["lost_samples"] for s in segs)
    meta["lost_samples_in_pulses"] = lost_in
    try:
        joined = join(head, body, segs, v, trigger_ops)
    except ValueError as e:
        meta["join"] = f"not joined: {e}"
        print(f"energy: {e}", file=sys.stderr)
        return 5
    with (out_dir / "energy.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        wr.writeheader()
        wr.writerows(joined)
    meta["join"] = f"{len(segs)} pulses joined to {len(measured)} rows"
    if lost_in:
        print(f"energy: WARNING {lost_in} samples lost inside pulses (energies there read low)", file=sys.stderr)
    return 0


def hold(argv: list[str]) -> int:
    """Keep VOUT on until terminated."""
    import signal
    ap = argparse.ArgumentParser(prog="orchestrator.energy hold", description=hold.__doc__)
    ap.add_argument("--ppk2", required=True)
    ap.add_argument("--vdd-mv", type=int, default=3300)
    args = ap.parse_args(argv)
    ppk = PPK2(args.ppk2)
    ppk.source(args.vdd_mv)
    ppk.power(True)
    done = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    print(f"energy hold: VOUT {args.vdd_mv} mV on {args.ppk2}", flush=True)
    done.wait()
    return 0


def record(argv: list[str]) -> int:
    """Hold VOUT on and record the PPK2 stream (E2): SIGUSR1 power-cycles the MCU once, SIGUSR2 ends the
    recording (ppk2.json written, VOUT kept on), SIGTERM / SIGINT ends both."""
    import signal
    ap = argparse.ArgumentParser(prog="orchestrator.energy record", description=record.__doc__)
    ap.add_argument("--ppk2", required=True)
    ap.add_argument("--vdd-mv", type=int, default=3300)
    ap.add_argument("--off-ms", type=int, default=500, help="VOUT off time of the power cycle (SIGUSR1)")
    ap.add_argument("--out-dir", type=Path, required=True,
                    help="writes ppk2_raw.bin and ppk2.json, power_on.json after the power cycle")
    args = ap.parse_args(argv)
    out: Path = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    meta: dict = {"vdd_mv": args.vdd_mv, "v_supply": args.vdd_mv / 1000, "sample_hz": SAMPLE_HZ,
                  "off_ms": args.off_ms, "ppk2_port": args.ppk2, "mode": "record (E2: whole run, power cycle on SIGUSR1)",
                  "decoder": "orchestrator.energy.decode (= ppk2-api 0.9.2 get_samples)"}
    ppk = PPK2(args.ppk2)
    meta["modifiers"] = ppk.modifiers
    done, cycle, stop = threading.Event(), threading.Event(), threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: done.set())
    signal.signal(signal.SIGINT, lambda *_: done.set())
    signal.signal(signal.SIGUSR1, lambda *_: cycle.set())
    signal.signal(signal.SIGUSR2, lambda *_: stop.set())
    ppk.source(args.vdd_mv)
    ppk.power(True)
    rec = Recorder(ppk, out / "ppk2_raw.bin")
    ppk.start()
    rec.start()
    print(f"energy record: VOUT {args.vdd_mv} mV on {args.ppk2}, recording to {out / 'ppk2_raw.bin'}", flush=True)
    status, finished = 0, False

    def finish() -> None:
        rec.quit.set()
        rec.join(timeout=5)
        ppk.stop()  # stops the stream; VOUT stays on while the port is open
        meta["samples"] = rec.sample_index()
        rec.write_clock(out / "ppk2_clock.csv")
        if (out / "ppk2_raw.bin").exists():
            meta["ppk2_raw_sha256"] = sha256(out / "ppk2_raw.bin")
        (out / "ppk2.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(f"energy record: {meta['samples']} samples{'; ' + meta['aborted'] if 'aborted' in meta else ''}",
              flush=True)

    try:
        while not done.is_set():
            if not finished and cycle.is_set() and "power_on_sample" not in meta:
                # Power-on reset after flashing: the debug port OpenOCD used is released (as the E1 capture).
                meta["power_off_sample"] = rec.sample_index()
                ppk.power(False)
                # The capture clears its VCP buffer while the MCU is off, never after power-on (2026-11-02: clearing
                # after power_on.json appeared discarded the start of the banner in 7 of 13 E3 runs).
                (out / "power_off.json").write_text(json.dumps({"power_off_sample": meta["power_off_sample"]}) + "\n")
                time.sleep(args.off_ms / 1000)
                meta["power_on_sample"] = rec.sample_index()
                ppk.power(True)
                (out / "power_on.json").write_text(json.dumps({"power_on_sample": meta["power_on_sample"]}) + "\n")
            if not finished and rec.error:
                meta["aborted"], status = rec.error, 4
            if not finished and (stop.is_set() or rec.error):
                finish()
                finished = True
            done.wait(0.05)
    finally:
        if not finished:
            finish()
    return status


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["hold"]:
        return hold(argv[1:])
    if argv[:1] == ["record"]:
        return record(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ppk2", required=True, help="PPK2 serial port (its first interface, ...-if01)")
    ap.add_argument("--vdd-mv", type=int, default=3300, help="source-meter output voltage, mV")
    ap.add_argument("--off-ms", type=int, default=500, help="VOUT off time of the power cycle after flashing")
    ap.add_argument("--idle-s", type=float, default=2.0, help="idle window length, s")
    ap.add_argument("--idle-guard-s", type=float, default=0.1, help="gap between the idle window and the first pulse")
    ap.add_argument("--tail-s", type=float, default=0.5, help="PPK2 recording after the terminator, s")
    ap.add_argument("--cfg", required=True, action="append", help="OpenOCD config file (repeat)")
    ap.add_argument("--search-dir", type=Path, help="OpenOCD -s search directory")
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--adapter-serial", default="", help="ST-LINK serial, when several are attached")
    ap.add_argument("--tty", required=True, help="data link (FTDI) serial port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--until", default="\n")
    ap.add_argument("--after", default="#end,")
    ap.add_argument("--timeout", type=float, default=7200.0, help="seconds to wait after power-on")
    ap.add_argument("--clock-hz", type=float, help="core clock, for elapsed_us in energy_segments.csv")
    ap.add_argument("--trigger-ops", default="",
                    help="'+'-separated operations that raised the trigger (R1 RNG_TRIGGER_OPS); default: every row")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args(argv)

    out: Path = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    meta: dict = {"vdd_mv": args.vdd_mv, "v_supply": args.vdd_mv / 1000, "sample_hz": SAMPLE_HZ,
                  "off_ms": args.off_ms, "idle_s": args.idle_s, "idle_guard_s": args.idle_guard_s,
                  "ppk2_port": args.ppk2, "tty": args.tty,
                  "decoder": "orchestrator.energy.decode (= ppk2-api 0.9.2 get_samples)"}
    status = 0
    ppk = PPK2(args.ppk2)
    meta["modifiers"] = ppk.modifiers
    rec = None
    try:
        ppk.source(args.vdd_mv)
        ppk.power(True)
        time.sleep(0.3)
        with serial.Serial(args.tty, args.baud, timeout=0.1) as port:
            result = flash(args.cfg, args.image, args.search_dir, args.adapter_serial)
            (out / "openocd.log").write_text(result.stdout + result.stderr)
            if result.returncode != 0:
                sys.stderr.write(result.stdout + result.stderr)
                return 3
            rec = Recorder(ppk, out / "ppk2_raw.bin")
            ppk.start()
            rec.start()
            time.sleep(0.2)
            meta["power_off_sample"] = rec.sample_index()
            ppk.power(False)
            time.sleep(args.off_ms / 1000)
            port.reset_input_buffer()
            meta["power_on_sample"] = rec.sample_index()
            ppk.power(True)
            try:
                data, ok, banner = read_serial(port, out / "serial.csv", args.until.encode(), args.after.encode(),
                                               args.timeout, rec)
            except PortLost as e:
                meta["aborted"] = str(e)
                status = 4
            else:
                meta["banner_sample"] = banner
                if not ok:
                    meta["aborted"] = f"timeout after {args.timeout} s"
                    status = 2
                time.sleep(args.tail_s)
    except (serial.SerialException, OSError) as e:
        meta["aborted"] = f"serial port lost: {e}"
        status = 4
    finally:
        if rec is not None:
            rec.quit.set()
            rec.join(timeout=5)
            if rec.error and status == 0:
                meta["aborted"], status = rec.error, 4
        ppk.stop()
        # VOUT stays on: the board's USB still powers the ST-LINK and the FTDI,
        # whose idle-high lines must not back-feed an unpowered MCU.

    if (out / "ppk2_raw.bin").exists():
        meta["ppk2_raw_sha256"] = sha256(out / "ppk2_raw.bin")
    if status == 0:
        ops = [o for o in args.trigger_ops.split("+") if o and o != "all"] or None
        if ops:
            meta["trigger_ops"] = ops
        status = analyse(out, meta, args.idle_s, args.idle_guard_s, args.clock_hz, ops)
    (out / "ppk2.json").write_text(json.dumps(meta, indent=2) + "\n")
    idle = meta.get("idle_ma")
    print(f"energy: {out} status {status}; pulses {meta.get('trigger_pulses')}, edges {meta.get('trigger_edges')}, "
          f"idle {'n/a' if idle is None else f'{idle:.3f} mA'}, lost samples {meta.get('lost_samples')}")
    if status == 4:
        print(f"energy: {meta.get('aborted')}; partial serial.csv and ppk2_raw.bin kept", file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
