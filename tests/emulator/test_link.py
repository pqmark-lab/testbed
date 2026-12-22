"""LinkDirection in virtual time: rate limiting, delay, MTU, loss occupancy, pass expiry."""

from __future__ import annotations

import pytest

from emulator import Action

from .conftest import make_link, make_profile


def test_rate_limiting_queues_back_to_back_frames() -> None:
    # 8000 bit/s = 1000 B/s: a 100 B frame occupies the link for 0.1 s.
    link = make_link(make_profile(rate_bps=8000))
    decisions = [link.submit(0.0, 100) for _ in range(10)]
    for i, d in enumerate(decisions):
        assert d.action is Action.FORWARD
        assert d.queue_delay_s == pytest.approx(0.1 * i)
        assert d.deliver_at == pytest.approx(0.1 * (i + 1))


def test_rate_limiting_no_queue_when_link_idle() -> None:
    link = make_link(make_profile(rate_bps=8000))
    for i in range(5):
        d = link.submit(1.0 * i, 100)  # 0.1 s of work every 1 s
        assert d.queue_delay_s == 0.0
        assert d.deliver_at == pytest.approx(1.0 * i + 0.1)


def test_rate_limiting_partial_overlap() -> None:
    link = make_link(make_profile(rate_bps=8000))
    link.submit(0.0, 100)            # link busy until 0.10
    d = link.submit(0.04, 50)        # waits 0.06, sends for 0.05
    assert d.queue_delay_s == pytest.approx(0.06)
    assert d.deliver_at == pytest.approx(0.15)


def test_delay_added_after_transmission() -> None:
    link = make_link(make_profile(rate_bps=8000, delay_ms=50))
    d = link.submit(2.0, 100)
    assert d.deliver_at == pytest.approx(2.0 + 0.1 + 0.05)
    assert d.queue_delay_s == 0.0


def test_delay_does_not_occupy_the_link() -> None:
    # Propagation delay is pipelined: the next frame starts when transmission ends.
    link = make_link(make_profile(rate_bps=8000, delay_ms=500))
    first, second = link.submit(0.0, 100), link.submit(0.0, 100)
    assert second.deliver_at - first.deliver_at == pytest.approx(0.1)


def test_mtu_oversize_dropped_without_occupying_link() -> None:
    link = make_link(make_profile(rate_bps=8000, mtu_bytes=256))
    big = link.submit(0.0, 257)
    assert big.action is Action.OVERSIZE
    assert big.queue_delay_s is None and big.deliver_at is None
    ok = link.submit(0.0, 256)
    assert ok.action is Action.FORWARD
    assert ok.queue_delay_s == 0.0          # the oversize frame did not queue ahead of it


def test_lost_frames_still_occupy_the_link() -> None:
    link = make_link(make_profile(rate_bps=8000, p_loss=1.0))
    d = link.submit(0.0, 100)
    assert d.action is Action.DROP and d.deliver_at is None
    assert link.link_free_at == pytest.approx(0.1)


def test_pass_expiry_drops_frames_that_cannot_finish() -> None:
    link = make_link(make_profile(rate_bps=8000), close_at=0.25)
    actions = [link.submit(0.0, 100).action for _ in range(3)]  # ends at 0.1, 0.2, 0.3
    assert actions == [Action.FORWARD, Action.FORWARD, Action.DROP]


def test_pass_schedule_rate_taken_at_transmission_start() -> None:
    profile = make_profile(pass_={"duration_s": 10, "breakpoints": [
        [0, 8000, 0.0, 0.0], [5, 8000, 0.0, 0.0], [5, 16000, 0.0, 0.0], [10, 16000, 0.0, 0.0]]})
    link = make_link(profile)
    assert link.submit(1.0, 100).deliver_at == pytest.approx(1.1)   # 1000 B/s
    assert link.submit(6.0, 100).deliver_at == pytest.approx(6.05)  # 2000 B/s after the step


def test_close_drops_are_distinguished_from_channel_loss() -> None:
    link = make_link(make_profile(rate_bps=8000, p_loss=1.0), close_at=0.15)
    lost, closed = link.submit(0.0, 100), link.submit(0.0, 100)
    assert (lost.action, lost.closed) == (Action.DROP, False)
    assert (closed.action, closed.closed) == (Action.DROP, True)
