"""The experiment E2-paired for the launch bundle (schema 0.1.6; the decisions of 2026-12-04 00:25 ET, ruling 1, and
2026-12-08 09:50 ET, ruling 5): the dedicated DTLS run's paired comparisons, one row per pair of trials run on the same
seed in two arms (aggregate paired_trial), and one figure of each comparison's median duration ratio with its bootstrap
interval. Built from orchestrator/paper1_pairs.py's comparisons whose source is the dedicated run ("new"), and from the
runs themselves (orchestrator/e2_pair.py), never from a report's text.

A row's run_ids are both arms' runs (schema 0.1.6) and its run_id arm A's, for older readers; the trial and its seed
are in the row's note, not a filter dimension (the decision of 2026-12-09 09:00 ET). Durations are given only where the session completed
in both trials of the pair (the comparison's rule); the late flags say which pairs the durations' statistic drops.
Ratios and intervals come from data/processed/e2/paper1_pairs.csv, the export's own computation."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Callable

from orchestrator import e2_pair
from orchestrator import paper1_pairs as pp

EXP_ID = "E2-paired"
OUTCOME = {"ok": "The trial completed it.", "failed": "The trial did not complete it."}
LATE = {"yes": "The trial's server was ready late (the rule of 2026-11-16): its duration is not a valid sample.",
        "no": "The trial's server was ready in time."}
COMPARISON = ("pairs of the same seed in arm A and arm B; durations over the pairs whose sessions completed in both and "
              "neither trial was late; the median of B / A with a percentile bootstrap interval, "
              f"{pp.RESAMPLES:,} resamples, seed {pp.SEED}.")


def new_comparisons() -> list[dict[str, Any]]:
    """The dedicated run's comparisons (source "new"), in paper1_pairs' order."""
    return [c for c in pp.comparisons() if c["source"] == "new"]


def _key(c: dict[str, Any]) -> tuple[str, str, str, str]:
    return str(c["group"]), str(c["cell"]), str(c["phase"]), f"{c['run_a']} -> {c['run_b']}"


def _outcome(v: str) -> str:
    return "ok" if v == "ok" else "failed"


def rows(run_id_of: Callable[[Path], str]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """One row per paired trial of every new comparison, and the run index entries of their runs."""
    out, runs = [], {}
    for c in new_comparisons():
        da, db = pp.run_dir(str(c["run_a"])), pp.run_dir(str(c["run_b"]))
        ra, rb = run_id_of(da), run_id_of(db)
        for d, r in ((da, ra), (db, rb)):
            runs.setdefault(r, {"manifest": str((d / "manifest.json").relative_to(pp.ROOT)), "raw_data_url": None})
        ta, tb = e2_pair.trials([da]), e2_pair.trials([db])
        for t in sorted(set(ta) & set(tb)):
            a, b = ta[t], tb[t]
            if a["seed"] != b["seed"]:
                raise SystemExit(f"bundle_e2paired: {ra} / {rb} trial {t}: seeds differ")
            both = a["result"] == b["result"] == "ok"
            dur = lambda x: round(float(x["handshake_s"]), 3) if both and x["handshake_s"] is not None else None
            out.append({"run_id": ra, "run_ids": [ra, rb],
                        "dimensions": {"group": str(c["group"]), "comparison": str(c["comparison"]),
                                       "cell": str(c["cell"]), "phase": int(c["phase"]),
                                       "arm_a": str(c["label_a"]), "arm_b": str(c["label_b"]), "trial": t},
                        "note": f"trial {t}, seed {'/'.join(a['seed'])}",
                        "measures": {"handshake_a": _outcome(a["hs_result"]), "handshake_b": _outcome(b["hs_result"]),
                                     "session_a": _outcome(a["result"]), "session_b": _outcome(b["result"]),
                                     "handshake_s_a": dur(a), "handshake_s_b": dur(b),
                                     "late_a": "yes" if a.get("late") else "no",
                                     "late_b": "yes" if b.get("late") else "no"}})
    return out, runs


def figure(run_id_of: Callable[[Path], str]) -> dict[str, Any]:
    """Each new comparison's median ratio B / A of the handshake duration, with its interval (paper1_pairs.csv)."""
    want = {_key(c): c for c in new_comparisons()}
    series: dict[str, list[dict[str, Any]]] = {}
    with pp.OUT_CSV.open(newline="") as f:
        for r in csv.DictReader(f):
            k = (r["group"], r["cell"], r["phase"], f"{r['run_a']} -> {r['run_b']}")
            if k not in want or not r["dur_median_ratio"]:
                continue
            c = want[k]
            series.setdefault(str(c["comparison"]), []).append(
                {"x": _label(r["cell"], r["phase"]), "y": float(r["dur_median_ratio"]),
                 "low": float(r["dur_ratio_ci_low"]), "high": float(r["dur_ratio_ci_high"]),
                 "run_ids": [run_id_of(pp.run_dir(r["run_a"])), run_id_of(pp.run_dir(r["run_b"]))]})
    return {"id": "e2_paired_ratio", "experiment": EXP_ID, "chart": "bar", "basis": "measured",
            "caption": "Handshake duration, arm B over arm A, per comparison of the dedicated run (median of the "
                       "paired ratios, with its 95 % bootstrap interval).",
            "comparison": COMPARISON,
            "x_axis": {"label": "Cell and phase", "unit": None}, "y_axis": {"label": "Duration B / A", "unit": None},
            "series": [{"label": k, "basis": "measured", "points": v} for k, v in series.items()]}


def experiment(run_id_of: Callable[[Path], str]) -> tuple[tuple, dict[str, dict[str, Any]], dict[str, list], dict]:
    """(id, title, family, description, rows, dimensions, measures), the run index additions, the registry sections,
    and the figure."""
    rs, runs = rows(run_id_of)
    dims = [{"name": "group", "label": "Group"}, {"name": "comparison", "label": "Comparison"},
            {"name": "cell", "label": "Cell", "registry": "cells"}, {"name": "phase", "label": "Pass phase"},
            {"name": "arm_a", "label": "Arm A"}, {"name": "arm_b", "label": "Arm B"},
            {"name": "trial", "label": "Trial", "filter": False}]  # an identifier, not a filter (2026-12-11 21:45 ET)
    cat = lambda n, lab, vl: {"name": n, "label": lab, "value_type": "category", "value_list": vl,
                              "aggregate": "paired_trial"}
    meas = [cat("handshake_a", "Handshake, arm A", "e2p_outcome"), cat("handshake_b", "Handshake, arm B", "e2p_outcome"),
            cat("session_a", "Session, arm A", "e2p_outcome"), cat("session_b", "Session, arm B", "e2p_outcome"),
            {"name": "handshake_s_a", "label": "Handshake time, arm A", "unit": "s", "kind": "lower_is_better",
             "aggregate": "paired_trial"},
            {"name": "handshake_s_b", "label": "Handshake time, arm B", "unit": "s", "kind": "lower_is_better",
             "aggregate": "paired_trial"},
            cat("late_a", "Server ready late, arm A", "e2p_late"), cat("late_b", "Server ready late, arm B", "e2p_late")]
    entry = lambda d: [{"id": k, "name": k, "description": v} for k, v in d.items()]
    reg = {"value_lists": [{"id": "e2p_outcome", "values": entry(OUTCOME)}, {"id": "e2p_late", "values": entry(LATE)}]}
    exp = (EXP_ID, "DTLS 1.3 handshake: paired comparisons", "handshake",
           "The dedicated run's comparisons on the L552 client and the Pi ground: each row is one pair of trials run on "
           "the same seed in two arms (rate limit, window, cookie and the like), with both arms' outcomes and, where "
           "both sessions completed, both handshake times. " + COMPARISON, rs, dims, meas)
    return exp, runs, reg, figure(run_id_of)


# The four findings (the decision of 2026-12-09 09:00 ET, ruling 1): built behind their own option, off by default.
# Every number is read from paper1_pairs.csv here; the configuration words are the bundle's own (KEX, AUTH); the phases
# in the words. design_rule is None: paper1_pairs.md states none.
CONFIG = {"a": "hybrid key exchange (X25519 + ML-KEM-768) with an ECDSA P-256 certificate",
          "b": "hybrid key exchange (X25519 + ML-KEM-768) with an ML-DSA-44 certificate",
          "f": "classical key exchange (X25519) with an ECDSA P-256 certificate"}
PHASE = {"0": "early in the pass (phase 0)", "240": "late in the pass (phase 240)"}


def _label(cell: str, phase: str) -> str:
    """A point's label in the registry's names (release 1.0.1): the cell's key exchange and authentication, and the pass
    phase."""
    from orchestrator.bundle import CELLS, PHASES
    k, a = CELLS[cell]
    return f"{k} + {a.split(' (')[0].replace(' certificate', '')}, {PHASES[f'{float(phase):.1f}'][0]}"


def _cap(t: str) -> str:
    """The first letter upper case, the rest as written (str.capitalize lowercases X25519, ML-KEM-768, ML-DSA-44)."""
    return t[:1].upper() + t[1:]


def _csv_rows() -> dict[tuple[str, str, str, str], dict[str, str]]:
    with pp.OUT_CSV.open(newline="") as f:
        return {(r["group"], r["comparison"], r["cell"], r["phase"]): r for r in csv.DictReader(f) if r["source"] == "new"}


def _ratio(r: dict[str, str]) -> str:
    return f"{float(r['dur_median_ratio']):.3f} (95 % interval {float(r['dur_ratio_ci_low']):.3f}–{float(r['dur_ratio_ci_high']):.3f})"


def findings(run_id_of: Callable[[Path], str]) -> list[dict[str, Any]]:
    R = _csv_rows()
    rid = lambda r: [run_id_of(pp.run_dir(r["run_a"])), run_id_of(pp.run_dir(r["run_b"]))]
    ev = lambda rs: {"run_ids": sorted({x for r in rs for x in rid(r)}), "figure_ids": ["e2_paired_ratio"]}
    out = []
    c1 = "rate limit off -> on, window 3"
    a0, a240, b0, b240 = (R[("B1", c1, c, p)] for c, p in (("a", "0"), ("a", "240"), ("b", "0"), ("b", "240")))
    deg = float(a240["dur_ratio_ci_low"]) == float(a240["dur_ratio_ci_high"]) == 1.0
    out.append({"id": "e2p_rate_limit_shortens", "title": "The resend rate limit shortens the handshake with an ML-DSA-44 certificate",
                "text": (f"With {CONFIG['b']}, turning wolfSSL's resend rate limit on shortens the handshake: the median "
                         f"ratio on / off is {_ratio(b0)} {PHASE['0']} and {_ratio(b240)} {PHASE['240']}. "
                         f"{_cap(PHASE['240'])}, the {b240['hs_b_only']} handshakes that failed with the limit off all "
                         f"completed with it on. With {CONFIG['a']}, the ratio is {_ratio(a0)} {PHASE['0']} and "
                         + (f"no difference {PHASE['240']}: in every pair the two durations differ by at most 2 ms, so the "
                            "ratio and its interval are 1.000." if deg else f"{_ratio(a240)} {PHASE['240']}.")),
                "statistic": (f"{_cap(CONFIG['b'])}, {PHASE['240']}: completion both / off only / on only / "
                              f"neither {b240['hs_both']} / {b240['hs_a_only']} / {b240['hs_b_only']} / {b240['hs_neither']}, "
                              f"exact McNemar p {b240['hs_mcnemar_p']} (in step {b240['hs_in_step_mcnemar_p']}); the duration "
                              f"ratio over {b240['dur_pairs']} pairs, on faster in {b240['dur_b_lower']} of {b240['dur_nonzero']}."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev([a0, a240, b0, b240])})
    on = [r for k, r in R.items() if k[0] == "B2" and "rate limit on" in k[1]]
    lo, hi = min(float(r["dur_median_ratio"]) for r in on), max(float(r["dur_median_ratio"]) for r in on)
    off0, off240 = R[("B2", "window 3 -> 255, rate limit off", "b", "0")], R[("B2", "window 3 -> 255, rate limit off", "b", "240")]
    out.append({"id": "e2p_window_with_limit", "title": "With the rate limit on, a larger window changes the handshake little",
                "text": (f"With the rate limit on, a larger acknowledgement window changes the handshake little: the median "
                         f"ratio is between {lo:.3f} and {hi:.3f} for both configurations, early and late in the pass. With "
                         f"the limit off and {CONFIG['b']}, a window of 255 shortens it as the limit does: {_ratio(off0)} "
                         f"{PHASE['0']} and {_ratio(off240)} {PHASE['240']}. {_cap(PHASE['240'])}, "
                         f"{off240['hs_b_only']} handshakes that failed at window 3 completed at window 255."),
                "statistic": (f"Window 255, limit off, {CONFIG['b']}, {PHASE['240']}: completion {off240['hs_both']} / "
                              f"{off240['hs_a_only']} / {off240['hs_b_only']} / {off240['hs_neither']}, exact McNemar p "
                              f"{off240['hs_mcnemar_p']}; the duration ratio over {off240['dur_pairs']} pairs, faster in "
                              f"{off240['dur_b_lower']} of {off240['dur_nonzero']}."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev(on + [off0, off240])})
    k3 = R[("B3", "cookie off -> on (the lost HelloRetryRequest)", "a", "0")]
    cc = pp.cookie_counts()
    out.append({"id": "e2p_cookie", "title": "The server's cookie exchange: no significant change in completion",
                "text": (f"With the server's cookie exchange on ({CONFIG['a']}, {PHASE['0']}), {k3['hs_b_only']} handshakes "
                         f"completed that failed with it off, but {k3['hs_knock_on_a']} of those failures were knock-on "
                         "failures of trials whose server was ready late. Over the pairs where neither trial was late, the "
                         f"difference is not significant (exact McNemar p {k3['hs_in_step_mcnemar_p']}). Where both "
                         f"completed, the cookie lengthens the handshake: median ratio {_ratio(k3)}. These counts are "
                         f"over all {int(k3['hs_both']) + int(k3['hs_a_only']) + int(k3['hs_b_only']) + int(k3['hs_neither'])} "
                         "pairs; the paper counts the trials where neither was late by the fate of the server's first "
                         f"datagram instead: without the cookie {cc['off_forwarded_completed']} forwarded and "
                         f"{cc['off_dropped_stalled']} dropped and stalled, with it {cc['on_dropped_completed']} dropped "
                         "and completed."),
                "statistic": (f"Completion {k3['hs_both']} / {k3['hs_a_only']} / {k3['hs_b_only']} / {k3['hs_neither']}; "
                              f"knock-on failures {k3['hs_knock_on_a']} / {k3['hs_knock_on_b']}; in step p "
                              f"{k3['hs_in_step_mcnemar_p']}. The all-trials p is not cited (the report's note)."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev([k3])})
    c4 = "RTO 1 s -> 5 s, rate limit on"
    ka, kf = R[("B4", c4, "a", "0")], R[("B4", c4, "f", "0")]
    inc = float(ka["dur_ratio_ci_low"]) <= 1.0 <= float(ka["dur_ratio_ci_high"])
    out.append({"id": "e2p_rto", "title": "A 5 s first retransmission timeout shortens the classical handshake",
                "text": (f"With the rate limit on, {PHASE['0']}, raising the client's first retransmission timeout from 1 s "
                         f"to 5 s shortens the handshake with {CONFIG['f']}: median ratio {_ratio(kf)}. With {CONFIG['a']} "
                         f"the ratio is {_ratio(ka)}" + ("; the interval includes 1." if inc else ".")
                         + " Every handshake completed in both arms."),
                "statistic": (f"{_cap(CONFIG['f'])}: {kf['dur_pairs']} pairs ({kf['dur_late_dropped']} late dropped), "
                              f"5 s faster in {kf['dur_b_lower']} of {kf['dur_nonzero']} (sign test p {kf['dur_sign_p']}); "
                              f"{CONFIG['a']}: {ka['dur_b_lower']} of {ka['dur_nonzero']} (p {ka['dur_sign_p']})."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev([ka, kf])})
    return out
