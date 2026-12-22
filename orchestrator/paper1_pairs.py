"""The paper-1 run's paired tables (campaigns/ext/paper1_run.yaml, 85230a61; the decision of 2026-11-16).

Every comparison pairs two runs trial by trial on the same seeds (orchestrator/e2_pair.py; a seed mismatch refuses
the pair). Each row of the paper-1 run (`new`) sits beside the same comparison in October's runs (`october`), where
one exists, with the pairing stated. Both completion measures are reported, named:

    handshake  hs_result ok
    session    result ok: the handshake, then the application data within app_timeout_ms (30 s)

each with both / only A / only B / neither and the exact McNemar p on the discordant pairs; and the handshake
duration paired over the trials whose sessions completed in both (e2_pair.compare): pairs, B faster, the sign test,
the median paired difference B - A and the median ratio B / A with its percentile bootstrap interval.

Also a reproduction table: each new run against the October run of the same settings, so the reader sees what
changed between them (the ground: October's laptop, now the Pi; the commit; the rate limit's build where stated).

    python -m orchestrator.paper1_pairs            # write data/processed/e2/paper1_pairs.{csv,md} and the B1 points
    python -m orchestrator.paper1_pairs --check    # exit 1 if any of them is stale

The B1 points (paper1_b1_points.csv, 2026-12-02, for the paper's rate-limit figure): one line per pair of B1's `new`
rows whose sessions completed in both arms, the handshake time off and on, and whether the pair is late (either
arm's trial server_late, orchestrator/server_late.py) or in step: the pairs e2_pair.compare uses as measured, with
its late rule marked rather than applied.
"""

from __future__ import annotations

import argparse
import csv
import io
import statistics
import sys
from pathlib import Path

from orchestrator import e2_pair

ROOT = Path(__file__).resolve().parents[1]
OUT_CSV = ROOT / "data" / "processed" / "e2" / "paper1_pairs.csv"
OUT_MD = ROOT / "data" / "processed" / "e2" / "paper1_pairs.md"
OUT_POINTS = ROOT / "data" / "processed" / "e2" / "paper1_b1_points.csv"
POINT_COLUMNS = ["group", "cell", "phase", "run_a", "run_b", "trial", "handshake_s_a", "handshake_s_b", "late"]
SEED = 1  # the bootstrap's seed, as e2_pair's default
# 200,000 resamples (the decision of 2026-12-02 13:58 ET on a review: three intervals moved with the seed at
# 10,000); the seed and the count are written in paper1_pairs.md's header
RESAMPLES = 200_000

P = "paper1_run-85230a6-{:04d}-s00".format
# October's runs, verified from their own rows (2026-11-16): cell, window, RTO, cookie, pass phase, rate limit, seeds
OCT = {
    ("a", 0, 3, "off"): "e2_main-a5837dd-0048-s00", ("a", 240, 3, "off"): "e2_main-a5837dd-0050-s00",
    ("b", 0, 3, "off"): "e2_main-a5837dd-0051-s00", ("b", 240, 3, "off"): "e2_main_mldsa-9589961-0007-s00",
    ("a", 0, 3, "on"): "e2_throttle-225f951-0000-s00", ("a", 240, 3, "on"): "e2_throttle-225f951-0001-s00",
    ("b", 0, 3, "on"): "e2_throttle-225f951-0002-s00", ("b", 240, 3, "on"): "e2_throttle-225f951-0003-s00",
    ("a", 0, 16, "on"): "e2_throttle-225f951-0004-s00", ("a", 240, 16, "on"): "e2_throttle-225f951-0005-s00",
    ("b", 0, 16, "on"): "e2_throttle-225f951-0006-s00", ("b", 240, 16, "on"): "e2_throttle-225f951-0007-s00",
    ("a", 0, 255, "on"): "e2_throttle-225f951-0008-s00", ("a", 240, 255, "on"): "e2_throttle-225f951-0009-s00",
    ("b", 0, 255, "on"): "e2_throttle-225f951-0010-s00", ("b", 240, 255, "on"): "e2_throttle-225f951-0011-s00",
    ("b", 0, 255, "off"): "e2_rn255-cea97b1-0000-s00", ("b", 240, 255, "off"): "e2_main_mldsa-9589961-0000-s00",
}
# the paper-1 run's runs by the same key (B1-B2; cookie on, RTO 5 s)
NEW = {
    ("a", 0, 3, "off"): P(0), ("a", 240, 3, "off"): P(1), ("a", 0, 3, "on"): P(2), ("a", 240, 3, "on"): P(3),
    ("b", 0, 3, "off"): P(4), ("b", 0, 3, "on"): P(5), ("b", 240, 3, "off"): P(6), ("b", 240, 3, "on"): P(7),
    ("a", 0, 16, "on"): P(8), ("a", 240, 16, "on"): P(9), ("b", 0, 16, "on"): P(10), ("b", 240, 16, "on"): P(11),
    ("a", 0, 255, "on"): P(12), ("a", 240, 255, "on"): P(13), ("b", 0, 255, "on"): P(14), ("b", 240, 255, "on"): P(15),
    ("b", 0, 255, "off"): P(16), ("b", 240, 255, "off"): P(17),
}
CELLS_PHASES = [("a", 0), ("a", 240), ("b", 0), ("b", 240)]


def comparisons() -> list[dict[str, object]]:
    """(group, what, cell, phase, A label, B label, source, A run, B run), in the report's order."""
    out: list[dict[str, object]] = []

    def add(group, what, cell, phase, la, lb, key_a, key_b):
        for source, runs in (("new", NEW), ("october", OCT)):
            if key_a in runs and key_b in runs:
                out.append({"group": group, "comparison": what, "cell": cell, "phase": phase, "label_a": la,
                            "label_b": lb, "source": source, "run_a": runs[key_a], "run_b": runs[key_b]})

    for c, ph in CELLS_PHASES:
        add("B1", "rate limit off -> on, window 3", c, ph, "off", "on", (c, ph, 3, "off"), (c, ph, 3, "on"))
    for w in (16, 255):
        for c, ph in CELLS_PHASES:
            add("B2", f"window 3 -> {w}, rate limit on", c, ph, "w3", f"w{w}", (c, ph, 3, "on"), (c, ph, w, "on"))
    for ph in (0, 240):
        add("B2", "window 3 -> 255, rate limit off", "b", ph, "w3", "w255", ("b", ph, 3, "off"), ("b", ph, 255, "off"))
    # B3 and B4 have no October counterpart run with the same seeds and rate limit (the project, 04:11Z item 1)
    out.append({"group": "B3", "comparison": "cookie off -> on (the lost HelloRetryRequest)", "cell": "a", "phase": 0,
                "label_a": "cookie off", "label_b": "cookie on", "source": "new", "run_a": P(18), "run_b": P(19)})
    out.append({"group": "B4", "comparison": "RTO 1 s -> 5 s, rate limit on", "cell": "a", "phase": 0,
                "label_a": "1 s", "label_b": "5 s", "source": "new", "run_a": P(20), "run_b": P(2)})
    out.append({"group": "B4", "comparison": "RTO 1 s -> 5 s, rate limit on", "cell": "f", "phase": 0,
                "label_a": "1 s", "label_b": "5 s", "source": "new", "run_a": P(21), "run_b": P(22)})
    return out


def reproductions() -> list[dict[str, object]]:
    """Each new run against the October run of the same settings: October as A, the paper-1 run as B."""
    return [{"group": "repro", "comparison": "October -> paper-1 run, same settings", "cell": k[0], "phase": k[1],
             "label_a": "October", "label_b": "paper-1", "source": f"window {k[2]}, rate limit {k[3]}",
             "run_a": OCT[k], "run_b": NEW[k]} for k in NEW if k in OCT]


def run_dir(seg: str) -> Path:
    found = sorted((ROOT / "data" / "raw" / "e2").glob(f"**/{seg}"))
    if len(found) != 1:
        raise SystemExit(f"paper1_pairs: {seg}: {len(found)} run directories")
    return found[0]


COLUMNS = ["group", "comparison", "cell", "phase", "source", "label_a", "label_b", "run_a", "run_b",
           "hs_pairs", "hs_both", "hs_a_only", "hs_b_only", "hs_neither", "hs_mcnemar_p",
           "hs_knock_on_a", "hs_knock_on_b", "hs_in_step_pairs", "hs_in_step_a_only", "hs_in_step_b_only",
           "hs_in_step_mcnemar_p",
           "ss_pairs", "ss_both", "ss_a_only", "ss_b_only", "ss_neither", "ss_mcnemar_p",
           "ss_knock_on_a", "ss_knock_on_b", "ss_in_step_pairs", "ss_in_step_a_only", "ss_in_step_b_only",
           "ss_in_step_mcnemar_p",
           "dur_pairs", "dur_late_dropped", "dur_b_lower", "dur_nonzero", "dur_sign_p", "dur_median_diff_s",
           "dur_median_ratio", "dur_ratio_ci_low", "dur_ratio_ci_high",
           "dur_pairs_as_measured", "dur_median_ratio_as_measured", "trials_a", "trials_b"]


def row(c: dict[str, object]) -> dict[str, object]:
    ta, tb = e2_pair.trials([run_dir(str(c["run_a"]))]), e2_pair.trials([run_dir(str(c["run_b"]))])
    out = dict(c)
    out.update({"trials_a": len(ta), "trials_b": len(tb)})
    for pre, measure in (("hs", "handshake"), ("ss", "session")):
        k = e2_pair.completion(ta, tb, measure)
        out.update({f"{pre}_pairs": k["pairs"], f"{pre}_both": k["both"], f"{pre}_a_only": k["a_only"],
                    f"{pre}_b_only": k["b_only"], f"{pre}_neither": k["neither"],
                    f"{pre}_mcnemar_p": f"{k['mcnemar_p']:.4g}", f"{pre}_knock_on_a": k["knock_on_a"],
                    f"{pre}_knock_on_b": k["knock_on_b"], f"{pre}_in_step_pairs": k["in_step_pairs"],
                    f"{pre}_in_step_a_only": k["in_step_a_only"], f"{pre}_in_step_b_only": k["in_step_b_only"],
                    f"{pre}_in_step_mcnemar_p": f"{k['in_step_mcnemar_p']:.4g}"})
    _, rows = e2_pair.compare(ta, tb, 0, SEED, bootstrap=RESAMPLES)  # server_late pairs excluded (rule of 2026-11-16)
    h = rows[0]  # the handshake duration
    _, rows_all = e2_pair.compare(ta, tb, 0, SEED, exclude_late=False, bootstrap=RESAMPLES)
    out.update({"dur_pairs_as_measured": rows_all[0]["n"],
                "dur_median_ratio_as_measured": f"{rows_all[0]['median_ratio']:.3f}"})
    out.update({"dur_pairs": h["n"], "dur_late_dropped": h["late_dropped"], "dur_b_lower": h["lower"], "dur_nonzero": h["nonzero"],
                "dur_sign_p": f"{h['sign_p']:.4g}", "dur_median_diff_s": f"{h['median_diff']:.3f}",
                "dur_median_ratio": f"{h['median_ratio']:.3f}", "dur_ratio_ci_low": f"{h['ratio_ci_low']:.3f}",
                "dur_ratio_ci_high": f"{h['ratio_ci_high']:.3f}"})
    return out


def csv_text(rows: list[dict[str, object]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def md_text(rows: list[dict[str, object]]) -> str:
    head = ["# The paper-1 run: paired tables", "",
            "Generated by `python -m orchestrator.paper1_pairs` from `data/raw/e2` (do not edit). Run `85230a61` "
            "(tag `paper1-run-20261116`), the Pi ground; October's runs on the laptop ground. Every row pairs two "
            "runs trial by trial on the same seeds (`orchestrator/e2_pair.py`). **Handshake** completion is "
            "`hs_result` ok; **session** completion is `result` ok (the handshake, then the application data within "
            "30 s).", "",
            "**Late-server trials** (the rule of 2026-11-16; `orchestrator/server_late.py`): a trial whose server "
            "was ready less than 100 ms before its first datagram, or after it (`e2.json` `server_margin`), may have "
            "met the previous trial's server. Its duration is not a valid sample: **durations pair only the trials "
            "in step in both arms**, and the as-measured ratio (all completed pairs) is shown beside. A failure on a "
            "late trial is a **knock-on** failure, counted apart; completion is reported over all pairs and, for the "
            "McNemar test in step, over the pairs where neither trial is late.", "",
            "Completion: both / only A / only B / neither (exact McNemar p), then knock-on failures A / B and the "
            "in-step McNemar p. Duration: the handshake, pairs used (late pairs dropped), B faster of the non-tied "
            "pairs (exact sign test), the median paired difference B − A and the median ratio B / A with its 95 % "
            f"percentile bootstrap interval ({RESAMPLES:,} resamples, seed {SEED}, Python's random.Random); as measured: "
            "all completed pairs.", "",
            "**Duration pairs need the session complete in both arms:** a pair whose handshakes both completed but whose "
            "application data timed out in either arm is left out of the duration columns (it counts in the handshake "
            "completion columns).", ""]
    hdr = ["| group | comparison | cell | phase | source | A → B | handshake completion | session completion | "
           "duration pairs (late dropped), B faster (p) | median B − A, s | median B / A (95 % CI) | "
           "as measured: pairs, B / A |",
           "| --- | --- | --- | --: | --- | --- | --- | --- | --- | --: | --- | --- |"]
    body = []

    def comp(r, pre):
        return (f"{r[pre + '_both']} / {r[pre + '_a_only']} / {r[pre + '_b_only']} / {r[pre + '_neither']} "
                f"({r[pre + '_mcnemar_p']}); knock-on {r[pre + '_knock_on_a']} / {r[pre + '_knock_on_b']}, "
                f"in step p {r[pre + '_in_step_mcnemar_p']}")
    for r in rows:
        body.append(
            f"| {r['group']} | {r['comparison']} | {r['cell']} | {r['phase']} | {r['source']} | "
            f"{r['label_a']} → {r['label_b']} (`{r['run_a']}` → `{r['run_b']}`) | {comp(r, 'hs')} | {comp(r, 'ss')} | "
            f"{r['dur_pairs']} ({r['dur_late_dropped']}), {r['dur_b_lower']} of {r['dur_nonzero']} "
            f"({r['dur_sign_p']}) | {float(r['dur_median_diff_s']):+.3f} | {r['dur_median_ratio']} "
            f"({r['dur_ratio_ci_low']}–{r['dur_ratio_ci_high']}) | {r['dur_pairs_as_measured']}, "
            f"{r['dur_median_ratio_as_measured']} |")
    notes = []
    for r in rows:
        ref = f"{r['group']} `{r['run_a']}` → `{r['run_b']}`"
        if r["group"] == "B3" and r["source"] == "new":
            notes.append(f"- **{ref}: do not cite its all-trials p-value.** The handshake completion's McNemar p "
                         f"({r['hs_mcnemar_p']}) counts {r['hs_knock_on_a']} knock-on failures (late trials after a "
                         f"stall); in step, A alone completed {r['hs_in_step_a_only']} and B alone {r['hs_in_step_b_only']} "
                         f"(p {r['hs_in_step_mcnemar_p']}). A review of 2026-12-02.")
        if int(r["trials_a"]) != int(r["trials_b"]):
            n = min(int(r["trials_a"]), int(r["trials_b"]))
            notes.append(f"- **{ref}** pairs a {r['trials_a']}-trial run with a {r['trials_b']}-trial one: it uses "
                         f"the first {n} seeds (a review of 2026-12-02).")
    tail = ["", "**Notes**", ""] + notes if notes else []
    return "\n".join(head + hdr + body + tail) + "\n"


def first_server_datagram(run: Path) -> dict[int, str]:
    """trial -> the action on the first server-to-client data frame of the trial (forward or drop), from the frame
    log cut at the trial markers (as e2_link.marker_rows cuts it)."""
    from orchestrator import e2_link as el
    frames = el.read_csv(run / "link.csv")
    starts = [i for i, f in enumerate(frames) if f["action"] == "trial_start"]
    lt = run / "link_trials.csv"
    names = list({r["trial"]: r for r in el.read_csv(lt)}.values()) if lt.exists() else []
    out: dict[int, str] = {}
    for k, i0 in enumerate(starts):
        i1 = next((j for j in range(i0 + 1, len(frames)) if frames[j]["action"] in ("trial_start", "trial_end")),
                  len(frames))
        t = int(names[k]["trial"]) if k < len(names) else k
        down = [f for f in frames[i0 + 1:i1] if f["direction"] == "ground_to_mcu" and f["action"] in ("forward", "drop")]
        if down:
            out[t] = down[0]["action"]
    return out


def cookie_counts(run_off: str = P(18), run_on: str = P(19)) -> dict[str, int]:
    """B3 like for like (a review of 2026-12-02): in-step trials (neither late) of each arm by the fate of
    the first server datagram and the handshake's completion."""
    out: dict[str, int] = {}
    for arm, rid in (("off", run_off), ("on", run_on)):
        d = run_dir(rid)
        tr, first = e2_pair.trials([d]), first_server_datagram(d)
        for t, v in tr.items():
            if v.get("late") or t not in first:
                continue
            key = f"{arm}_{'dropped' if first[t] == 'drop' else 'forwarded'}_{'completed' if v['hs_result'] == 'ok' else 'stalled'}"
            out[key] = out.get(key, 0) + 1
    return out


# The queue delay D of the paper's equation (4) (the decision of 2026-12-07 07:20 ET): cell b's four window-3 runs, rate
# limit off (0004, 0006) and on (0005, 0007), by the run list of 2026-12-04.
D_RUNS = {"0004": "off", "0005": "on", "0006": "off", "0007": "on"}


def _p90(v: list[float]) -> float:
    """The 90th percentile by the nearest rank the Finished-copy tool uses (index 9n // 10 of the sorted values)."""
    q = sorted(v)
    return q[min(len(q) - 1, (9 * len(q)) // 10)]


def d_section() -> str:
    """Per run: link.csv's queue_delay_ms over every forwarded frame, per direction (median, p90, max); and, over the ok
    trials, each client Finished copy's time from leaving the board to the arrival of the first server ACK offered after
    it reached the ground (orchestrator/e2_finished_cause.in_flight's round trip), pooled per copy (median, p90)."""
    from orchestrator import e2_finished_cause as fc
    from orchestrator import paper1_finished_cause as pfc
    out = ["", "## The queue delay D", "",
           "Cell b at window 3, the dedicated run's four runs: rate limit off (0004, 0006) and on (0005, 0007). **Queue "
           "delay** is the emulator's own `queue_delay_ms` (`link.csv`) of every frame it forwarded in the run, per "
           "direction: board to ground (`mcu_to_ground`) and ground to board. **Finished round trip** is, for each client "
           "Finished copy in an ok trial, the time from the copy leaving the board to the arrival at the board of the "
           "first server ACK offered after the copy reached the ground (`orchestrator/e2_finished_cause.py`, the round "
           "trip of its in-flight count), pooled over copies. The 90th percentile is the nearest rank (index 9n // 10).",
           "",
           "| run | rate limit | direction | frames | queue delay ms: median | p90 | max | Finished copies with an ACK | "
           "Finished round trip s: median | p90 |",
           "| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: |"]
    for n, lim in D_RUNS.items():
        run = pfc.D / f"paper1_run-85230a6-{n}-s00"
        q: dict[str, list[float]] = {}
        with (run / "link.csv").open(newline="") as f:
            for r in csv.DictReader(f):
                if r["action"] == "forward" and r["queue_delay_ms"]:
                    q.setdefault(r["direction"], []).append(float(r["queue_delay_ms"]))
        rtt = [v for r in fc.run_rows(run, pfc.FINISHED_BYTES, pfc.WINDOW_S) if r["result"] == "ok"
               for v in r.get("_rtt", [])]
        for k, d in enumerate(sorted(q)):
            v = q[d]
            fin = (f"{len(rtt):,} | {statistics.median(rtt):.2f} | {_p90(rtt):.2f}" if rtt else "0 | | ") if k == 0 \
                else " | | "
            out.append(f"| `paper1_run-85230a6-{n}` | {lim} | {d} | {len(v):,} | {statistics.median(v):.1f} | "
                       f"{_p90(v):.1f} | {max(v):.1f} | {fin} |")
    out += ["", "Finished copies here are those with a later server ACK (the round trip needs one), so they are fewer than "
            "`paper1_finished_cause.md` counts. Each off/on pair shares its profile (`leo_narrow`), link seed (1) and "
            "phase (0 for 0004 and 0005, 240 for 0006 and 0007): their equal ground-to-board maxima occur at different "
            "times in the two runs."]
    return "\n".join(out) + "\n"


def present(seg: str) -> bool:
    return len(list((ROOT / "data" / "raw" / "e2").glob(f"**/{seg}"))) == 1


def build() -> tuple[str, str]:
    """All comparisons where their runs are; in a tree that holds only the dedicated run's runs (the public release
    copy), its comparisons alone, and the header says so (the decision of 2026-12-09 09:00 ET, ruling 3)."""
    every = comparisons() + reproductions()
    kept = [c for c in every if present(str(c["run_a"])) and present(str(c["run_b"]))]
    if any(c["source"] == "new" for c in every if c not in kept):
        raise SystemExit("paper1_pairs: a comparison of the dedicated run lacks its runs")
    rows = [row(c) for c in kept]
    md = md_text(rows)
    if len(kept) < len(every):
        head = (f"**This copy holds the dedicated run's {len(kept)} comparisons only.** The October and reproduction "
                f"comparisons ({len(every) - len(kept)}) use runs that are not in this release; they are in the working "
                "record and in the paper's appendix.\n\n")
        i = md.index("\n\n") + 2
        md = md[:i] + head + md[i:]
    return csv_text(rows), md + d_section()


def b1_points() -> str:
    """The B1 (rate limit off -> on, window 3) pairs of the paper-1 run, as e2_pair.compare pairs them (sessions ok in
    both arms, seeds checked), with each pair's late flag."""
    out = io.StringIO()
    w = csv.DictWriter(out, POINT_COLUMNS, lineterminator="\n")
    w.writeheader()
    for c in comparisons():
        if c["group"] != "B1" or c["source"] != "new":
            continue
        ta, tb = e2_pair.trials([run_dir(str(c["run_a"]))]), e2_pair.trials([run_dir(str(c["run_b"]))])
        e2_pair.compare(ta, tb, 0, SEED, exclude_late=False)  # refuses unpaired seeds, as for the table
        for t in sorted(t for t in ta if t in tb and ta[t]["result"] == tb[t]["result"] == "ok"):
            if ta[t]["handshake_s"] is None or tb[t]["handshake_s"] is None:
                continue
            w.writerow({"group": "B1", "cell": c["cell"], "phase": c["phase"], "run_a": c["run_a"], "run_b": c["run_b"],
                        "trial": t, "handshake_s_a": f"{ta[t]['handshake_s']:.3f}",
                        "handshake_s_b": f"{tb[t]['handshake_s']:.3f}",
                        "late": int(bool(ta[t].get("late") or tb[t].get("late")))})
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    c, m = build()
    pts = b1_points()
    if a.check:
        stale = [p.name for p, t in ((OUT_CSV, c), (OUT_MD, m), (OUT_POINTS, pts)) if not p.exists() or p.read_text() != t]
        print(f"paper1_pairs: {'STALE: ' + ', '.join(stale) if stale else 'up to date'}")
        return 1 if stale else 0
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUT_CSV.write_text(c)
    OUT_MD.write_text(m)
    OUT_POINTS.write_text(pts)
    print(f"paper1_pairs: {OUT_CSV.relative_to(ROOT)}, {OUT_MD.relative_to(ROOT)} ({len(c.splitlines()) - 1} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
