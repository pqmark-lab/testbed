"""orchestrator/paper1_hrr.py (the decision of 2026-12-13, condition 2): the lost-HelloRetryRequest counts
from the dedicated run's records, fresh, and in agreement with paper1_pairs' B3 row (the paired comparison the bundle
test pins)."""

import csv

import pytest

from orchestrator import paper1_hrr as ph
from orchestrator import paper1_pairs as pp
from tests import needs


def _rows():
    needs.inputs(*(ph.D / s for s in ph.RUNS))
    return ph.rows()


@pytest.mark.report_freshness
def test_paper1_hrr_is_up_to_date():
    needs.inputs(*(ph.D / s for s in ph.RUNS))
    assert ph.main(["--check"]) == 0


def test_the_counts_agree_with_the_paired_b3_row():
    rs = _rows()
    off = {r["trial"]: r for r in rs if r["cookie"] == "off"}
    on = {r["trial"]: r for r in rs if r["cookie"] == "on"}
    b3 = next(r for r in csv.DictReader(pp.OUT_CSV.open()) if r["group"] == "B3" and r["source"] == "new")
    off_fail = {t for t, r in off.items() if r["hs_result"] != "ok"}
    on_fail = {t for t, r in on.items() if r["hs_result"] != "ok"}
    assert len(off_fail - on_fail) == int(b3["hs_b_only"]) and len(on_fail - off_fail) == int(b3["hs_a_only"])
    # every failure not flagged late is a lost HelloRetryRequest; with the cookie none fails
    lost_failed = {t for t in off_fail if not off[t]["late"]}
    assert all(off[t]["hrr"] == "drop" for t in lost_failed)
    assert len(off_fail) - len(lost_failed) == int(b3["hs_knock_on_a"])
    # in step: neither arm's trial late; the paired comparison's b-only count
    assert len({t for t in lost_failed if not on[t]["late"]}) == int(b3["hs_in_step_b_only"])
    assert all(r["result"] == "ok" for r in on.values() if r["hrr"] == "drop" and not r["late"])


def test_the_helloretryrequest_is_found_in_every_on_time_trial():
    assert all(r["hrr"] in ("forward", "drop") for r in _rows() if not r["late"])
