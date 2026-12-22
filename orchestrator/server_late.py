"""Late-server trials: the rule of 2026-11-16 (23:39Z item 2), one definition for every summary.

A trial is **server_late** when its server was ready less than SERVER_MARGIN_FLAG_MS (100 ms) before the trial's first
datagram, or after it: e2.json `server_margin.flagged_trials`, written by e2_capture for every run since 2026-10-30
(agreed with the ground; over every committed margin none lies between 0 and 500 ms, so it is the same set as "not ready
before the first datagram"). Since the 2.0 s session-end grace (aaa075e9, 2026-11-05) such a trial's first ClientHello
can reach the previous trial's server; a completed one then takes one RTO (+5 s) longer.

The rule:
- duration statistics (medians, intervals, paired ratios) exclude server_late trials; a pair is dropped from the
  duration pairs if either arm's trial is server_late; the as-measured value is reported beside, with the counts;
- a failure on a server_late trial is a knock-on failure, reported separately from failures on in-step trials;
  completions on server_late trials stay completions;
- data/raw is untouched: this is read from the runs' own e2.json.

A run's segments are joined: a segment's margin also covers the next segment's first trial, so a run's late trials are
the union of its segments' flagged_trials. A run with no server_margin (before 2026-10-30, or without the inputs) has
none known: `late_trials` returns an empty set and `has_margin` says so.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

SERVER_MARGIN_FLAG_MS = 100.0  # e2_capture's flag (the definition above)


def run_of(seg: str) -> str:
    """final_e2_main-86b1a06-0042-s01 -> final_e2_main-86b1a06-0042 (a run's segments share seeds and trial numbers)."""
    return seg.rsplit("-s", 1)[0] if "-s" in seg else seg


def segments(run_dir: Path) -> list[Path]:
    """Every segment directory of the run that `run_dir` (one of its segments) belongs to, in the same parent."""
    run = run_of(run_dir.name)
    return sorted(d for d in run_dir.parent.iterdir() if d.is_dir() and run_of(d.name) == run)


@cache
def _margins(run_dir: Path) -> tuple[bool, frozenset[int]]:
    found, late = False, set()
    for d in segments(run_dir):
        try:
            sm = json.loads((d / "e2.json").read_text()).get("server_margin")
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        if sm:
            found = True
            late |= {int(t) for t in sm.get("flagged_trials", [])}
    return found, frozenset(late)


def late_trials(run_dir: Path) -> frozenset[int]:
    """The run's server_late trials (empty when the run has no server_margin)."""
    return _margins(Path(run_dir).resolve())[1]


def has_margin(run_dir: Path) -> bool:
    """Whether any segment of the run recorded a server_margin (else lateness is unknown, not absent)."""
    return _margins(Path(run_dir).resolve())[0]
