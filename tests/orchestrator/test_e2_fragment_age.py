"""orchestrator/e2_fragment_age.py: copy numbers by burst, the trigger's queue age, answered fragments."""

from __future__ import annotations

import pytest

from orchestrator import e2_fragment_age as fa

UP, DOWN = "mcu_to_ground", "ground_to_mcu"


def test_a_finished_copy_answering_a_stale_resend_and_every_fragment_answered():
    # Flight [256, 44, 82]: copy 0 offered at 1 s, a resend at 3 s; both queue on the link. The client's
    # first Finished (82 up) follows copy 0's last fragment; each fragment of the resend, arriving 10 s
    # after it was offered, is answered by a Finished before the next down datagram.
    fr = [(0.0, UP, 115, "forward", 0.0), (0.5, DOWN, 168, "forward", 0.0), (0.6, UP, 256, "forward", 0.0)]
    fr += [(1.0, DOWN, n, "forward", q) for n, q in ((256, 0.5), (44, 1.0), (82, 1.5))]
    fr += [(3.0, DOWN, n, "forward", q) for n, q in ((256, 10.0), (44, 11.0), (82, 12.0))]
    fr += [(2.6, UP, 82, "forward", 0.0)]
    fr += [(t, UP, 82, "forward", 0.0) for t in (13.1, 14.1, 15.1)]
    fr.sort()
    got = fa.trial_ages(fr, 82, 1.5, 0.5)
    assert got is not None
    assert {k: got[k] for k in fa.COUNTS} == {
        "finished_after_first": 3, "by_fragment": 3, "by_first_copy": 0, "by_resend": 3,
        "sent_before_first_finished": 0, "arrived_after_server_stopped": 3,
        "fragments_after_first": 3, "answered": 3, "bursts_after_first": 1}
    assert (got["age_median_s"], got["age_p90_s"], got["drain_s"]) == ("11.0", "12.0", "12.0")


def test_a_trial_without_a_finished_is_left_out():
    assert fa.trial_ages([(0.0, UP, 115, "forward", 0.0), (0.5, DOWN, 168, "forward", 0.0)], 82, 1.5, 0.5) is None


def test_total_row_sums_the_named_runs():
    """--total (the decision of 2026-12-12 09:45 ET, item 4): the paper's "6,071 of 6,153" is a printed sum."""
    from orchestrator import e2_fragment_age as fa

    def row(run, trial, by, before):
        r = {c: 0 for c in fa.COUNTS}
        r.update({"run_id": f"{run}-s00", "trial": trial, "result": "ok", "finished_after_first": by,
                  "by_fragment": by, "by_resend": by, "sent_before_first_finished": before, "drain_s": "1.0"})
        return r
    rows = [row("r-0016", 0, 4315, 4265), row("r-0017", 0, 1838, 1806)]
    md = fa.markdown(rows, 1.5, [("r-0016 + 0017", ["r-0016", "r-0017"])])
    last = md.strip().splitlines()[-1]
    assert last.startswith("| r-0016 + 0017 (sum) | 2 | 6,153 |") and "| 6,071 (98.7 %) |" in last
    assert fa.markdown(rows, 1.5) == "\n".join(md.strip().splitlines()[:-1]) + "\n"  # without --total: unchanged
    with pytest.raises(SystemExit):
        fa.markdown(rows, 1.5, [("x", ["r-0016", "r-9999"])])
