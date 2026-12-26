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


# The findings: findings() returns two, on the two cases reported to wolfSSL (the resend rate limit, the lost
# HelloRetryRequest). Every number is read from paper1_pairs.csv and paper1_hrr.csv here; the configurations and phases
# are the bundle's own names (CELLS, PHASES). design_rule is None: paper1_pairs.md states none. The wolfSSL paragraph is
# wolfSSL's fact, read from its public repository, not from this release's data: WOLFSSL below.
def _config(cell: str) -> str:
    """A cell's configuration in the bundle's names: X25519MLKEM768 + ML-DSA-44."""
    from orchestrator.bundle import CELLS
    k, a = CELLS[cell]
    return f"{k} + {a.split(' (')[0].replace(' certificate', '')}"


def _phase(phase: str) -> str:
    """A pass phase in the bundle's names: 240 s into the pass."""
    from orchestrator.bundle import PHASES
    return PHASES[f"{float(phase):.1f}"][0]


PROFILE = "the narrowband LEO pass"
PIN = "3c5eead4"  # libs/wolfssl in release/sources/1.0.1.json (wolfSSL 5.9.4); the test checks it
WOLFSSL = {"e2p_rate_limit_shortens": ("#12022", "5 November 2026", "#12205", "9 December 2026", "94fda2e5"),
           "e2p_cookie": ("#12136", "15 November 2026", "#12224", "1 December 2026", "b0659def")}
WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def _wolfssl(fid: str) -> str:
    issue, opened, pr, merged, commit = WOLFSSL[fid]
    return (f"Reported to wolfSSL as issue {issue} on {opened} and fixed by pull request {pr}, merged on {merged}. "
            "According to wolfSSL's public repository, the fix is in wolfSSL 5.9.6 (released 20 December 2026; merge "
            f"commit `{commit}`). Every row here was measured on wolfSSL 5.9.4 (pin `{PIN}`), before the fix. The "
            "testbed has no run on a version with the fix.")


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


def _hrr() -> dict[str, Any]:
    """The lost HelloRetryRequest, counted from paper1_hrr.csv over the trials that were not late, per cookie arm."""
    from orchestrator import paper1_hrr
    with paper1_hrr.OUT_CSV.open(newline="") as f:
        rows = list(csv.DictReader(f))
    out: dict[str, Any] = {}
    for arm in ("off", "on"):
        a = [r for r in rows if r["cookie"] == arm]
        on_time = [r for r in a if r["late"] == "0"]
        lost = [r for r in on_time if r["hrr"] == "drop"]
        arrived = [r for r in on_time if r["hrr"] == "forward"]
        out[arm] = {"trials": len(a), "on_time": len(on_time), "lost": len(lost),
                    "lost_failed": [r for r in lost if r["hs_result"] != "ok"],
                    "lost_completed": sum(r["hs_result"] == "ok" for r in lost),
                    "arrived": len(arrived), "arrived_completed": sum(r["hs_result"] == "ok" for r in arrived)}
    return out


def findings(run_id_of: Callable[[Path], str]) -> list[dict[str, Any]]:
    R = _csv_rows()
    rid = lambda r: [run_id_of(pp.run_dir(r["run_a"])), run_id_of(pp.run_dir(r["run_b"]))]
    ev = lambda rs: {"run_ids": sorted({x for r in rs for x in rid(r)}), "figure_ids": ["e2_paired_ratio"]}
    out = []
    c1 = "rate limit off -> on, window 3"
    a0, a240, b0, b240 = (R[("B1", c1, c, p)] for c, p in (("a", "0"), ("a", "240"), ("b", "0"), ("b", "240")))
    deg = float(a240["dur_ratio_ci_low"]) == float(a240["dur_ratio_ci_high"]) == 1.0
    p0, p240 = _phase("0"), _phase("240")
    out.append({"id": "e2p_rate_limit_shortens", "title": "The resend rate limit shortens the handshake with an ML-DSA-44 certificate",
                "text": (f"On {PROFILE}, with {_config('b')}, turning wolfSSL's resend rate limit on shortens the handshake: "
                         f"the median ratio on / off is {_ratio(b0)} {p0} and {_ratio(b240)} {p240}. "
                         f"{_cap(p240)}, the {b240['hs_b_only']} handshakes that failed with the limit off all "
                         f"completed with it on. With {_config('a')}, the ratio is {_ratio(a0)} {p0} and "
                         + (f"no difference {p240}: in every pair the two durations differ by less than 3 ms, so the "
                            "ratio and its interval are 1.000." if deg else f"{_ratio(a240)} {p240}.")
                         + "\n\n" + _wolfssl("e2p_rate_limit_shortens")),
                "statistic": (f"{_config('b')}, {p240}: completion both / off only / on only / "
                              f"neither {b240['hs_both']} / {b240['hs_a_only']} / {b240['hs_b_only']} / {b240['hs_neither']}, "
                              f"exact McNemar p {b240['hs_mcnemar_p']} (in step {b240['hs_in_step_mcnemar_p']}); the duration "
                              f"ratio over {b240['dur_pairs']} pairs, on faster in {b240['dur_b_lower']} of {b240['dur_nonzero']}."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev([a0, a240, b0, b240])})
    k3 = R[("B3", "cookie off -> on (the lost HelloRetryRequest)", "a", "0")]
    h = _hrr()
    off, on = h["off"], h["on"]
    stalls = off["lost_failed"]
    assert stalls and len(stalls) == off["lost"] and on["lost_completed"] == on["lost"]  # the case the text states
    assert off["arrived_completed"] == off["arrived"] and {r["err"] for r in stalls} == {"-308"}
    t_lo, t_hi = (f"{x / 1000:.1f}" for x in (min(float(r["handshake_ms"]) for r in stalls),
                                              max(float(r["handshake_ms"]) for r in stalls)))
    n = int(k3["hs_pairs"])
    on_ok, off_ok = int(k3["hs_both"]) + int(k3["hs_b_only"]), int(k3["hs_both"]) + int(k3["hs_a_only"])
    off_fail = n - off_ok
    unpaired = len(stalls) - int(k3["hs_in_step_b_only"])
    assert off["trials"] == on["trials"] == n and int(k3["hs_neither"]) == 0 and int(k3["hs_a_only"]) == 0
    out.append({"id": "e2p_cookie",
                "title": f"The lost HelloRetryRequest: {WORDS[len(stalls)]} stalls with the cookie exchange off, none with it on",
                "text": (f"On {PROFILE}, {p0}, with {_config('a')} and the resend rate limit on, the server ran with its "
                         f"cookie exchange off and on, {n} trials each on the same seeds. Counted by the fate of the "
                         "server's first datagram, the HelloRetryRequest, over the trials that were not late: without "
                         f"the cookie exchange it was lost in {off['lost']} of {off['on_time']} trials, and all "
                         f"{off['lost']} stalled and failed (error \u2212308 after {t_lo}\u2013{t_hi} s), while the "
                         f"{off['arrived']} where it arrived completed; with it, it was lost in {on['lost']} of "
                         f"{on['on_time']} trials, and all {on['lost']} completed. The per-trial record is "
                         "`data/processed/e2/paper1_hrr.csv`."
                         "\n\n"
                         f"Paired by seed, {on_ok} of {n} handshakes completed with the cookie exchange on and {off_ok} "
                         f"with it off; {k3['hs_knock_on_a']} of the {off_fail} failures were knock-on failures of late "
                         f"trials. Over the {k3['hs_in_step_pairs']} pairs where neither trial was late, "
                         f"{k3['hs_in_step_b_only']} failed only without the cookie exchange (exact McNemar p "
                         f"{k3['hs_in_step_mcnemar_p']}): {WORDS[unpaired]} of the {len(stalls)} stalls "
                         f"{'was' if unpaired == 1 else 'were'} paired with a late trial in the other run. Where both "
                         f"completed, the ratio on / off is {_ratio(k3)}."
                         "\n\n" + _wolfssl("e2p_cookie")),
                "statistic": (f"Completion {k3['hs_both']} / {k3['hs_a_only']} / {k3['hs_b_only']} / {k3['hs_neither']}; "
                              f"knock-on failures {k3['hs_knock_on_a']} / {k3['hs_knock_on_b']}; in step p "
                              f"{k3['hs_in_step_mcnemar_p']}. The all-trials p is not cited (the report's note)."),
                "design_rule": None, "comparison": COMPARISON, "evidence": ev([k3])})
    return out
