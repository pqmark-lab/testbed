"""the project's late-server rule (2026-11-16): one definition (orchestrator/server_late.py), applied in e2_pair."""

from __future__ import annotations

import json

from orchestrator import e2_pair
from orchestrator import server_late as sl


def _seg(root, name, flagged, margin=True):
    d = root / name
    d.mkdir()
    (d / "e2.json").write_text(json.dumps({"server_margin": {"flagged_trials": [str(t) for t in flagged]}} if margin
                                          else {}))
    return d


def test_late_trials_are_the_union_over_a_runs_segments(tmp_path):
    """A segment's margin also covers the next segment's first trial; another run in the same directory is apart."""
    s0 = _seg(tmp_path, "x-0000000-0000-s00", [2])
    _seg(tmp_path, "x-0000000-0000-s01", [5])
    _seg(tmp_path, "x-0000000-0001-s00", [9])
    assert sl.late_trials(s0) == frozenset({2, 5}) and sl.has_margin(s0)


def test_a_run_without_a_margin_has_lateness_unknown_not_absent(tmp_path):
    d = _seg(tmp_path, "y-0000000-0000-s00", [], margin=False)
    assert sl.late_trials(d) == frozenset() and not sl.has_margin(d)


def _t(hs: float, late: bool = False, result: str = "ok") -> dict:
    return {"result": result, "hs_result": "ok" if result in ("ok", "app_timeout") else result, "late": late,
            "seed": ("1", "1", "1:0"), "handshake_s": hs, "finished_up": hs, "ack_down": hs}


def test_a_pair_with_a_late_trial_leaves_the_durations_and_is_counted():
    a = {k: _t(10.0) for k in range(5)}
    b = {k: _t(9.0) for k in range(5)}
    b[0] = _t(14.0, late=True)  # one RTO longer: would be the only B-slower pair
    both, rows = e2_pair.compare(a, b, 0, 1)
    assert both == [1, 2, 3, 4] and rows[0]["late_dropped"] == 1 and rows[0]["lower"] == 4
    _, raw = e2_pair.compare(a, b, 0, 1, exclude_late=False)
    assert raw[0]["n"] == 5 and raw[0]["late_dropped"] == 0 and raw[0]["lower"] == 4


def test_a_failure_on_a_late_trial_is_a_knock_on_failure():
    a = {k: _t(10.0) for k in range(6)}
    b = {k: _t(9.0) for k in range(6)}
    b[1] = _t(0.0, late=True, result="hs_fail")   # knock-on
    b[2] = _t(0.0, result="hs_fail")              # in step
    c = e2_pair.completion(a, b, "handshake")
    assert (c["a_only"], c["knock_on_a"], c["knock_on_b"]) == (2, 0, 1)
    assert (c["in_step_pairs"], c["in_step_a_only"], c["in_step_b_only"]) == (5, 1, 0)
