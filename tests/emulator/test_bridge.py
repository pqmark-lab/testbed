"""End-to-end bridge tests over in-process loopback endpoints (real time).

Timing assertions allow generous slack for scheduler jitter on a loaded
machine (WSL2 included); exact timing is covered in test_link.py.
"""

from __future__ import annotations

import csv
import threading
import time
from pathlib import Path

import pytest

from emulator import CSV_COLUMNS, Bridge, FrameLog, LinkProfile, loopback_pair

from .conftest import make_profile

SLACK_S = 0.10


class Harness:
    """A bridge running in a background thread with device-side endpoints."""

    def __init__(self, profile: LinkProfile, *, duration_s: float | None = 5.0,
                 log: FrameLog | None = None, seed: int = 1) -> None:
        bridge_mcu, self.mcu = loopback_pair()
        bridge_gnd, self.ground = loopback_pair()
        self.bridge = Bridge(profile, bridge_mcu, bridge_gnd, seed=seed, log=log, duration_s=duration_s)
        self.summary = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        self.summary = self.bridge.run()

    def __enter__(self) -> "Harness":
        self._thread.start()
        time.sleep(0.05)   # let the reader threads start
        return self

    def __exit__(self, *exc: object) -> None:
        self.bridge.stop()
        self._thread.join(timeout=5)

    def join(self, timeout: float) -> None:
        self._thread.join(timeout=timeout)


def test_forwards_both_directions_and_logs(tmp_path: Path) -> None:
    log_path = tmp_path / "frames.csv"
    with Harness(make_profile(), log=FrameLog(log_path)) as h:
        h.mcu.send(b"to-ground")
        assert h.ground.recv(1.0) == b"to-ground"
        h.ground.send(b"to-mcu")
        assert h.mcu.recv(1.0) == b"to-mcu"
    rows = list(csv.DictReader(log_path.open()))
    assert tuple(rows[0].keys()) == CSV_COLUMNS
    assert [(r["direction"], r["length"], r["action"]) for r in rows] == [
        ("mcu_to_ground", "9", "forward"), ("ground_to_mcu", "6", "forward")]
    assert all(float(r["queue_delay_ms"]) >= 0 for r in rows)


def test_delay_end_to_end() -> None:
    with Harness(make_profile(delay_ms=150)) as h:
        t0 = time.monotonic()
        h.mcu.send(b"ping")
        assert h.ground.recv(2.0) == b"ping"
        elapsed = time.monotonic() - t0
    assert 0.150 <= elapsed < 0.150 + SLACK_S


def test_rate_limiting_end_to_end() -> None:
    # 80 kbit/s = 10 kB/s; 20 x 100 B sent at once takes 0.2 s to drain.
    with Harness(make_profile(rate_bps=80_000)) as h:
        t0 = time.monotonic()
        for i in range(20):
            h.mcu.send(bytes([i]) * 100)
        got = [h.ground.recv(2.0) for _ in range(20)]
        elapsed = time.monotonic() - t0
    assert got == [bytes([i]) * 100 for i in range(20)]   # in order, none lost
    assert 0.2 - 0.01 <= elapsed < 0.2 + SLACK_S


def test_mtu_drop_end_to_end(tmp_path: Path) -> None:
    log_path = tmp_path / "frames.csv"
    with Harness(make_profile(mtu_bytes=64), log=FrameLog(log_path)) as h:
        h.mcu.send(bytes(65))
        h.mcu.send(bytes(64))
        assert h.ground.recv(1.0) == bytes(64)
        assert h.ground.recv(0.2) is None
    rows = list(csv.DictReader(log_path.open()))
    assert [(r["length"], r["action"], r["queue_delay_ms"]) for r in rows][0] == ("65", "oversize", "")
    assert rows[1]["action"] == "forward"
    assert h.summary.directions["mcu_to_ground"].oversize == 1


def test_pass_expiry_closes_link_and_exits() -> None:
    profile = make_profile(delay_ms=20, pass_={"duration_s": 0.4, "breakpoints": [[0, 8_000_000, 0, 0]]})
    h = Harness(profile, duration_s=None)
    t0 = time.monotonic()
    with h:
        h.mcu.send(b"early")
        assert h.ground.recv(1.0) == b"early"
        h.join(timeout=3.0)                 # the bridge must stop on its own
        elapsed = time.monotonic() - t0
        h.mcu.send(b"late")
        assert h.ground.recv(0.2) is None   # nothing is forwarded after the close
    assert h.summary is not None
    assert h.summary.reason == "pass_expired"
    assert 0.4 <= elapsed < 0.4 + 0.05 + 2 * SLACK_S
    assert h.summary.directions["mcu_to_ground"].forward == 1


def test_frames_in_flight_at_close_are_delivered() -> None:
    # 300 ms delay, 200 ms pass: a frame sent at ~0.05 s arrives at ~0.35 s, after the close.
    profile = make_profile(delay_ms=300, pass_={"duration_s": 0.2, "breakpoints": [[0, 8_000_000, 0, 0]]})
    h = Harness(profile, duration_s=None)
    with h:
        h.mcu.send(b"in-flight")
        assert h.ground.recv(1.0) == b"in-flight"
        h.join(timeout=3.0)
    assert h.summary.reason == "pass_expired"


def test_duration_limit_on_continuous_profile() -> None:
    h = Harness(make_profile(), duration_s=0.2)
    with h:
        h.join(timeout=3.0)
    assert h.summary.reason == "duration_limit"


def test_loss_counted_and_logged(tmp_path: Path) -> None:
    log_path = tmp_path / "frames.csv"
    with Harness(make_profile(p_loss=1.0), log=FrameLog(log_path)) as h:
        h.mcu.send(b"gone")
        assert h.ground.recv(0.2) is None
    rows = list(csv.DictReader(log_path.open()))
    assert [r["action"] for r in rows] == ["drop"]
    assert h.summary.directions["mcu_to_ground"].drop == 1


@pytest.mark.parametrize("seed", [3, 4])
def test_seeded_runs_reproduce_loss_pattern(seed: int) -> None:
    def pattern() -> list[bool]:
        got = []
        with Harness(make_profile(p_loss=0.5), seed=seed) as h:
            for i in range(40):
                h.mcu.send(bytes([i]))
            deadline = time.monotonic() + 0.5
            seen = set()
            while time.monotonic() < deadline:
                f = h.ground.recv(0.05)
                if f is not None:
                    seen.add(f[0])
            got = [i in seen for i in range(40)]
        return got
    assert pattern() == pattern()


def test_crc_failed_serial_frames_are_dropped_counted_and_logged(tmp_path: Path) -> None:
    """The serial side checks each SLIP frame's CRC-16 (stage 9): a corrupted
    frame never reaches the link; it is a crc_drop row and a crc_drop count."""
    import os
    import termios
    import tty

    from emulator import SerialEndpoint
    from emulator.slip import encode

    master, slave = os.openpty()
    tty.setraw(slave)
    termios.tcsetattr(slave, termios.TCSANOW, termios.tcgetattr(slave))
    serial_ep = SerialEndpoint(os.ttyname(slave))
    bridge_gnd, ground = loopback_pair()
    log_path = tmp_path / "frames.csv"
    bridge = Bridge(make_profile(), serial_ep, bridge_gnd, seed=1, log=FrameLog(log_path), duration_s=5.0)
    t = threading.Thread(target=lambda: setattr(bridge, "summary", bridge.run()), daemon=True)
    t.start()
    try:
        bad = bytearray(encode(b"corrupted"))
        bad[3] ^= 0x10
        os.write(master, bytes(bad) + encode(b"good"))
        assert ground.recv(2.0) == b"good"
        time.sleep(0.1)
    finally:
        bridge.stop()
        t.join(timeout=5)
        serial_ep.close()
        os.close(master)
        os.close(slave)
    rows = [(r["direction"], r["length"], r["action"]) for r in csv.DictReader(log_path.open())]
    assert ("mcu_to_ground", "11", "crc_drop") in rows and ("mcu_to_ground", "4", "forward") in rows
    assert bridge.summary.directions["mcu_to_ground"].crc_drop == 1
    assert bridge.summary.as_dict()["directions"]["mcu_to_ground"]["crc_drop"] == 1
