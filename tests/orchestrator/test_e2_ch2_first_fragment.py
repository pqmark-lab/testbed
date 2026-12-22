"""orchestrator/e2_ch2_first_fragment.py: one fixture trial of each kind, and the committed tables are fresh."""

from pathlib import Path

from orchestrator import e2_ch2_first_fragment as cf

FIXTURE = Path(__file__).parent / "fixtures/e2_ch2_first_fragment/run-s00"


def test_each_kind_of_trial():
    t = {r["trial"]: r for r in cf.run_trials(FIXTURE)}
    # 0: the first copy delivers every fragment, the first included
    assert (t["0"]["status"], t["0"]["first_fragment_copy"], t["0"]["first_fragment_lost"]) == ("counted", 0, 0)
    assert t["0"]["earlier_fragments_unused"] == 0 and t["0"]["answered_without_first_fragment"] == 0
    # 1: the first copy loses its first fragment; the second delivers it
    assert (t["1"]["status"], t["1"]["first_fragment_copy"], t["1"]["first_fragment_lost"]) == ("counted", 1, 1)
    assert t["1"]["earlier_fragments_unused"] == 0 and t["1"]["pattern"] == "dff|fff"
    # 2: copies 1 and 2 together delivered every fragment, yet the answer follows a third copy
    assert (t["2"]["first_fragment_copy"], t["2"]["first_fragment_lost"], t["2"]["earlier_fragments_unused"]) == (1, 1, 1)
    # 3: a copy one datagram short of the first: left out, with its reason
    assert t["3"]["status"] == "left_out" and t["3"]["reason"] == cf.LEFT_OUT["shape"]


def test_the_summary_counts_the_fixture():
    rows = cf.run_trials(FIXTURE)
    md = cf.summary(rows, 1)
    assert "trials counted: **3** in 1 runs" in md
    assert "First copy lost its first fragment: **2**" in md
    assert "server answered only after a further copy: **1**" in md
    assert "before any copy had delivered CH2's first fragment: **0**" in md


def test_the_tables_are_up_to_date():
    assert cf.main(["--check"]) == 0
