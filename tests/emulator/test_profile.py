"""Profile parsing, validation, interpolation and the bundled profiles."""

from __future__ import annotations

import pytest

from emulator import ProfileError, bundled_profiles, load_profile

from tests import needs

from .conftest import make_profile


def test_bundled_profiles_present_and_valid() -> None:
    expected = ["ccsds_tctm_broad", "ccsds_tctm_narrow", "ccsds_tctm_narrow_bd", "ccsds_tctm_narrow_t1_3",
                "ideal", "leo_broad", "leo_narrow", "nb_iot", "ot_serial"]
    if not needs.development_repo():  # the public tree carries the launch profiles only (EXPORT_CHANGES.md)
        expected = [p for p in expected if not p.startswith("ccsds_")]
    assert bundled_profiles() == expected
    for name in bundled_profiles():
        p = load_profile(name)
        assert p.name == name
        assert len(p.source_sha256) == 64


def test_continuous_profiles_match_spec() -> None:
    nb, ot = load_profile("nb_iot"), load_profile("ot_serial")
    assert not nb.is_pass and not ot.is_pass
    assert (nb.rate_bps, nb.delay_ms, nb.loss.stationary_loss()) == (20_000, 200, pytest.approx(0.05))
    assert (ot.rate_bps, ot.delay_ms, ot.loss.stationary_loss()) == (9600, 50, pytest.approx(0.02))


def test_ideal_profile_is_lossless_and_fast() -> None:
    p = load_profile("ideal")
    assert not p.is_pass and p.delay_ms == 0 and p.mtu_bytes == 1500
    assert p.loss.stationary_loss() == 0 and p.rate_bps >= 1e9
    assert p.queue_limit_for("mcu_to_ground") is None


def test_leo_narrow_matches_spec() -> None:
    p = load_profile("leo_narrow")
    assert p.pass_duration_s == 480
    for t, rate, delay, loss in [(0, 2400, 8.0, 0.08), (240, 9600, 3.0, 0.02), (480, 2400, 8.0, 0.08)]:
        s = p.state_at(t)
        assert s.rate_bytes_per_s * 8 == pytest.approx(rate)
        assert s.delay_s * 1000 == pytest.approx(delay)
        assert p.loss.stationary_loss(s.p_loss_good, s.p_loss_bad) == pytest.approx(loss, abs=5e-4)
    rates = [p.state_at(t).rate_bytes_per_s for t in range(0, 481, 10)]
    peak = rates.index(max(rates))
    assert rates[: peak + 1] == sorted(rates[: peak + 1])       # rising ...
    assert rates[peak:] == sorted(rates[peak:], reverse=True)   # ... then falling
    assert p.loss.p_good_to_bad > 0                             # bursty, not Bernoulli


def test_leo_broad_burst_window() -> None:
    p = load_profile("leo_broad")
    assert p.state_at(0).rate_bytes_per_s * 8 == pytest.approx(100_000)
    assert p.state_at(240).rate_bytes_per_s * 8 == pytest.approx(1_000_000)
    assert p.state_at(239.999).p_loss_good == pytest.approx(0.01, abs=1e-4)
    assert p.state_at(240.0).p_loss_good == pytest.approx(0.30)
    assert p.state_at(240.025).p_loss_good == pytest.approx(0.30)
    assert p.state_at(240.050).p_loss_good == pytest.approx(0.01)
    assert p.state_at(300).p_loss_good == pytest.approx(0.01)


def test_interpolation_and_clamping() -> None:
    p = make_profile(pass_={"duration_s": 10, "breakpoints": [
        {"t_s": 2, "rate_bps": 1000, "p_loss_good": 0.0, "p_loss_bad": 0.2},
        {"t_s": 6, "rate_bps": 3000, "p_loss_good": 0.4, "p_loss_bad": 0.2}]})
    assert p.state_at(0).rate_bytes_per_s * 8 == pytest.approx(1000)     # held before first
    assert p.state_at(4).rate_bytes_per_s * 8 == pytest.approx(2000)     # midpoint
    assert p.state_at(4).p_loss_good == pytest.approx(0.2)
    assert p.state_at(9).rate_bytes_per_s * 8 == pytest.approx(3000)     # held after last
    assert p.state_at(4).delay_s == 0.0                                  # top-level delay_ms


@pytest.mark.parametrize("bad", [
    {"rate_bps": 0},
    {"mtu_bytes": 0},
    {"delay_ms": -1},
    {"p_loss": 1.5},
    {"ge": {"p_good_to_bad": 0.0, "p_bad_to_good": 0.0, "p_loss_good": 0.0, "p_loss_bad": 0.0}},
    {"pass_": {"duration_s": 10, "breakpoints": []}},
    {"pass_": {"duration_s": 10, "breakpoints": [[5, 1000, 0, 0], [1, 1000, 0, 0]]}},
    {"pass_": {"duration_s": 10, "breakpoints": [[0, 1000, 0]]}},
])
def test_invalid_profiles_rejected(bad: dict) -> None:
    with pytest.raises(ProfileError):
        make_profile(**bad)


def test_missing_profile_file() -> None:
    with pytest.raises(ProfileError):
        load_profile("no_such_profile")


def test_drop_frames_injects_exact_losses() -> None:
    from emulator.link import Action, Direction, LinkDirection
    from emulator.loss import GilbertElliott
    import numpy as np
    p = load_profile("ideal")
    from emulator.profile import profile_from_dict
    import yaml
    raw = yaml.safe_load((__import__("emulator").profile.PROFILES_DIR / "ideal.yaml").read_text())
    raw["drop_frames"] = {"ground_to_mcu": [2, 4]}
    q = profile_from_dict(raw)
    down = LinkDirection(q, GilbertElliott(q.loss, np.random.default_rng(1)), direction=Direction.GROUND_TO_MCU)
    up = LinkDirection(q, GilbertElliott(q.loss, np.random.default_rng(1)), direction=Direction.MCU_TO_GROUND)
    assert [down.submit(i, 10).action for i in range(5)] == [Action.FORWARD, Action.DROP, Action.FORWARD,
                                                              Action.DROP, Action.FORWARD]
    assert all(up.submit(i, 10).action == Action.FORWARD for i in range(5))
    assert p.drop_frames == {}
    raw["drop_frames"] = {"sideways": [1]}
    with pytest.raises(ProfileError, match="unknown direction"):
        profile_from_dict(raw)
    raw["drop_frames"] = {"ground_to_mcu": [0]}
    with pytest.raises(ProfileError, match=">= 1"):
        profile_from_dict(raw)


def test_rto_collapse_rule_uses_the_slowest_rate() -> None:
    from emulator.cli import main
    from emulator.profile import rto_collapse
    leo, broad, nb = load_profile("leo_narrow"), load_profile("leo_broad"), load_profile("nb_iot")
    assert leo.min_rate_bps == 2400 and leo.frame_time_ms() == pytest.approx(853.33, abs=0.01)
    assert "RTO/2 = 500 ms" in rto_collapse(leo, 1000)
    assert rto_collapse(leo, 5000) is None and rto_collapse(broad, 1000) is None
    assert rto_collapse(nb, 1000, mtu_bytes=1280) is not None and rto_collapse(nb, 1000, mtu_bytes=1200) is None
    assert main(["--profile", "leo_narrow", "--seed", "1", "--rto-ms", "1000", "--check"]) == 2
    assert main(["--profile", "leo_narrow", "--seed", "1", "--rto-ms", "1000", "--check",
                 "--allow-rto-collapse"]) == 0


def test_the_flight_rule_reports_but_does_not_refuse(capsys) -> None:
    from emulator.cli import main
    from emulator.profile import flight_collapse
    leo = load_profile("leo_narrow")
    assert "1576 B flight takes 5253 ms" in flight_collapse(leo, 5000, 1576)  # cell b's CH2 at MTU 256
    assert flight_collapse(leo, 30000, 8965) is None and flight_collapse(leo, 29000, 8965) is not None
    assert main(["--profile", "leo_narrow", "--seed", "1", "--rto-ms", "5000", "--mtu", "256", "--check",
                 "--flight", "client:5000:1576", "--flight", "server:30000:8965"]) == 0
    out = capsys.readouterr().out
    assert "flight_collapse_client" in out and "flight_collapse_server" not in out
    assert main(["--profile", "leo_narrow", "--seed", "1", "--rto-ms", "5000", "--check"]) == 0
