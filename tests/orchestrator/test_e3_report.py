"""orchestrator.e3_report: budget arithmetic and the common 3.3 V basis (stage 16)."""

from __future__ import annotations

import pytest

from orchestrator import e3_report


def test_a_pass_budget_is_events_plus_idle_for_the_rest_of_the_pass():
    s = {"cell": "a", "profile": "ideal", "crypto": "asm", "run": "r", "setup_mj": 0.1, "setup_ms": 2.0,
         "hs_mj": 7.0, "hs_ms": 200.0, "key_update_mj": 0.7, "key_update_ms": 20.0, "tail_mj": 0.04, "tail_ms": 1.0,
         "echo_mj": 0.45, "echo_ms": 21.0}
    b = e3_report.budget(s, idle_mw=17.4, label="wfi")
    active_s = (2 + 200 + 20 + 1 + 90 * 21) / 1e3
    events = 0.1 + 7.0 + 0.7 + 0.04 + 90 * 0.45
    assert b["n_echo"] == 90 and b["events_mj"] == pytest.approx(events, abs=0.01)
    assert b["pass_mj"] == pytest.approx(events + 17.4 * (900 - active_s), abs=0.1)
    assert b["pass_mah"] == pytest.approx(b["pass_mj"] / 1e3 / 3.3 / 3.6, abs=1e-4)
    day = 6 * b["pass_mj"] + 17.4 * (86400 - 6 * 900)
    assert b["day_with_idle_mah"] == pytest.approx(day / 1e3 / 3.3 / 3.6, abs=0.01)

