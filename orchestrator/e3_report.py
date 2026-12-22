"""E3 report: energy per session, per event and per pass from a campaign's session runs (stage 16, 2026-11-02).

Reads the E3 runs of one campaign (data/raw/e3/<board>/wolfssl/<commit>/<campaign>-<fw>-NNNN-s00/): e2.csv,
e2_energy.csv and e3_segments.csv (orchestrator/e2_energy.py), the banner's idle state (vcp.log). Writes
data/processed/e3/<campaign>_{trials,runs,pairs,budget}.csv and docs/e3_report.md when asked (--report).

Per trial:
    handshake  hs_mj / hs_ms (e2_energy.csv: [hs_start, hs_end) at the nominal sample rate)
    echo       median over the trial's echo segments (the first echo and the session's)
    key_update the KeyUpdate until its ACK
    setup, tail the segments before the handshake and after the session's end
    idle       mean current over the idle stretches (idle_mean_ma), and its power at the run's supply

Run settings and supply (2026-11-02): the VCP capture of most E3 runs opens after the client has started
printing, so vcp.log begins inside the banner or after it; e2_capture then wrote its default crypto ("generic")
into e2.csv and e2_energy fell back to the 3.3 V setpoint, while runs with a whole banner used the MCU's VREFINT
reading (3.328-3.332 V). The report therefore takes each run's settings from its campaign file (the manifest's
campaign and index) and puts every energy at the PPK2's 3.3 V setpoint (V_BUDGET): energies computed with the
VREFINT value are scaled by 3.3 / v_supply, so no comparison mixes the two (they differ by ~0.9 %).

Sample gaps (2026-11-01): the PPK2 stream can lose whole 64-sample blocks inside a pulse without the 6-bit
counter seeing it (energy.lost_samples). Such a trial's pulse is shorter than its counter time by far more than
the run's clock drift; its session marks cannot be placed. A trial whose pulse - counter difference is more than
GAP_MS from its run's median is flagged `sample_gap` and left out of every statistic (counted in the report).

Paired comparisons (orchestrator/e2_pair.py's pairing: both trials ok, same seed, link seed and loss seed; a
mismatch refuses the pair) take B - A per trial, the median and range of the differences and the exact sign test.

Budget at 3.3 V, per run (cell, profile, crypto, idle state): a pass of PASS_S seconds holds one setup, one
handshake, one key update, one tail, PASS_S / ECHO_S echoes, and idle the rest at the run's idle power:

    E_pass = setup + handshake + key_update + tail + n_echo * echo + P_idle * (PASS_S - active seconds)
    mAh = E / 3.3 V / 3.6

A day is PASSES_PER_DAY passes; "with idle between" adds (86400 - passes * PASS_S) s at the same idle power, an
upper bound for a terminal that would sleep deeper between passes (no deeper sleep state was measured).

    python -m orchestrator.e3_report --campaign e3_main [--report]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import statistics as st
import sys
from pathlib import Path

from orchestrator import campaign as cmp
from orchestrator import e2_pair
from orchestrator import server_late as sl
from orchestrator.optional import optional as _optional

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "e3"
REPORT = ROOT / "docs" / "e3_report.md"
GAP_MS = 50.0
PASS_S, ECHO_S, PASSES_PER_DAY, DAY_S = 900.0, 10.0, 6, 86400.0
V_BUDGET = 3.3
EVENTS = ("setup", "handshake", "echo", "key_update", "tail")
CELL_NAMES = {"a": "hybrid X25519MLKEM768 + P-256 cert", "g": "PSK + pure ML-KEM-768", "f": "classical X25519 + P-256",
              "h": "hybrid + ML-DSA-44 cert"}
# The paired comparisons of stage 16: (label, A selector, B selector); a selector is (cell, profile, crypto, idle).
PAIRS = (*getattr(_optional("vendor"), "E3_PAIRS", ()),  # the vendor pairs first (ruling 2(a), 2026-12-12)
         ("busy vs wfi, cell a, ideal", ("a", "ideal", "asm", "wfi"), ("a", "ideal", "asm", "busy")),
         ("stop1 vs wfi, cell a, ideal", ("a", "ideal", "asm", "wfi"), ("a", "ideal", "asm", "stop1")))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def run_params(run: Path) -> dict[str, object]:
    """The run's parameters from its campaign file, by the manifest's campaign name and run index. When the file is not
    the one the run recorded (its SHA-256 differs: a copy with blocks removed, whose indices shift), by the run's own
    record instead: cell, link profile and crypto from e2.csv, the idle mode from the recorded build command; exactly
    one of the file's runs must match."""
    man = json.loads((run / "manifest.json").read_text())
    camp = man["campaign"]
    f = cmp.file_of(camp['campaign'], ROOT)
    runs = cmp.load(f).runs
    if hashlib.sha256(f.read_bytes()).hexdigest() == camp.get("file_sha256"):
        return runs[int(camp["index"])]
    row = read_csv(run / "e2.csv")[0]
    idle = next((w.split("=", 1)[1] for c in man.get("commands", []) for w in c.split() if w.startswith("IDLE=")), "")
    hit = [p for p in runs if p.get("experiment") == "e2" and (p["cell"], p["profile"], p["crypto"]) ==
           (row["cell"], row["profile"], row["crypto"]) and (p.get("idle") or "busy") == (idle or "busy")]
    if len(hit) != 1:
        raise SystemExit(f"e3_report: {run.name}: {len(hit)} runs of {f.name} match its record")
    return hit[0]


def campaign_runs(campaign: str) -> list[Path]:
    """The campaign's runs at its latest commit (an earlier attempt's runs, e.g. e3b_qual at 9f647c58 before the
    stop1 boot fix, stay in data/raw but are not this report's)."""
    by_commit: dict[str, list[tuple[str, Path]]] = {}
    for man in sorted((ROOT / "data" / "raw" / "e3").rglob("manifest.json")):
        m = json.loads(man.read_text())
        camp = m.get("campaign") or {}
        if camp.get("campaign") == campaign:
            by_commit.setdefault(camp.get("commit", ""), []).append((m.get("written", ""), man.parent))
    if not by_commit:
        return []
    latest = max(by_commit.values(), key=lambda runs: max(w for w, _ in runs))
    return [run for _, run in sorted(latest, key=lambda x: str(x[1]))]


def run_trials(run: Path) -> tuple[dict[str, str], list[dict[str, object]]]:
    """The run's key (cell, profile, crypto, idle) and one row per trial."""
    e2 = {r["trial"]: r for r in read_csv(run / "e2.csv")}
    en = {r["trial"]: r for r in read_csv(run / "e2_energy.csv")}
    segs: dict[str, list[dict[str, str]]] = {}
    for s in read_csv(run / "e3_segments.csv"):
        segs.setdefault(s["trial"], []).append(s)
    p = run_params(run)
    key = {"cell": p["cell"], "profile": p["profile"], "crypto": p["crypto"], "idle": p.get("idle") or "busy"}
    drift = [float(en[t]["pulse_ms"]) - float(en[t]["total_ms"]) for t in en]
    med = st.median(drift)
    late = sl.late_trials(run)
    rows = []
    for t, r in e2.items():
        e = en.get(t, {})
        sg = segs.get(t, [])
        gap = abs(float(e["pulse_ms"]) - float(e["total_ms"]) - med) > GAP_MS if e else True
        # The recorder's clock log is not used to leave trials out: its flags were false in 10 of 11 trials checked
        # against their pulse length (2026-11-02); pulse against counter time is the test.
        reason = ""
        if gap and e:
            d = float(e["pulse_ms"]) - float(e["total_ms"]) - med
            wrap_ms = 2 ** 32 / float(r.get("clock_hz") or 110e6) * 1e3
            # a whole number of 32-bit counter wraps: the stop1 counter bug fixed after e3b_main 19517c0b (2026-11-02)
            reason = "counter_wrap" if abs(d) > wrap_ms / 2 and abs(abs(d) / wrap_ms - round(abs(d) / wrap_ms)) < 0.01 \
                else "sample_gap"
        ev = {k: [s for s in sg if s["segment"] == k] for k in EVENTS}
        scale = V_BUDGET / float(e["v_supply"]) if e else 1.0  # every energy at the 3.3 V setpoint
        row: dict[str, object] = {"run": run.name, **key, "trial": int(t), "result": r["result"],
                                  "sample_gap": int(gap), "excluded_reason": reason, "pulse_minus_counter_ms": round(float(e["pulse_ms"]) - float(e["total_ms"]) - med, 2) if e else "",
                                  "v_used_at_capture": e.get("v_supply", ""), "hs_ms": e.get("hs_ms", ""),
                                  "hs_mj": round(float(e["hs_mj"]) * scale, 4) if e.get("hs_mj") else "",
                                  "idle_mean_ma": e.get("idle_mean_ma", ""), "idle_ms": e.get("idle_ms", ""),
                                  "n_echo": len(ev["echo"]), "server_late": int(int(t) in late)}
        for k in ("setup", "key_update", "tail"):
            row[f"{k}_mj"] = round(float(ev[k][0]["mj"]) * scale, 4) if ev[k] else ""
            row[f"{k}_ms"] = ev[k][0]["ms"] if ev[k] else ""
        row["echo_mj"] = round(scale * st.median(float(s["mj"]) for s in ev["echo"]), 4) if ev["echo"] else ""
        row["echo_ms"] = round(st.median(float(s["ms"]) for s in ev["echo"]), 3) if ev["echo"] else ""
        rows.append(row)
    return key, rows


def usable(rows: list[dict[str, object]], exclude_late: bool = True) -> list[dict[str, object]]:
    """The trials whose energies are valid samples. With `exclude_late` (the rule, 2026-11-16;
    orchestrator/server_late.py) a server_late trial is left out: its handshake contains the ground's late swap
    (one RTO, +5 s), not only the protocol and the link."""
    return [r for r in rows if r["result"] == "ok" and not r["sample_gap"] and r["hs_mj"] != ""
            and not (exclude_late and r.get("server_late"))]


def med_range(vals: list[float]) -> tuple[float, float, float]:
    return st.median(vals), min(vals), max(vals)


def run_summary(key: dict[str, str], rows: list[dict[str, object]]) -> dict[str, object]:
    u = usable(rows)
    out: dict[str, object] = {**key, "run": rows[0]["run"], "trials": len(rows), "ok": sum(r["result"] == "ok" for r in rows),
                              "sample_gap": sum(int(r["sample_gap"]) for r in rows), "used": len(u)}
    for f in ("hs_ms", "hs_mj", "echo_ms", "echo_mj", "key_update_ms", "key_update_mj", "setup_ms", "setup_mj",
              "tail_ms", "tail_mj", "idle_mean_ma"):
        m, lo, hi = med_range([float(r[f]) for r in u if r[f] != ""])
        out[f], out[f + "_min"], out[f + "_max"] = round(m, 4), round(lo, 4), round(hi, 4)
    out["idle_mw"] = round(out["idle_mean_ma"] * V_BUDGET, 3)
    # beside the primary figures: how many usable trials were server_late, and the handshake as measured with them
    a = usable(rows, exclude_late=False)
    out["server_late"] = len(a) - len(u)
    for f in ("hs_ms", "hs_mj"):
        out[f + "_as_measured"] = round(st.median([float(r[f]) for r in a if r[f] != ""]), 4)
    return out


def budget(s: dict[str, object], idle_mw: float, label: str) -> dict[str, object]:
    n_echo = int(PASS_S // ECHO_S)
    events_mj = s["setup_mj"] + s["hs_mj"] + s["key_update_mj"] + s["tail_mj"] + n_echo * s["echo_mj"]
    active_s = (s["setup_ms"] + s["hs_ms"] + s["key_update_ms"] + s["tail_ms"] + n_echo * s["echo_ms"]) / 1e3
    idle_mj = idle_mw * (PASS_S - active_s)
    pass_mj = events_mj + idle_mj
    to_mah = lambda mj: mj / 1e3 / V_BUDGET / 3.6  # noqa: E731
    day_pass = PASSES_PER_DAY * pass_mj
    day_idle = day_pass + idle_mw * (DAY_S - PASSES_PER_DAY * PASS_S)
    return {"cell": s["cell"], "profile": s["profile"], "crypto": s["crypto"], "idle": label, "run": s["run"],
            "n_echo": n_echo, "events_mj": round(events_mj, 2), "handshake_mj": s["hs_mj"], "echoes_mj": round(n_echo * s["echo_mj"], 2),
            "idle_mj": round(idle_mj, 1), "pass_mj": round(pass_mj, 1), "pass_mah": round(to_mah(pass_mj), 4),
            "idle_share": round(idle_mj / pass_mj, 4), "handshake_share": round(s["hs_mj"] / pass_mj, 5),
            "day_passes_mah": round(to_mah(day_pass), 3), "day_with_idle_mah": round(to_mah(day_idle), 2)}


def paired(a: list[dict[str, object]], b: list[dict[str, object]], run_a: Path, run_b: Path) -> list[dict[str, object]]:
    ta, tb = e2_pair.trials([run_a]), e2_pair.trials([run_b])
    both = sorted(t for t in ta if t in tb and ta[t]["result"] == tb[t]["result"] == "ok")
    bad = [t for t in both if ta[t]["seed"] != tb[t]["seed"]]
    if bad:
        raise SystemExit(f"e3_report: trials {bad} of {run_a.name} / {run_b.name} differ in seed: not paired")
    ua = {r["trial"]: r for r in usable(a)}
    ub = {r["trial"]: r for r in usable(b)}
    out = []
    for f in ("hs_mj", "hs_ms", "echo_mj", "key_update_mj", "key_update_ms", "idle_mean_ma"):
        d = [float(ub[t][f]) - float(ua[t][f]) for t in both if t in ua and t in ub and ua[t][f] != "" and ub[t][f] != ""]
        lower, nz = sum(v < 0 for v in d), sum(v != 0 for v in d)
        out.append({"metric": f, "n": len(d), "b_lower": lower, "nonzero": nz, "sign_p": e2_pair.sign_p(lower, nz),
                    "median_diff": round(st.median(d), 4), "min_diff": round(min(d), 4), "max_diff": round(max(d), 4)})
    return out


def csv_text(rows: list[dict[str, object]]) -> str:
    fh = io.StringIO()
    w = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n",
                       restval="")
    w.writeheader()
    w.writerows(rows)
    return fh.getvalue()


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        fh.write(csv_text(rows))


# Every tables block of docs/e3_report.md and the command that generates it (`--check` without --campaign checks all)
BLOCKS: dict[str, list[str] | None] = {
    "final_e3_main": None,
    "final_e3b_main": ["final_e3_main"],
    "final_e3b_lp": ["final_e3_main", "final_e3b_main"],
}


def outputs(campaign: str, baseline: list[str] | None, doc: str) -> tuple[dict[Path, str], str | None, str]:
    """What a run with --report writes: {path: text} for the processed files, the report with this campaign's block
    replaced (None if the report has no such block), and the tables markdown."""
    res = analyse(campaign, baseline)
    files = {OUT / f"{campaign}_{name}.csv": csv_text(res[name]) for name in ("trials", "runs", "pairs", "budget")
             if res[name]}
    md = report_md(campaign, res, baseline)
    files[OUT / f"{campaign}_tables.md"] = md
    b, e = f"<!-- e3_report {campaign} begin -->\n", f"<!-- e3_report {campaign} end -->"
    new = None
    if b in doc and e in doc:
        new = doc[:doc.index(b) + len(b)] + md.split("\n", 2)[2] + doc[doc.index(e):]
    return files, new, md


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def check(campaigns: dict[str, list[str] | None]) -> int:
    """Regenerate in memory and compare; write nothing. 0 if every block and file is up to date, 1 if any is stale."""
    doc, stale = REPORT.read_text(), []
    for camp, base in campaigns.items():
        files, new, _ = outputs(camp, base, doc)
        if new is None:
            stale.append(f"{_rel(REPORT)}: no {camp} block")
        elif new != doc:
            stale.append(f"{_rel(REPORT)}: the {camp} block")
        for path, text in files.items():
            if not path.exists() or path.read_text() != text:
                stale.append(_rel(path))
    for x in stale:
        print(f"e3_report: STALE {x}")
    print(f"e3_report: {len(campaigns)} campaign(s): {'up to date' if not stale else f'{len(stale)} stale'}")
    return 1 if stale else 0


def analyse(campaign: str, baseline: list[str] | str | None = None) -> dict[str, object]:
    """With `baseline` (another campaign of the same seeds, e.g. e3_main for e3b_main), each run is also paired
    against the baseline's run of the same cell, link and crypto in IDLE=wfi."""
    runs = campaign_runs(campaign)
    if not runs:
        raise SystemExit(f"e3_report: no E3 runs of campaign {campaign}")
    per: dict[tuple, tuple[Path, list]] = {}
    trials: list[dict[str, object]] = []
    summaries = []
    for run in runs:
        key, rows = run_trials(run)
        per[(key["cell"], key["profile"], key["crypto"], key["idle"])] = (run, rows)
        trials += rows
        summaries.append(run_summary(key, rows))
    pairs = []
    for label, sa, sb in PAIRS:
        if sa in per and sb in per:
            for r in paired(per[sa][1], per[sb][1], per[sa][0], per[sb][0]):
                pairs.append({"comparison": label, "a": per[sa][0].name, "b": per[sb][0].name, **r})
    for base in ([baseline] if isinstance(baseline, str) else baseline or []):
        for run in campaign_runs(base):
            key, rows = run_trials(run)
            k = (key["cell"], key["profile"], key["crypto"], key["idle"])
            for mine, (mrun, mrows) in list(per.items()):
                if mine[:3] == k[:3] and mine[3] != k[3]:  # same cell, link, crypto; another idle state
                    for r in paired(rows, mrows, run, mrun):
                        pairs.append({"comparison": f"{mine[3]} ({campaign}) vs {k[3]} ({base}), cell {k[0]}, {k[1]}",
                                      "a": run.name, "b": mrun.name, **r})
                    summaries.append({**run_summary(key, rows), "baseline": base})
    busy = next((s for s in summaries if s["idle"] == "busy"), None)
    budgets = []
    for s in summaries:
        budgets.append(budget(s, s["idle_mw"], s["idle"] + (f" ({s['baseline']})" if s.get("baseline") else "")))
        if s["idle"] == "wfi" and busy is not None and not s.get("baseline"):  # the same events, idle at the busy run's measured idle power
            budgets.append(budget(s, busy["idle_mw"], "busy (idle power of the busy run; events as measured with wfi)"))
    return {"trials": trials, "runs": summaries, "pairs": pairs, "budget": budgets}


def fmt(m: float, lo: float, hi: float, nd: int = 2) -> str:
    return f"{m:.{nd}f} ({lo:.{nd}f}–{hi:.{nd}f})"


def report_md(campaign: str, res: dict[str, object], baseline: str | None = None) -> str:
    runs, pairs, budgets = res["runs"], res["pairs"], res["budget"]
    order = {"ideal": 0, "leo_narrow": 1}
    runs = sorted(runs, key=lambda s: (order.get(s["profile"], 9), s["crypto"] != "asm", s["idle"] != "wfi", "agfh".index(s["cell"])))
    gaps = sum(s["sample_gap"] for s in runs)
    lines = [f"# E3 report: energy per session ({campaign})", "",
             "Generated by `python -m orchestrator.e3_report --campaign " + campaign
             + (f" --baseline {' '.join(baseline)}" if baseline else "") + " --report` from data/raw/e3 "
             "(data/processed/e3/" + campaign + "_*.csv). NUCLEO-L552ZE-Q at 110 MHz (nominal), supplied by the PPK2 "
             "at 3.3 V; the E2 client (wolfSSL DTLS 1.3) on the Pi ground pi4b. Each trial: a handshake, the first echo, "
             "then a 60 s session from the handshake's end with an echo every 10 s and a DTLS 1.3 key update "
             "(RFC 9147 §5.8) at 30 s, then close. Median (min–max) over the used trials of each run.", "",
             (f"With the runs of {', '.join(baseline)} (same seeds) as baselines; the counts include them. " if baseline else "")
             + f"Trials: {sum(s['trials'] for s in runs)}, ok {sum(s['ok'] for s in runs)}; {gaps} left out for a PPK2 "
             f"sample gap inside the trial (pulse shorter than the counter time by more than {GAP_MS:g} ms beyond "
             "the run's drift: whole 64-sample blocks lost, invisible to the PPK2's 6-bit sample counter).", "",
             "## Per cell: energy per event and idle power", "",
             "| cell | link | crypto | idle | used | handshake mJ | handshake ms | echo mJ | key update mJ | key update ms | idle mA | idle mW |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in runs:
        lines.append(f"| {s['cell']} ({CELL_NAMES.get(s['cell'], '')}) | {s['profile']} | {s['crypto']} | {s['idle']} | "
                     f"{s['used']}/{s['trials']} | {fmt(s['hs_mj'], s['hs_mj_min'], s['hs_mj_max'])} | "
                     f"{fmt(s['hs_ms'], s['hs_ms_min'], s['hs_ms_max'], 0)} | {fmt(s['echo_mj'], s['echo_mj_min'], s['echo_mj_max'], 3)} | "
                     f"{fmt(s['key_update_mj'], s['key_update_mj_min'], s['key_update_mj_max'], 3)} | "
                     f"{fmt(s['key_update_ms'], s['key_update_ms_min'], s['key_update_ms_max'], 1)} | "
                     f"{fmt(s['idle_mean_ma'], s['idle_mean_ma_min'], s['idle_mean_ma_max'], 3)} | {s['idle_mw']:.2f} |")
    lines += ["", "## Paired comparisons (B − A per trial, same seeds)", "",
              "| comparison | metric | n | B lower | sign test p | median diff | range |", "|---|---|---|---|---|---|---|"]
    for p in pairs:
        lines.append(f"| {p['comparison']} | {p['metric']} | {p['n']} | {p['b_lower']}/{p['nonzero']} | {p['sign_p']:.2g} | "
                     f"{p['median_diff']:+.4g} | {p['min_diff']:+.4g} to {p['max_diff']:+.4g} |")
    lines += ["", f"## Pass and day budget at {V_BUDGET} V", "",
              f"A {PASS_S / 60:g}-minute pass: one handshake, one key update, an echo every {ECHO_S:g} s "
              f"({int(PASS_S // ECHO_S)} echoes), idle the rest. A day: {PASSES_PER_DAY} passes; 'with idle between' "
              "adds the rest of the day at the same idle power (an upper bound: no deeper sleep was measured).", "",
              "| cell | link | crypto | idle | pass mJ | pass mAh | idle share | handshake share | day (passes) mAh | day with idle between mAh |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for b in sorted(budgets, key=lambda b: (order.get(b["profile"], 9), b["crypto"] != "asm", "agfh".index(b["cell"]), b["idle"])):
        lines.append(f"| {b['cell']} | {b['profile']} | {b['crypto']} | {b['idle']} | {b['pass_mj']:.0f} | {b['pass_mah']:.3f} | "
                     f"{100 * b['idle_share']:.2f} % | {100 * b['handshake_share']:.3f} % | {b['day_passes_mah']:.2f} | {b['day_with_idle_mah']:.1f} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--campaign", help="required unless --check (then every block of the report, with BLOCKS' baselines)")
    ap.add_argument("--baseline", nargs="+", help="campaigns of the same seeds whose runs in another idle state each run "
                    "is paired against")
    ap.add_argument("--report", action="store_true", help=f"also refresh the tables block of {REPORT.relative_to(ROOT)} (the prose around it is kept)")
    ap.add_argument("--check", action="store_true", help="regenerate in memory and exit 1 if the report block or a "
                    "processed file is stale; writes nothing")
    a = ap.parse_args(argv)
    if a.check:
        return check({a.campaign: a.baseline} if a.campaign else BLOCKS)
    if not a.campaign:
        ap.error("--campaign is required (or --check)")
    res = analyse(a.campaign, a.baseline)
    for name in ("trials", "runs", "pairs", "budget"):
        if res[name]:
            write_csv(OUT / f"{a.campaign}_{name}.csv", res[name])
    md = report_md(a.campaign, res, a.baseline)
    (OUT / f"{a.campaign}_tables.md").write_text(md)
    if a.report:
        doc = REPORT.read_text()
        b, e = f"<!-- e3_report {a.campaign} begin -->\n", f"<!-- e3_report {a.campaign} end -->"
        if b not in doc or e not in doc:
            print(f"e3_report: {REPORT.relative_to(ROOT)} has no {b.strip()} ... {e} block", file=sys.stderr)
            return 2
        tables = md.split("\n", 2)[2]  # without the generated title
        REPORT.write_text(doc[:doc.index(b) + len(b)] + tables + doc[doc.index(e):])
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
