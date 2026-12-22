"""--passes 2 (E4 resume, 2026-11-03): a second pass per trial after a collapsed gap (emulator/bridge.py, link.py)."""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import pytest

from emulator import encode_marker
from emulator.cli import main
from emulator.link import Action, Direction, LinkDirection
from emulator.loss import GilbertElliott, direction_rngs
from emulator.trials import PASS2_COLUMNS, TRIAL_COLUMNS

from .conftest import make_profile
from .test_trials import PASS, Run

ROOT = Path(__file__).resolve().parents[2]


def _ld(prof, second=None, close=10.0):
    ld = LinkDirection(prof, GilbertElliott(prof.loss, direction_rngs(1)[0]), direction=Direction.MCU_TO_GROUND)
    ld.restart(GilbertElliott(prof.loss, direction_rngs(1, trial=0)[0]), close, second)
    return ld


def test_the_gap_drops_everything_and_pass_two_runs_its_schedule_from_phase_zero() -> None:
    prof = make_profile(pass_={**PASS, "duration_s": 10.0})
    ld = _ld(prof, (15.0, 25.0, GilbertElliott(prof.loss, direction_rngs(1, trial=0, pass_index=2)[0])))
    assert ld.submit(9.0, 100, t0=0.0).action is Action.FORWARD  # pass 1
    gap = ld.submit(12.0, 100, t0=0.0)
    assert (gap.action, gap.closed) == (Action.DROP, True)
    assert ld.link_free_at < 12.0  # a frame sent into the gap does not occupy the link
    d = ld.submit(15.5, 100, t0=0.0)  # pass 2, 0.5 s in: the rate at phase 0.5, not 15.5
    assert d.action is Action.FORWARD
    assert d.deliver_at == pytest.approx(15.5 + 100 / prof.state_at(0.5).rate_bytes_per_s + prof.state_at(0.5).delay_s)
    late = ld.submit(26.0, 100, t0=0.0)
    assert (late.action, late.closed) == (Action.DROP, True)


def test_one_pass_is_unchanged_by_the_option() -> None:
    prof = make_profile(pass_={**PASS, "duration_s": 10.0}, p_loss=0.3)
    a, b = _ld(prof), _ld(prof, None)
    seq = [(0.01 * k, 50 + k % 7) for k in range(1500)]
    assert [a.submit(t, n).action for t, n in seq] == [b.submit(t, n).action for t, n in seq]


def test_pass_two_draws_its_own_recorded_loss_seed() -> None:
    one = direction_rngs(7, trial=3)[0].random(5).tolist()
    assert direction_rngs(7, trial=3, pass_index=1)[0].random(5).tolist() == one
    assert direction_rngs(7, trial=3, pass_index=2)[0].random(5).tolist() != one
    assert direction_rngs(7, trial=3, pass_index=2)[0].random(5).tolist() == \
        direction_rngs(7, trial=3, pass_index=2)[0].random(5).tolist()


def test_a_trial_resumes_in_its_second_pass_and_the_schedule_is_logged(tmp_path: Path) -> None:
    prof = make_profile(pass_={**PASS, "duration_s": 0.4})
    with Run(prof, tmp_path, passes=2, pass_gap_s=0.4) as r:
        t0 = time.monotonic()
        r.mcu.send(encode_marker("T", 0))
        r.mcu.send(b"pass1")
        time.sleep(max(0.0, t0 + 0.6 - time.monotonic()))  # in the gap (0.4 .. 0.8 s after the marker)
        r.mcu.send(b"gap")
        time.sleep(max(0.0, t0 + 1.0 - time.monotonic()))  # pass 2
        r.mcu.send(b"pass2")
        assert r.received(3) == [b"pass1", b"pass2"]
    rows = r.raw_trials()
    assert list(rows[0]) == list(TRIAL_COLUMNS + PASS2_COLUMNS)
    end = rows[-1]
    assert (end["passes"], end["pass_gap_s"], end["pass2_loss_seed"]) == ("2", "0.4", "7:0:2")
    t1, t2, t3 = (float(end[k]) for k in ("pass1_close_t_s", "pass2_t_s", "pass2_close_t_s"))
    assert t2 - t1 == pytest.approx(0.4) and t3 - t2 == pytest.approx(0.4)
    assert (end["up_forward"], end["up_drop"]) == ("2", "1")
    frames = [x for x in csv.DictReader((tmp_path / "link.csv").open()) if x["action"] in ("forward", "drop")]
    assert [float(x["timestamp"]) >= t2 for x in frames] == [False, False, True]  # pass of each frame, from t2


def test_one_pass_runs_keep_their_trial_log_header(tmp_path: Path) -> None:
    with Run(make_profile(pass_=PASS), tmp_path) as r:
        r.mcu.send(encode_marker("T", 0))
        time.sleep(0.05)
    assert list(r.raw_trials()[0]) == list(TRIAL_COLUMNS)


@pytest.mark.parametrize("argv", [["--passes", "2"], ["--pass-gap-s", "5"],
                                  ["--passes", "2", "--pass-gap-s", "5", "--trial-phase", "continuous"]])
def test_the_options_are_refused_unless_complete(argv: list[str]) -> None:
    assert main(["--profile", str(ROOT / "emulator/profiles/leo_narrow.yaml"), "--seed", "1", "--check", *argv]) == 2


def test_the_meta_records_two_passes_and_only_then(tmp_path: Path) -> None:
    prof = ROOT / "emulator/profiles/leo_narrow.yaml"
    for extra, want in (([], None), (["--passes", "2", "--pass-gap-s", "5"], 5.0)):
        log = tmp_path / f"l{len(extra)}.csv"
        assert main(["--profile", str(prof), "--seed", "1", "--loop", "--duration", "0.3", "--log", str(log), *extra]) == 0
        meta = json.loads(log.with_name(log.name + ".meta.json").read_text())
        assert meta.get("pass_gap_s") == want and ("passes" in meta) == (want is not None)
