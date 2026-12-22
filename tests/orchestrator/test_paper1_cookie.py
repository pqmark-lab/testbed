"""Paper 1, B3 like for like (the decision of 2026-12-02 13:58 ET, task 3; a review): a reviewed in-step
counts of the cookie comparison are held by code."""

from orchestrator import paper1_pairs


def test_the_cookie_comparisons_in_step_counts() -> None:
    c = paper1_pairs.cookie_counts()
    assert c["off_dropped_stalled"] == 4 and "off_dropped_completed" not in c  # cookie off: every in-step drop stalled
    assert c["on_dropped_completed"] == 5 and "on_dropped_stalled" not in c    # cookie on: every in-step drop completed
    assert c["off_forwarded_completed"] == 63 and "off_forwarded_stalled" not in c
