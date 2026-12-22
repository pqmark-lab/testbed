"""Energy per E2 trial and per handshake from a whole-run PPK2 recording (stage 13, E3 preview).

An E2 run with ENERGY=1 (scripts/e2_run.sh) records the PPK2 for the whole run
(`orchestrator.energy record`): the MCU runs from the PPK2's VOUT, D0 watches the
client's trigger, which is high for each trial (bench_measure around trial_body:
context setup, handshake, one echoed record, close, free; firmware/e2_client/
e2_client.c). The recorder power-cycles the MCU once after flashing (as the E1
capture does) and records the power-on sample.

The n-th pulse after power-on is trial FIRST_TRIAL + n. Each trial's #tmark line
(e2_marks.csv) places the handshake inside its pulse: from handshake start
(before the key share is generated) to wolfSSL_connect()'s return, in counter
cycles from the trial's start, which is the rising edge to within the few
instructions between raising the trigger and reading the counter.

    trial_mj   the whole pulse
    hs_mj      [rise + hs_start, rise + hs_end): the handshake (handshake_ms)
    app_mj     [rise + hs_end, rise + app_end): the echoed record

E = sum(I * V * dt), dt = 10 us, I decoded as orchestrator.energy.decode; V is the
supply the MCU measured at boot (the banner's vdd_mv, VREFINT) when it has one,
else the setpoint. The client polls the link between trials (no sleep), so
there is no idle baseline to subtract: these are total energies, and the
gap between trials (mean_gap_ma) is reported beside them.

E3 session runs (stage 16; e2_session.csv from the #smark lines) are split further, each trial's pulse tiled
into segments, written one row per segment to RUN/e3_segments.csv:

    setup      [rise, hs_start): context and key-share setup before the handshake clock
    handshake  [hs_start, hs_end)
    echo       the first echo [hs_end, app_end) (seq 0), then each session echo [start, end) (seq 1, 2, ...)
    key_update [start, end): the KeyUpdate until its ACK
    idle       every stretch between the events above, up to the session's end mark (seq: its order)
    tail       [end, fall): close_notify, free

Over a 60 s session the counter and the PPK2's sample clock drift apart by tens of ppm, so session marks are placed
by the pulse's own scale (samples per counter millisecond: pulse samples / total_ms), which the handshake columns
of e2_energy.csv (at the nominal sample rate) keep as before. e2_energy.csv gains idle_ms, idle_mj, idle_mean_ma,
ku_mj, ku_ms, echo_mj (mean of the session echoes) and tail_mj for those runs.

    python -m orchestrator.e2_energy --run-dir RUN

Writes RUN/e2_energy.csv (one row per trial) and RUN/e2_energy.json. Exit status:
0 joined; 2 no recording; 5 the pulses do not match the trials (nothing written
but e2_energy.json, which says why).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

from orchestrator import energy as en

COLUMNS = ["trial", "result", "pulse_first_sample", "pulse_samples", "pulse_ms", "total_ms", "trial_mj",
           "trial_mean_ma", "hs_ms", "hs_mj", "hs_mean_ma", "app_mj", "lost_samples", "v_supply",
           "idle_ms", "idle_mj", "idle_mean_ma", "echo_mj", "ku_ms", "ku_mj", "tail_mj", "clock_log_flag_samples",
           "delivery_ms", "delivery_mj", "verify_ms", "verify_mj"]
SEGMENT_COLUMNS = ["trial", "segment", "seq", "first_sample", "samples", "ms", "mj", "mean_ma"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def banner_vdd_mv(vcp: Path) -> int | None:
    """vdd_mv of the last banner (the boot after the power cycle), or None when it did not measure."""
    mv = None
    for line in vcp.read_text(errors="replace").splitlines():
        if "#e2_client," in line:
            kv = dict(x.split("=", 1) for x in line[line.index("#e2_client,"):].split(",")[1:] if "=" in x)
            mv = int(kv["vdd_mv"]) if kv.get("vdd_mv", "").isdigit() and int(kv["vdd_mv"]) > 0 else None
    return mv


def integrate(cum: np.ndarray, a: int, b: int, v: float) -> float:
    """mJ over samples [a, b)."""
    return float((cum[b] - cum[a]) * 1e-6 * v / en.SAMPLE_HZ * 1e3)


def stream(path: Path, meta: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The recording's words (memory-mapped), the cumulative current in uA (cum[k]: samples [0, k)), the cumulative
    lost samples (lost[k], energy.lost_samples summed over [0, k)) and the trigger (D0), built chunk by chunk:
    about 13 bytes per sample, where decoding the whole stream at once needed > 15 GB for a 45 min run
    (2026-11-02, e3_main's leo_narrow runs)."""
    n = path.stat().st_size // en.SAMPLE_BYTES
    w = np.memmap(path, dtype="<u4", mode="r", shape=(n,)) if n else np.zeros(0, dtype="<u4")
    cum = np.zeros(n + 1)
    lost = np.zeros(n + 1, dtype=np.int64)
    d0 = np.zeros(n, dtype=np.int8)
    total, gone, prev = 0.0, 0, None
    for k, cur in en.decode_chunks(w, meta["modifiers"], meta["vdd_mv"]):
        part = np.asarray(w[k:k + len(cur)])
        cum[k + 1:k + 1 + len(cur)] = total + np.cumsum(cur)
        total = float(cum[k + len(cur)])
        ls = en.lost_samples(part if prev is None else np.concatenate([[prev], part]))
        ls = ls if prev is None else ls[1:]
        lost[k + 1:k + 1 + len(cur)] = gone + np.cumsum(ls)
        gone = int(lost[k + len(cur)])
        d0[k:k + len(cur)] = en.logic(part, 0)
        prev = part[-1]
    return w, cum, lost, d0


def session_segments(m: dict[str, str], events: list[dict[str, str]], a: int, b: int,
                     scale: float) -> list[tuple[str, int, int, int]]:
    """(segment, seq, first sample, end sample) tiling the pulse [a, b) of one session trial; `scale` is samples per
    counter cycle. Events are e2_session.csv rows (kind, seq, start, end in cycles from the trial's start)."""
    pos = lambda c: min(b, max(a, a + round(int(c) * scale)))  # noqa: E731
    marks = [("setup", 0, a, pos(m["hs_start"])), ("handshake", 0, pos(m["hs_start"]), pos(m["hs_end"])),
             ("echo", 0, pos(m["hs_end"]), pos(m["app_end"]))]
    end = b
    for e in sorted(events, key=lambda e: int(e["start"])):
        if e["kind"] == "end":
            end = pos(e["start"])
            continue
        marks.append((e["kind"], int(e["seq"]), pos(e["start"]), pos(e["end"])))
    marks.sort(key=lambda s: s[2])
    out: list[tuple[str, int, int, int]] = []
    cur, n_idle = a, 0
    for name, seq, s0, s1 in marks:
        if s0 > cur and name != "setup":
            n_idle += 1
            out.append(("idle", n_idle, cur, s0))
        out.append((name, seq, max(s0, cur), max(s1, cur)))
        cur = max(cur, s1)
    if end > cur:
        n_idle += 1
        out.append(("idle", n_idle, cur, end))
        cur = end
    out.append(("tail", 0, cur, b))
    return out


def analyse(run: Path) -> tuple[int, dict, list[dict[str, object]]]:
    meta = json.loads((run / "ppk2.json").read_text())
    w, cum, lost, d0 = stream(run / "ppk2_raw.bin", meta)
    on = int(meta.get("power_on_sample") or 0)
    spans, edges = en.pulses(d0, on)
    del d0
    rows = read_csv(run / "e2.csv")
    marks = {r["trial"]: r for r in read_csv(run / "e2_marks.csv")} if (run / "e2_marks.csv").exists() else {}
    e4 = {r["trial"]: r for r in read_csv(run / "e2_e4.csv")} if (run / "e2_e4.csv").exists() else {}
    session: dict[str, list[dict[str, str]]] = {}
    for e in read_csv(run / "e2_session.csv") if (run / "e2_session.csv").exists() else []:
        session.setdefault(e["trial"], []).append(e)
    mv = banner_vdd_mv(run / "vcp.log") if (run / "vcp.log").exists() else None
    v = mv / 1000 if mv else meta["vdd_mv"] / 1000
    info = {"samples": int(len(w)), "power_on_sample": on, "trigger_edges": edges, "trigger_pulses": len(spans),
            "trials": len(rows), "v_supply": v, "v_supply_source": "vrefint" if mv else "setpoint",
            "lost_samples": int(lost[-1])}
    # The recorder's clock log (2026-11-02): a diagnostic only. Its flags mark when the host received less than the
    # stream's rate, which is not sample loss: in e3b_qual and e3b_main, 10 of 11 flagged trials had pulses as long
    # as their run's others. Sample loss inside a pulse is judged by pulse against counter time (e3_report).
    clock_gaps = en.timing_gaps(en.read_clock(run / "ppk2_clock.csv")) if (run / "ppk2_clock.csv").exists() else None
    if clock_gaps is not None:
        info["clock_log_flags"] = [{"sample": s, "short": m} for s, m in clock_gaps]
    if len(spans) != len(rows):
        info["join"] = f"not joined: {len(spans)} trigger pulses after power-on for {len(rows)} trials"
        return 5, info, []
    hz = None
    out: list[dict[str, object]] = []
    gaps = [(spans[i][1], spans[i + 1][0]) for i in range(len(spans) - 1)]
    for (a, b), r in zip(spans, rows):
        hz = hz or float(r["clock_hz"])
        m = marks.get(r["trial"])
        row: dict[str, object] = {
            "trial": r["trial"], "result": r["result"], "pulse_first_sample": a, "pulse_samples": b - a,
            "pulse_ms": f"{1e3 * (b - a) / en.SAMPLE_HZ:.2f}", "total_ms": r["total_ms"],
            "trial_mj": f"{integrate(cum, a, b, v):.4f}",
            "trial_mean_ma": f"{(cum[b] - cum[a]) / (b - a) / 1e3:.3f}",
            "lost_samples": int(lost[b] - lost[a + 1]) if b > a else 0, "v_supply": f"{v:.3f}",
            # a flag noted in the clock interval [s, s + ~1 s) belongs to the pulse when that interval overlaps it
            # (until 2026-11-02 this read the inter-pulse list, which shadowed the flags' name: always 0)
            "clock_log_flag_samples": "" if clock_gaps is None else sum(
                m for s, m in clock_gaps if s < b and s + en.SAMPLE_HZ * en.CLOCK_LOG_S > a)}
        if m and int(m["hs_end"]) > int(m["hs_start"]):
            s0 = a + round(int(m["hs_start"]) / hz * en.SAMPLE_HZ)
            s1 = min(b, a + round(int(m["hs_end"]) / hz * en.SAMPLE_HZ))
            row.update({"hs_ms": f"{1e3 * (s1 - s0) / en.SAMPLE_HZ:.2f}", "hs_mj": f"{integrate(cum, s0, s1, v):.4f}",
                        "hs_mean_ma": f"{(cum[s1] - cum[s0]) / max(1, s1 - s0) / 1e3:.3f}"})
            if int(m["app_end"]) > int(m["hs_end"]):
                s2 = min(b, a + round(int(m["app_end"]) / hz * en.SAMPLE_HZ))
                row["app_mj"] = f"{integrate(cum, s1, s2, v):.4f}"
        d4 = e4.get(r["trial"])
        if d4 and float(r["total_ms"] or 0) > 0 and int(d4["vf_end"]) > 0:
            # E4 (stage 17): delivery [dl_start, dl_end) and verification [vf_start, vf_end), placed by the pulse's scale
            sc = (b - a) / (float(r["total_ms"]) * 1e-3 * hz)
            pos = lambda c: min(b, max(a, a + round(int(c) * sc)))  # noqa: E731
            d0, d1, v0, v1 = pos(d4["dl_start"]), pos(d4["dl_end"]), pos(d4["vf_start"]), pos(d4["vf_end"])
            row.update({"delivery_ms": f"{1e3 * (d1 - d0) / en.SAMPLE_HZ:.2f}", "delivery_mj": f"{integrate(cum, d0, d1, v):.4f}",
                        "verify_ms": f"{1e3 * (v1 - v0) / en.SAMPLE_HZ:.2f}", "verify_mj": f"{integrate(cum, v0, v1, v):.4f}"})
        ev = session.get(r["trial"])
        if m and ev and float(r["total_ms"] or 0) > 0 and int(m["app_end"]) > int(m["hs_end"]):
            segs = session_segments(m, ev, a, b, (b - a) / (float(r["total_ms"]) * 1e-3 * hz))
            row["_segments"] = [{"trial": r["trial"], "segment": n, "seq": q, "first_sample": s0, "samples": s1 - s0,
                                 "ms": f"{1e3 * (s1 - s0) / en.SAMPLE_HZ:.3f}", "mj": f"{integrate(cum, s0, s1, v):.4f}",
                                 "mean_ma": f"{(cum[s1] - cum[s0]) / max(1, s1 - s0) / 1e3:.4f}"}
                                for n, q, s0, s1 in segs]
            idle = [(s0, s1) for n, _, s0, s1 in segs if n == "idle"]
            n_idle = sum(s1 - s0 for s0, s1 in idle)
            e_idle = sum(integrate(cum, s0, s1, v) for s0, s1 in idle)
            echoes = [integrate(cum, s0, s1, v) for n, q, s0, s1 in segs if n == "echo" and q > 0]
            ku = [(s0, s1) for n, _, s0, s1 in segs if n == "key_update"]
            row.update({"idle_ms": f"{1e3 * n_idle / en.SAMPLE_HZ:.1f}", "idle_mj": f"{e_idle:.4f}",
                        "idle_mean_ma": f"{e_idle / v / (n_idle / en.SAMPLE_HZ):.4f}" if n_idle else "",
                        "echo_mj": f"{sum(echoes) / len(echoes):.4f}" if echoes else "",
                        "ku_ms": f"{1e3 * (ku[0][1] - ku[0][0]) / en.SAMPLE_HZ:.3f}" if ku else "",
                        "ku_mj": f"{integrate(cum, *ku[0], v):.4f}" if ku else "",
                        "tail_mj": f"{integrate(cum, segs[-1][2], segs[-1][3], v):.4f}"})
        out.append(row)
    widths = [abs(float(o["pulse_ms"]) - float(o["total_ms"])) for o in out if o["total_ms"]]
    info.update({"join": f"{len(spans)} pulses joined to {len(rows)} trials",
                 "pulse_vs_counter_ms_max": max(widths) if widths else None,
                 "mean_gap_ma": float(np.mean([(cum[g1] - cum[g0]) / (g1 - g0) / 1e3 for g0, g1 in gaps if g1 > g0]))
                 if gaps else None,
                 "lost_samples_in_pulses": int(sum(int(o["lost_samples"]) for o in out))})
    return 0, info, out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", type=Path, required=True)
    args = ap.parse_args(argv)
    run: Path = args.run_dir
    if not (run / "ppk2_raw.bin").exists() or not (run / "ppk2.json").exists():
        print(f"e2_energy: {run}: no PPK2 recording", file=sys.stderr)
        return 2
    status, info, rows = analyse(run)
    (run / "e2_energy.json").write_text(json.dumps(info, indent=2) + "\n")
    if status:
        print(f"e2_energy: {info['join']}", file=sys.stderr)
        return status
    segments = [s for r in rows for s in r.pop("_segments", [])]
    with (run / "e2_energy.csv").open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n", restval="")
        wr.writeheader()
        wr.writerows(rows)
    if segments:
        with (run / "e3_segments.csv").open("w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=SEGMENT_COLUMNS, lineterminator="\n")
            wr.writeheader()
            wr.writerows(segments)
    hs = sorted(float(r["hs_mj"]) for r in rows if r.get("hs_mj") and r["result"] == "ok")
    print(f"e2_energy: {info['join']}; median handshake {hs[len(hs) // 2] if hs else float('nan'):.3f} mJ, "
          f"pulse vs counter within {info['pulse_vs_counter_ms_max']:.2f} ms, lost in pulses "
          f"{info['lost_samples_in_pulses']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
