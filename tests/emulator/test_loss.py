"""Gilbert-Elliott statistics and reproducibility."""

from __future__ import annotations

import numpy as np
import pytest

from emulator import GilbertElliott, GilbertElliottParams, direction_rngs

N_FRAMES = 100_000
SEED = 1


def simulate(params: GilbertElliottParams, seed: int, n: int = N_FRAMES) -> tuple[np.ndarray, np.ndarray]:
    """Return (lost, state_was_bad) arrays for ``n`` frames."""
    ge = GilbertElliott(params, np.random.default_rng(seed))
    lost = np.empty(n, dtype=bool)
    bad = np.empty(n, dtype=bool)
    for i in range(n):
        bad[i] = ge.bad
        lost[i] = ge.step()
    return lost, bad


def mean_run_length(flags: np.ndarray) -> float:
    """Mean length of consecutive True runs."""
    edges = np.diff(np.concatenate(([0], flags.astype(np.int8), [0])))
    starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    return float(np.mean(ends - starts))


def test_gilbert_elliott_within_1_percent_over_100k_frames() -> None:
    # Fast-mixing channel: over 100k frames the estimator's relative spread is
    # ~0.35 %, so 1 % is a meaningful bound (about 3 sigma).
    params = GilbertElliottParams(p_good_to_bad=0.3, p_bad_to_good=0.4, p_loss_good=0.1, p_loss_bad=0.6)
    lost, bad = simulate(params, SEED)
    assert lost.mean() == pytest.approx(params.stationary_loss(), rel=0.01)
    assert bad.mean() == pytest.approx(params.stationary_bad, rel=0.01)
    # Per-state loss is Bernoulli given the state; a 1 % bound would be below one
    # standard error here (~57k good frames at p = 0.1), so use 4 binomial SEs.
    for mask, p in ((bad, params.p_loss_bad), (~bad, params.p_loss_good)):
        se = np.sqrt(p * (1 - p) / mask.sum())
        assert lost[mask].mean() == pytest.approx(p, abs=4 * se)


def test_gilbert_elliott_bursty_leo_narrow_parameters() -> None:
    # leo_narrow at the horizon: long good runs, 5-frame bad bursts. Bursts make
    # the 100k-frame estimate noisy (relative spread ~1.8 % across seeds), so
    # this uses 5 %, and checks the burst structure too.
    params = GilbertElliottParams(p_good_to_bad=0.02, p_bad_to_good=0.2, p_loss_good=0.038, p_loss_bad=0.5)
    lost, bad = simulate(params, SEED)
    assert params.stationary_loss() == pytest.approx(0.08, abs=1e-4)
    assert lost.mean() == pytest.approx(params.stationary_loss(), rel=0.05)
    assert bad.mean() == pytest.approx(params.stationary_bad, rel=0.05)
    assert mean_run_length(bad) == pytest.approx(1 / params.p_bad_to_good, rel=0.05)
    assert mean_run_length(~bad) == pytest.approx(1 / params.p_good_to_bad, rel=0.05)


def test_same_seed_same_sequence_different_seed_differs() -> None:
    params = GilbertElliottParams(0.3, 0.4, 0.1, 0.6)
    a, _ = simulate(params, 7, 2000)
    b, _ = simulate(params, 7, 2000)
    c, _ = simulate(params, 8, 2000)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_direction_streams_are_independent_and_reproducible() -> None:
    up1, down1 = direction_rngs(42)
    up2, _ = direction_rngs(42)
    x, y = up1.random(1000), down1.random(1000)
    assert np.array_equal(x, up2.random(1000))
    assert abs(np.corrcoef(x, y)[0, 1]) < 0.1


def test_bernoulli_degenerate_case_never_enters_bad_state() -> None:
    params = GilbertElliottParams(0.0, 1.0, 0.05, 0.05)
    lost, bad = simulate(params, SEED, 20_000)
    assert not bad.any()
    assert lost.mean() == pytest.approx(0.05, abs=0.005)
