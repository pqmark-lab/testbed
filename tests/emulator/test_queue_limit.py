"""Transmit-buffer limit (queue_limit_bytes): drop_queue_full in virtual time and end to end."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from emulator import Action, Direction, FrameLog, ProfileError, load_profile

from .conftest import make_link, make_profile
from .test_bridge import Harness

# 8000 bit/s = 1000 B/s: a 100 B frame occupies the link for 0.1 s.
RATE_BPS = 8000


def test_full_buffer_drops_and_never_queues() -> None:
    link = make_link(make_profile(rate_bps=RATE_BPS, mtu_bytes=100, queue_limit=300))
    decisions = [link.submit(0.0, 100) for _ in range(5)]
    assert [d.action for d in decisions] == [Action.FORWARD] * 3 + [Action.DROP_QUEUE_FULL] * 2
    for d in decisions[3:]:
        assert d.queue_delay_s is None and d.deliver_at is None
    assert link.buffered_bytes(0.0) == 300


def test_buffer_counts_the_frame_being_sent_and_frees_as_frames_finish() -> None:
    link = make_link(make_profile(rate_bps=RATE_BPS, mtu_bytes=100, queue_limit=300))
    for _ in range(3):
        link.submit(0.0, 100)                       # tx ends at 0.1, 0.2, 0.3
    assert link.submit(0.05, 100).action is Action.DROP_QUEUE_FULL   # first still on the wire
    d = link.submit(0.1, 100)                        # first finished: room for one
    assert d.action is Action.FORWARD
    # Rejected frames did not occupy the link: this one starts right after the third.
    assert d.queue_delay_s == pytest.approx(0.2)
    assert d.deliver_at == pytest.approx(0.4)
    assert link.buffered_bytes(0.4) == 0


def test_partial_fit_is_rejected_whole_and_smaller_frame_still_fits() -> None:
    link = make_link(make_profile(rate_bps=RATE_BPS, mtu_bytes=256, queue_limit=300))
    link.submit(0.0, 250)
    assert link.submit(0.0, 100).action is Action.DROP_QUEUE_FULL    # 350 > 300; never fragmented
    assert link.submit(0.0, 50).action is Action.FORWARD             # 300 fits exactly


def test_rejected_frames_do_not_advance_the_loss_model() -> None:
    # With 50 % loss, the accepted frames must see the same loss pattern as
    # the same frames on a link that never saw the rejected ones.
    profile = make_profile(rate_bps=RATE_BPS, mtu_bytes=100, queue_limit=100, p_loss=0.5)
    limited, reference = make_link(profile, seed=3), make_link(make_profile(rate_bps=RATE_BPS, p_loss=0.5), seed=3)
    got, want = [], []
    for i in range(200):
        t = 0.2 * i                                  # previous frame long finished
        for _ in range(3):                           # burst of 3; only the first fits
            d = limited.submit(t, 100)
            if d.action is not Action.DROP_QUEUE_FULL:
                got.append(d.action)
        want.append(reference.submit(t, 100).action)
    assert got == want
    assert Action.DROP in got and Action.FORWARD in got


def test_absent_field_keeps_unbounded_queue() -> None:
    profile = make_profile(rate_bps=RATE_BPS)
    assert profile.queue_limit_bytes == {}
    link = make_link(profile)
    assert link.queue_limit_bytes is None
    assert all(link.submit(0.0, 100).action is Action.FORWARD for _ in range(10_000))


def test_per_direction_mapping() -> None:
    profile = make_profile(rate_bps=RATE_BPS, mtu_bytes=100, queue_limit={"mcu_to_ground": 200})
    up = make_link(profile, direction=Direction.MCU_TO_GROUND)
    down = make_link(profile, direction=Direction.GROUND_TO_MCU)
    assert (up.queue_limit_bytes, down.queue_limit_bytes) == (200, None)
    assert [up.submit(0.0, 100).action for _ in range(3)][-1] is Action.DROP_QUEUE_FULL
    assert all(down.submit(0.0, 100).action is Action.FORWARD for _ in range(3))


@pytest.mark.parametrize("bad", [
    100,                         # below mtu_bytes (256): a legal frame could never be queued
    0,
    4096.5,
    True,
    {"uplink": 4096},            # unknown direction name
    {"ground_to_mcu": -1},
])
def test_invalid_queue_limit_rejected(bad: object) -> None:
    with pytest.raises(ProfileError):
        make_profile(mtu_bytes=256, queue_limit=bad)


def test_bundled_profile_defaults() -> None:
    expected = {"ot_serial": 4096, "nb_iot": 4096, "leo_narrow": 65536, "leo_broad": 65536}
    for name, limit in expected.items():
        p = load_profile(name)
        assert p.queue_limit_for("mcu_to_ground") == p.queue_limit_for("ground_to_mcu") == limit
        assert limit >= p.mtu_bytes


def test_queue_full_end_to_end_logged_and_counted(tmp_path: Path) -> None:
    # 2 kbit/s, 300 B buffer: a burst of 10 x 100 B frames keeps 3 and rejects 7.
    # Each frame occupies the link for 0.4 s, so the burst has 0.4 s to arrive
    # before the first slot frees up (robust on a loaded machine).
    log_path = tmp_path / "frames.csv"
    profile = make_profile(rate_bps=2000, mtu_bytes=100, queue_limit=300)
    with Harness(profile, log=FrameLog(log_path)) as h:
        for i in range(10):
            h.mcu.send(bytes([i]) * 100)
        got = [h.ground.recv(3.0) for _ in range(3)]
        assert h.ground.recv(0.5) is None
    assert got == [bytes([i]) * 100 for i in range(3)]
    rows = list(csv.DictReader(log_path.open()))
    assert [r["action"] for r in rows] == ["forward"] * 3 + ["drop_queue_full"] * 7
    assert all(r["queue_delay_ms"] == "" for r in rows[3:])
    stats = h.summary.directions["mcu_to_ground"]
    assert (stats.forward, stats.drop, stats.drop_queue_full, stats.total) == (3, 0, 7, 10)
