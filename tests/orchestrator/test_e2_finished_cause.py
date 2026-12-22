"""orchestrator/e2_finished_cause.py: classes and copies in flight."""

from __future__ import annotations

from orchestrator import e2_finished_cause as fc

UP, DOWN = "mcu_to_ground", "ground_to_mcu"


def test_each_copy_is_classed_by_what_reached_the_client_in_the_window():
    fr = [(0.0, DOWN, 300, "forward", 0.5),   # flight fragment, arrives 0.5
          (1.0, UP, 82, "forward", 0.0),      # fragment within 1.5 s
          (3.0, DOWN, 40, "forward", 0.2),    # ACK, arrives 3.2
          (3.5, UP, 82, "forward", 0.0),      # ack
          (3.6, DOWN, 300, "forward", 0.0),
          (3.7, UP, 82, "forward", 0.0),      # both
          (9.0, UP, 82, "forward", 0.0),      # none (timer); last arrival a fragment
          (9.5, DOWN, 40, "drop", 0.0)]       # dropped ACKs never arrive
    got = fc.classify(fr, 82, 1.5)
    assert (got["finished_up"], got["fragment"], got["ack"], got["both"], got["none"]) == (4, 1, 1, 1, 1)
    assert (got["last_ack"], got["last_fragment"]) == (1, 3)


def test_copies_sent_before_the_next_ack_returns_count_against_the_window():
    fr = [(float(t), UP, 82, "forward", 0.1) for t in range(5)] + [(0.5, DOWN, 40, "forward", 4.0)]
    fr.sort()
    got = fc.in_flight(fr, 82, 3)
    # copy 0 reaches the ground at 0.1; the ACK offered at 0.5 arrives at 4.5: copies 1-4 sent meanwhile
    assert got["inflight_p90"] == 4 and got["over_window"] == 1
