"""Trial markers: per-trial pass phase, loss reseeding, flush, the per-trial log (emulator/trials.py)."""

from __future__ import annotations

import csv
import threading
import time
from pathlib import Path

import pytest

from emulator import Bridge, FrameLog, encode_marker, loopback_pair, parse_marker
from emulator.trials import TRIAL_COLUMNS, phase_for

from .conftest import make_profile

PASS = {"duration_s": 100.0, "breakpoints": [{"t_s": 0, "rate_bps": 80_000, "p_loss_good": 0.0, "p_loss_bad": 0.0},
                                             {"t_s": 100, "rate_bps": 8_080_000, "p_loss_good": 0.0,
                                              "p_loss_bad": 0.0}]}


class Run:
    def __init__(self, profile, tmp_path: Path | None = None, **kw) -> None:
        bridge_mcu, self.mcu = loopback_pair()
        bridge_gnd, self.ground = loopback_pair()
        self.log = FrameLog(tmp_path / "link.csv") if tmp_path is not None else None
        self.bridge = Bridge(profile, bridge_mcu, bridge_gnd, seed=7, log=self.log, **kw)
        self.summary = None
        self.t = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        self.summary = self.bridge.run()

    def __enter__(self) -> "Run":
        self.t.start()
        time.sleep(0.05)
        return self

    def __exit__(self, *exc: object) -> None:
        self.bridge.stop()
        self.t.join(timeout=5)

    def received(self, n: int, timeout: float = 0.3) -> list[bytes]:
        out = []
        while (f := self.ground.recv(timeout)) is not None and len(out) < n:
            out.append(f)
        return out

    def raw_trials(self) -> list[dict[str, str]]:
        return list(csv.DictReader(self.bridge.trials_log_path.open()))

    def trials(self) -> list[dict[str, str]]:
        """The last row of each trial (its start row comes first)."""
        return list({r["trial"]: r for r in self.raw_trials()}.values())


def test_marker_round_trip_and_dtls_records_are_not_markers() -> None:
    m = parse_marker(encode_marker("T", 5, 2))
    assert (m.kind, m.trial, m.rx_crc_dropped) == ("T", 5, 2)
    assert parse_marker(bytes([0x16, 0xFE, 0xFD]) + bytes(11)) is None  # a DTLSPlaintext header
    assert parse_marker(encode_marker("T", 1)[:-1]) is None


def test_restart_starts_each_trial_at_phase_zero_and_markers_are_not_forwarded(tmp_path: Path) -> None:
    with Run(make_profile(pass_=PASS), tmp_path) as r:
        time.sleep(0.3)
        r.mcu.send(encode_marker("T", 0))
        r.mcu.send(b"a")
        time.sleep(0.2)
        r.mcu.send(encode_marker("T", 1))
        r.mcu.send(b"b")
        r.mcu.send(encode_marker("E", 2))
        assert r.received(5) == [b"a", b"b"]
    rows = r.trials()
    assert list(rows[0].keys()) == list(TRIAL_COLUMNS)
    assert [(x["trial"], x["pass_phase_s"], x["rate_bps"], x["mode"], x["loss_seed"]) for x in rows] == [
        ("0", "0.000", "80000.0", "restart", "7:0"), ("1", "0.000", "80000.0", "restart", "7:1")]
    assert [x["end"] for x in rows] == ["next_trial", "end_marker"]
    assert [x["up_forward"] for x in rows] == ["1", "1"]
    actions = [row["action"] for row in csv.DictReader((tmp_path / "link.csv").open())]
    assert actions == ["trial_start", "forward", "trial_start", "forward", "trial_end"]
    assert r.summary.trials == 2 and r.summary.trial_phase == "restart"


def test_fixed_and_seeded_phases(tmp_path: Path) -> None:
    with Run(make_profile(pass_=PASS), tmp_path, trial_phase=25) as r:
        r.mcu.send(encode_marker("T", 0))
        time.sleep(0.1)
    assert r.trials()[0]["pass_phase_s"] == "25.000" and r.trials()[0]["rate_bps"] == "2080000.0"
    seeded = phase_for("seeded", 7, 3, 100.0)
    assert seeded == phase_for("seeded", 7, 3, 100.0) != phase_for("seeded", 7, 4, 100.0)
    assert 0.0 <= seeded < 100.0
    with Run(make_profile(pass_=PASS), tmp_path, trial_phase="seeded") as r:
        r.mcu.send(encode_marker("T", 3))
        time.sleep(0.1)
    assert float(r.trials()[0]["pass_phase_s"]) == pytest.approx(seeded, abs=1e-3)


def test_profile_can_choose_continuous_and_then_nothing_resets(tmp_path: Path) -> None:
    prof = make_profile(pass_={**PASS, "duration_s": 0.6})
    object.__setattr__(prof, "trial_phase", "continuous")
    with Run(prof, tmp_path) as r:
        time.sleep(0.3)
        r.mcu.send(encode_marker("T", 0))
        time.sleep(0.1)
        r.t.join(timeout=2)  # the pass ends the run, as before stage 9
        assert not r.t.is_alive()
    row = r.trials()[0]
    assert row["mode"] == "continuous" and float(row["pass_phase_s"]) > 0.2 and row["loss_seed"] == "7"
    assert r.summary.reason == "pass_expired"


def test_after_a_marker_a_pass_end_closes_the_link_not_the_run(tmp_path: Path) -> None:
    with Run(make_profile(pass_={**PASS, "duration_s": 0.3}), tmp_path) as r:
        r.mcu.send(encode_marker("T", 0))
        time.sleep(0.5)
        r.mcu.send(b"late")  # this trial's pass is over
        time.sleep(0.05)
        assert r.t.is_alive()
        r.mcu.send(encode_marker("T", 1))
        r.mcu.send(b"fresh")
        assert r.received(2) == [b"fresh"]
    rows = r.trials()
    assert (rows[0]["up_drop"], rows[1]["up_forward"]) == ("1", "1")


def lossy_pattern(pre_frames: int) -> list[bytes]:
    """Frames of trial 3 that get through, after `pre_frames` frames in trial 0."""
    with Run(make_profile(p_loss=0.5)) as r:
        if pre_frames:
            r.mcu.send(encode_marker("T", 0))
            for i in range(pre_frames):
                r.mcu.send(b"pre%d" % i)
            r.received(pre_frames)
        r.mcu.send(encode_marker("T", 3))
        for i in range(30):
            r.mcu.send(b"t3-%02d" % i)
        return r.received(30)


def test_trial_k_sees_the_same_losses_whatever_came_before() -> None:
    a, b = lossy_pattern(0), lossy_pattern(7)
    assert a == b and 0 < len(a) < 30


def test_frames_in_flight_at_a_marker_are_flushed(tmp_path: Path) -> None:
    with Run(make_profile(delay_ms=400.0), tmp_path) as r:
        r.mcu.send(encode_marker("T", 0))
        r.mcu.send(b"stale")
        time.sleep(0.05)
        r.mcu.send(encode_marker("T", 1))
        assert r.received(1, timeout=0.6) == []
    rows = r.trials()
    assert rows[0]["flushed"] == "1"
    assert r.summary.directions["mcu_to_ground"].flushed == 1
    assert ("mcu_to_ground", "5", "flushed") in [(x["direction"], x["length"], x["action"])
                                                 for x in csv.DictReader((tmp_path / "link.csv").open())]


def test_client_crc_count_in_markers_gives_crc_drop_down(tmp_path: Path) -> None:
    with Run(make_profile(), tmp_path) as r:
        r.mcu.send(encode_marker("T", 0, 0))
        r.mcu.send(encode_marker("T", 1, 2))
        r.mcu.send(encode_marker("E", 2, 3))
        time.sleep(0.1)
    assert [x["crc_drop_down"] for x in r.trials()] == ["2", "1"]


def test_a_trial_row_is_written_at_its_start_so_a_killed_run_keeps_it(tmp_path):
    with Run(make_profile(pass_=PASS), tmp_path) as r:
        r.mcu.send(encode_marker("T", 0))
        time.sleep(0.1)
        raw = r.raw_trials()  # still running: only the start row exists
        assert [(x["trial"], x["end"], x["loss_seed"], x["up_frames"]) for x in raw] == [("0", "open", "7:0", "")]
    assert [x["end"] for x in r.raw_trials()] == ["open", "bridge_stop"]
