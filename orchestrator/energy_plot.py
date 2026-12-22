"""Energy figures from a PPK2 energy run: a full-run overview and a zoom on one iteration.

    python -m orchestrator.energy_plot --run data/raw/e1/l552zeq/<lib>/<commit>/<run> \\
        [--zoom-iter 10] [--overview-points 4000] [--out-dir DIR] [--overwrite]

Run automatically at the end of every energy run (scripts/e1_harness.sh,
ENERGY=1); callable on any energy run, archived ones included.

Inputs, from the run directory (orchestrator/energy.py):
  ppk2_raw.bin          the samples, decoded with energy.decode() (ppk2-api's
                        calibration and spike filter) and the run's ppk2.json
                        modifiers. If the file is absent (a fresh clone), the
                        run's archive is read instead: its row of
                        data/archive_index.csv, at any recorded location that
                        exists (or build/archive/, where an archive was staged
                        before 2026-11-01).
  ppk2.json             power-on sample, idle window, idle_ma, V used
  energy_segments.csv   pulse k -> alg, op, iter, width, energy_mj (the CSV
                        energy.py joined to the harness rows)

Figures (light style; the subtitle gives the core clock, the supply V used
for the energies with its source, measured or setpoint, and idle_ma):
  <run_id>_overview   power-on to the end of the last pulse, current
                      downsampled to at most --overview-points points
                      (per-bin minimum and maximum, so no peak is lost),
                      D0-high intervals shaded per operation, idle window
                      hatched, idle level dashed
  <run_id>_iter<k>    iteration --zoom-iter (default 10) of the run's
                      algorithm at full resolution (every sample), each
                      operation shaded and labelled from the CSV (op,
                      energy, pulse width), 2 ms of context on each side

Each figure is written as SVG (committed, data/processed/<e1|e2>/figures/)
and PNG (git-ignored, for a quick look). Both are written without
timestamps (fixed SVG hash salt, no Date / Software metadata), so a figure
is reproducible from its run. Replacing a committed figure needs
--overwrite (orchestrator/outputs.py).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tarfile
from pathlib import Path

import numpy as np

from orchestrator.energy import SAMPLE_HZ, decode, logic, pulses, words

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "data" / "archive_index.csv"
OP_COLOURS = {"keypair": "#8DB3E2", "encaps": "#F5B98B", "decaps": "#9ED39A", "sign": "#F2A0A0",
              "verify": "#C3B3E6", "sign_mu": "#D9C2A7"}
LINE = "#2B2B2B"
IDLE = "#3A78B5"


def raw_bytes(run: Path) -> tuple[bytes, str]:
    """ppk2_raw.bin of the run, and where it came from."""
    f = run / "ppk2_raw.bin"
    if f.exists():
        return f.read_bytes(), str(f)
    rel = str(run.resolve().relative_to(ROOT)) if run.resolve().is_relative_to(ROOT) else str(run)
    if INDEX.exists():
        for row in csv.DictReader(INDEX.open(newline="")):
            if row["run"] != rel:
                continue
            places = [ROOT / "build" / "archive" / row["archive"]] + \
                [Path(loc) for loc in row["locations"].split(";") if loc and loc not in ("staging", "pending")]
            for tar in places:
                if tar.exists():
                    with tarfile.open(tar) as t:
                        member = t.extractfile(f"{rel}/ppk2_raw.bin")
                        if member is not None:
                            return member.read(), f"{tar} ({row['archive_sha256'][:12]}…)"
    raise SystemExit(f"energy_plot: {f} not found and no archive copy of it is reachable "
                     "(data/archive_index.csv; scripts/archive_raw.sh)")


def load(run: Path) -> dict:
    meta = json.loads((run / "ppk2.json").read_text())
    raw, source = raw_bytes(run)
    w = words(raw)
    cur_ma = decode(w, meta["modifiers"], meta["vdd_mv"]) / 1e3
    d0 = logic(w, 0)
    on = meta["power_on_sample"]
    spans, _ = pulses(d0, on)
    segs = list(csv.DictReader((run / "energy_segments.csv").open(newline="")))
    if len(segs) != len(spans):
        raise SystemExit(f"energy_plot: {len(spans)} pulses in ppk2_raw.bin but {len(segs)} rows in "
                         "energy_segments.csv")
    man = json.loads((run / "manifest.json").read_text()) if (run / "manifest.json").exists() else {}
    return {"meta": meta, "cur": cur_ma, "on": on, "spans": spans, "segs": segs, "manifest": man,
            "source": source}


def iteration_pulses(segs: list[dict], it: int) -> list[int]:
    """Pulse indices of iteration `it` of the run's first algorithm."""
    alg = segs[0]["alg"]
    return [i for i, s in enumerate(segs) if s["alg"] == alg and s["iter"] == str(it)]


def envelope(y: np.ndarray, bins: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(bin start index, min, max) over at most `bins` bins."""
    n = len(y)
    k = max(1, -(-n // bins))
    m = n // k * k
    body = y[:m].reshape(-1, k)
    idx, mn, mx = np.arange(0, m, k), body.min(axis=1), body.max(axis=1)
    if m < n:
        idx, mn, mx = np.append(idx, m), np.append(mn, y[m:].min()), np.append(mx, y[m:].max())
    return idx, mn, mx


def _style(plt) -> None:
    plt.rcParams.update({
        "font.size": 8, "axes.edgecolor": "#BBBBBB", "axes.linewidth": 0.6, "axes.labelcolor": "#333333",
        "xtick.color": "#555555", "ytick.color": "#555555", "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": True, "grid.color": "#E6E6E6", "grid.linewidth": 0.5,
        "legend.frameon": False, "figure.facecolor": "white", "axes.facecolor": "white",
        "svg.hashsalt": "pqc-testbed-energy-plot",
    })


def _titles(ax, data: dict, what: str) -> None:
    meta, man = data["meta"], data["manifest"]
    clock = man.get("clock", {})
    hz = clock.get("measured_hz") or clock.get("sysclk_hz")
    v = meta.get("v_supply", meta["vdd_mv"] / 1000)
    src = meta.get("v_supply_source", "setpoint")
    idle = meta.get("idle_ma")
    ax.set_title(data["run_id"], loc="left", fontsize=8.5, color="#222222", pad=16)
    core = f"core {float(hz) / 1e6:.2f} MHz  ·  " if hz else ""
    ax.text(0, 1.015, f"{what}  ·  {core}"
            f"V = {v:.3f} V ({'measured, VREFINT' if src == 'vrefint' else 'PPK2 setpoint, not measured'})  ·  "
            f"idle {'n/a' if idle is None else f'{idle:.3f} mA'}",
            transform=ax.transAxes, fontsize=7, color="#555555", va="bottom")


def _spans(ax, data: dict, idx: list[int], to_x, label_ops: bool) -> None:
    seen: set[str] = set()
    for i in idx:
        x0, x1 = data["spans"][i]
        op = data["segs"][i]["op"]
        ax.axvspan(to_x(x0), to_x(x1), color=OP_COLOURS.get(op, "#DDDDDD"), alpha=0.55, lw=0, zorder=0,
                   label=None if op in seen or not label_ops else f"D0 high: {op}")
        seen.add(op)


def _idle(ax, data: dict, to_x, a: int, b: int) -> None:
    meta = data["meta"]
    if meta.get("idle_ma") is not None:
        ax.axhline(meta["idle_ma"], ls=(0, (4, 3)), lw=0.8, color=IDLE, zorder=3, label="idle current")
    win = meta.get("idle_window_samples")
    if win and win[1] > a and win[0] < b:
        ax.axvspan(to_x(win[0]), to_x(win[1]), facecolor="none", edgecolor=IDLE, hatch="////", lw=0, alpha=0.5,
                   zorder=1, label="idle window")


def overview(data: dict, points: int):
    import matplotlib.pyplot as plt

    on, spans = data["on"], data["spans"]
    a, b = on, min(len(data["cur"]), (spans[-1][1] if spans else len(data["cur"])) + SAMPLE_HZ // 5)
    idx, mn, mx = envelope(data["cur"][a:b], max(1, points // 2))
    t = idx / SAMPLE_HZ
    fig, (trk, ax) = plt.subplots(2, 1, figsize=(10, 4.2), dpi=150, sharex=True,
                                  gridspec_kw={"height_ratios": [1, 11], "hspace": 0.04})
    to_x = lambda s: (s - on) / SAMPLE_HZ  # noqa: E731
    # D0 track: one bar per pulse, coloured by operation (resolves pulses the shading cannot at this scale)
    for op in dict.fromkeys(sg["op"] for sg in data["segs"]):
        bars = [(to_x(x0), (x1 - x0) / SAMPLE_HZ) for (x0, x1), sg in zip(spans, data["segs"]) if sg["op"] == op]
        trk.broken_barh(bars, (0, 1), color=OP_COLOURS.get(op, "#CCCCCC"), lw=0, antialiased=False,
                        label=f"D0 high: {op}")
    trk.set_ylim(0, 1)
    trk.set_yticks([])
    trk.grid(False)
    trk.spines["left"].set_visible(False)
    trk.tick_params(axis="x", length=0)
    trk.text(-0.005, 0.5, "D0", transform=trk.transAxes, ha="right", va="center", fontsize=7, color="#555555")
    for (x0, x1), sg in zip(spans, data["segs"]):  # the same intervals, shaded behind the trace
        ax.axvspan(to_x(x0), to_x(x1), color=OP_COLOURS.get(sg["op"], "#DDDDDD"), alpha=0.35, lw=0, zorder=0,
                   antialiased=False)
    _idle(ax, data, to_x, a, b)
    ax.fill_between(t, mn, mx, step="post", color="#3C3C3C", lw=0.25, zorder=2, label="current (min-max per bin)")
    # Scale to the run, not to the power-on inrush: the first 0.5 s are excluded from the limit.
    late = mx[t >= 0.5] if (t >= 0.5).any() else mx
    ytop = float(np.percentile(late, 99.9)) * 1.3
    ax.set_ylim(0, ytop)
    peak = float(mx.max())
    if peak > ytop:
        tp = float(t[int(mx.argmax())])
        ax.annotate(f"power-on inrush {peak:.0f} mA (clipped)", xy=(tp, ytop * 0.99), xytext=(tp + 0.3, ytop * 0.86),
                    fontsize=6.5, color="#555555", arrowprops={"arrowstyle": "->", "color": "#888888", "lw": 0.6})
    ax.set_xlim(0, (b - a) / SAMPLE_HZ)
    ax.set_xlabel("time after power-on (s)")
    ax.set_ylabel("current (mA)")
    _titles(trk, data, f"full run, {len(spans)} operations; {b - a} samples shown as {2 * len(idx)} points "
                       f"({len(idx)} bins, min and max)")
    h1, l1 = trk.get_legend_handles_labels()
    h2, l2 = ax.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=6.5, ncol=4, bbox_to_anchor=(0, -0.15))
    fig.subplots_adjust(left=0.06, right=0.99, top=0.86, bottom=0.21)
    return fig, 2 * len(idx)


def zoom(data: dict, it: int, context_ms: float = 2.0):
    import matplotlib.pyplot as plt

    pick = iteration_pulses(data["segs"], it)
    if not pick:
        raise SystemExit(f"energy_plot: the run has no iteration {it}")
    on, spans, segs = data["on"], data["spans"], data["segs"]
    ctx = int(context_ms * 1e-3 * SAMPLE_HZ)
    a, b = max(0, spans[pick[0]][0] - ctx), min(len(data["cur"]), spans[pick[-1]][1] + ctx)
    t0 = spans[pick[0]][0]
    to_x = lambda s: (s - t0) / SAMPLE_HZ * 1e3  # noqa: E731
    cur = data["cur"][a:b]
    fig, ax = plt.subplots(figsize=(10, 3.8), dpi=150)
    _spans(ax, data, pick, to_x, False)
    _idle(ax, data, to_x, a, b)
    ax.plot(to_x(np.arange(a, b)), cur, lw=0.45, color=LINE, zorder=2, label="current")
    ytop = float(cur.max()) * 1.22
    for i in pick:
        x0, x1 = spans[i]
        s = segs[i]
        ax.text((to_x(x0) + to_x(x1)) / 2, ytop * 0.985, f"{s['op']}\n{float(s['energy_mj']):.3f} mJ\n"
                f"{float(s['width_us']) / 1e3:.2f} ms", ha="center", va="top", fontsize=6.5, color="#333333")
    ax.set_xlim(to_x(a), to_x(b))
    ax.set_ylim(0, ytop)
    ax.set_xlabel(f"time from the first trigger edge of iteration {it} (ms)")
    ax.set_ylabel("current (mA)")
    _titles(ax, data, f"{segs[pick[0]]['alg']} iteration {it}, every sample ({b - a} at {SAMPLE_HZ // 1000} kHz); "
                      "shaded: D0 high")
    ax.legend(loc="upper right", fontsize=6.5, bbox_to_anchor=(1, -0.13), ncol=2)
    fig.tight_layout()
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, required=True, help="an energy run directory (orchestrator/energy.py)")
    ap.add_argument("--zoom-iter", type=int, default=10, help="iteration shown at full resolution")
    ap.add_argument("--overview-points", type=int, default=4000, help="at most this many plotted points")
    ap.add_argument("--out-dir", type=Path, help="default: data/processed/<e1|e2>/figures/")
    ap.add_argument("--overwrite", action="store_true", help="allow replacing committed figures")
    args = ap.parse_args(argv)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _style(plt)
    run = Path(str(args.run).rstrip("/"))
    data = load(run)
    data["run_id"] = run.name
    exp = next((p for p in run.parts if p in ("e1", "e2")), "e1")
    out_dir = args.out_dir or ROOT / "data" / "processed" / exp / "figures"
    stems = [f"{run.name}_overview", f"{run.name}_iter{args.zoom_iter}"]
    from orchestrator.outputs import refuse_tracked
    if refuse_tracked([out_dir / f"{s}.{x}" for s in stems for x in ("svg", "png")], args.overwrite, "energy_plot"):
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, n = overview(data, args.overview_points)
    assert n <= args.overview_points
    figs = [(stems[0], fig), (stems[1], zoom(data, args.zoom_iter))]
    for stem, f in figs:
        f.savefig(out_dir / f"{stem}.svg", metadata={"Date": None})
        f.savefig(out_dir / f"{stem}.png", metadata={"Software": None})
        plt.close(f)
        print(f"energy_plot: {out_dir / stem}.svg (+ .png)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
