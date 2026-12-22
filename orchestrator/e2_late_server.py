"""Late-server trials in the committed E2 runs (2026-11-16; B3's explanation, the decision 22:48Z; the ground's mechanism).

After a trial the ground waits up to SESSION_END_GRACE_S (2.0 s, since aaa075e9, 2026-11-05) for the server's session
to end before starting the next trial's server; the board's next ClientHello leaves E2_GAP_MS (1 s) after the trial.
When the session does not end on its own (a failed handshake, a lost close_notify), the next trial's first datagrams
reach the previous trial's server. e2_capture records it per trial in e2.json `server_margin`: the next server's
ready time against the trial's first datagram, one clock; a trial below flag_ms (100 ms) is in `flagged_trials`.

A run's segments are joined first: a segment's server_margin also covers the first trial of the next segment (the
trial whose ClientHello it saw), so flags are the union over the run's segments and trials are all its segments'
rows. Per run with a server_margin: trials, flagged trials, handshake failures (hs_result) and session failures (result) on
flagged and unflagged trials, and the handshake median over completed sessions with and without the flagged trials.
Nothing is excluded from any table here; this lists where flagged trials are, for the ruling.

    python -m orchestrator.e2_late_server            # write data/processed/e2/late_server.csv
    python -m orchestrator.e2_late_server --check    # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
EXPERIMENTS = ("e2", "e3", "e4")  # every experiment that runs the E2 client and ground (e2.csv, e2.json)
OUT = ROOT / "data" / "processed" / "e2" / "late_server.csv"
VALIDITY = ROOT / "data" / "run_validity.csv"
COLUMNS = ["experiment", "run", "campaign", "validity", "trials", "flagged", "hs_fail", "hs_fail_flagged", "session_fail", "session_fail_flagged",
           "flagged_completed", "median_hs_ms_all", "median_hs_ms_unflagged", "median_hs_ms_flagged", "flagged_trials"]


def run_of(seg: str) -> str:
    """e2_main-a5837dd-0052-s01 -> e2_main-a5837dd-0052 (the run; its segments share seeds and trial numbers)."""
    return seg.rsplit("-s", 1)[0]


RUN_ID = re.compile(r"^(?P<campaign>.+?)-(?P<commit>[0-9a-f]{7})-(?P<index>\d{4})(?:-.*)?$")


def campaign_of(run: str) -> str:
    """e2_main-a5837dd-0052 -> e2_main; e2_resume_check-bf2b727-0054-t72 -> e2_resume_check
    (<campaign>-<commit7>-<index>[-suffix]); a run id of another shape is its own campaign."""
    m = RUN_ID.match(run)
    return m.group("campaign") if m else run


def invalid_segments() -> set[str]:
    """Segments data/run_validity.csv marks invalid (valid = false)."""
    with VALIDITY.open(newline="") as fh:
        return {r["run_id"] for r in csv.DictReader(fh) if r["valid"].strip().lower() == "false"}


def run_row(run: str, segs: list[Path], invalid: set[str] | None = None) -> dict[str, object] | None:
    fl: set[int] = set()
    tr: dict[int, dict[str, str]] = {}
    margin = False
    for d in segs:
        try:
            sm = json.loads((d / "e2.json").read_text()).get("server_margin")
        except (FileNotFoundError, json.JSONDecodeError):
            sm = None
        if sm:
            margin = True
            fl |= {int(t) for t in sm.get("flagged_trials", [])}
        if (d / "e2.csv").exists():
            tr.update({int(r["trial"]): r for r in csv.DictReader((d / "e2.csv").open())})
    if not margin:
        return None
    hs_fail = {t for t, r in tr.items() if r.get("hs_result") != "ok"}
    ss_fail = {t for t, r in tr.items() if r["result"] != "ok"}

    def med(ts: set[int]) -> str:
        v = [float(tr[t]["handshake_ms"]) for t in ts if tr[t]["result"] == "ok" and tr[t]["handshake_ms"]]
        return f"{statistics.median(v):.3f}" if v else ""

    ok = set(tr) - ss_fail
    bad = sum(d.name in (invalid or set()) for d in segs)
    validity = "valid" if bad == 0 else ("invalid" if bad == len(segs) else "partial")
    return {"run": run, "campaign": campaign_of(run), "validity": validity, "trials": len(tr), "flagged": len(fl & set(tr)),
            "hs_fail": len(hs_fail), "hs_fail_flagged": len(hs_fail & fl), "session_fail": len(ss_fail),
            "session_fail_flagged": len(ss_fail & fl), "flagged_completed": len(fl & ok),
            "median_hs_ms_all": med(ok), "median_hs_ms_unflagged": med(ok - fl), "median_hs_ms_flagged": med(ok & fl),
            "flagged_trials": " ".join(str(t) for t in sorted(fl & set(tr)))}


def rows() -> list[dict[str, object]]:
    runs: dict[tuple[str, str], list[Path]] = {}
    for exp in EXPERIMENTS:
        for d in sorted({p.parent for p in (RAW / exp).glob("**/e2.csv")}):
            runs.setdefault((exp, run_of(d.name)), []).append(d)
    invalid = invalid_segments()
    out = [{"experiment": exp, **r} for (exp, run), segs in runs.items() if (r := run_row(run, segs, invalid))]
    return sorted(out, key=lambda r: (str(r["experiment"]), str(r["run"])))


def csv_text(rs: list[dict[str, object]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rs)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = csv_text(rows())
    if a.check:
        ok = OUT.exists() and OUT.read_text() == text
        print(f"e2_late_server: {'up to date' if ok else 'STALE'}")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"e2_late_server: {OUT.relative_to(ROOT)} ({len(text.splitlines()) - 1} runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
