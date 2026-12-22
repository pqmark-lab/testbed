"""orchestrator/e2_late_server.py: run ids, the segment join, and freshness."""

from __future__ import annotations

import json

from orchestrator import e2_late_server as ls


def test_campaign_and_run_from_segment_names():
    assert ls.run_of("final_e2_main-86b1a06-0042-s00") == "final_e2_main-86b1a06-0042"
    assert ls.campaign_of("final_e2_main-86b1a06-0042") == "final_e2_main"
    assert ls.campaign_of("e2_resume_check-bf2b727-0054-t72") == "e2_resume_check"


def test_a_flag_in_one_segment_counts_for_a_trial_in_the_next(tmp_path):
    """A segment's server_margin covers the next segment's first trial (e2_gx_pi4b_lt1-c9a1680-0000, s01 -> s02)."""
    s1, s2 = tmp_path / "x-0000000-0000-s01", tmp_path / "x-0000000-0000-s02"
    for d, trials, flagged in ((s1, (2, 3), ["4"]), (s2, (4,), [])):
        d.mkdir()
        (d / "e2.json").write_text(json.dumps({"server_margin": {"flagged_trials": flagged}}))
        (d / "e2.csv").write_text("trial,result,hs_result,handshake_ms\n" +
                                  "".join(f"{t},ok,ok,{100 + t}\n" for t in trials))
    r = ls.run_row("x-0000000-0000", [s1, s2], {"x-0000000-0000-s02"})
    assert r is not None and r["validity"] == "partial" and r["trials"] == 3 and r["flagged"] == 1 and r["flagged_trials"] == "4"
    assert r["median_hs_ms_unflagged"] == "102.500" and r["median_hs_ms_flagged"] == "104.000"


def test_the_survey_is_up_to_date():
    assert ls.main(["--check"]) == 0
