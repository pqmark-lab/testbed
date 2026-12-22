"""orchestrator/e2_pair.py: exact sign test and the seed check."""

from __future__ import annotations

import statistics

import pytest

from orchestrator import e2_pair


def _t(hs: float, seed: str = "1") -> dict:
    return {"result": "ok", "seed": (seed, "1", "1:0"), "handshake_s": hs, "finished_up": hs, "ack_down": hs}


def test_sign_test_is_exact_and_two_sided():
    assert e2_pair.sign_p(1, 26) == pytest.approx(2 * 27 / 2 ** 26)
    assert e2_pair.sign_p(3, 6) == 1.0 and e2_pair.sign_p(0, 0) == 1.0


def test_pairs_with_different_seeds_are_refused_not_skipped():
    with pytest.raises(SystemExit, match="differ in seed"):
        e2_pair.compare({0: _t(10)}, {0: _t(9, seed="2")}, 10, 1)


def test_paired_rows_count_where_b_is_lower():
    a = {k: _t(10 + k) for k in range(5)}
    b = {k: _t(9 + k) for k in range(5)}
    both, rows = e2_pair.compare(a, b, 50, 1)
    assert both == list(range(5)) and rows[0]["lower"] == 5 and rows[0]["median_diff"] == -1


def test_mcnemar_counts_the_discordant_pairs_and_is_exact():
    """Paper 1, item A5: completion paired by trial; the exact McNemar p is the sign test on the discordant pairs."""
    a = {t: _t(10) for t in range(10)}
    b = {t: _t(9) for t in range(10)}
    for t in (0, 1, 2, 3):
        a[t]["result"] = "hs_fail"            # A failed, B completed: 4 discordant one way
    b[9]["result"] = "app_timeout"            # B failed, A completed: 1 the other way
    c = e2_pair.completion(a, b)
    assert (c["pairs"], c["both"], c["a_only"], c["b_only"], c["neither"]) == (10, 5, 1, 4, 0)
    assert c["mcnemar_p"] == e2_pair.sign_p(1, 5) == 0.375
    assert e2_pair.mcnemar_p(0, 0) == 1.0


def test_completion_refuses_pairs_with_different_seeds():
    with pytest.raises(SystemExit):
        e2_pair.completion({0: _t(10)}, {0: _t(9, seed="2")})


def test_bootstrap_interval_brackets_the_median_and_is_seeded():
    ratios = [0.30 + 0.01 * i for i in range(30)]
    lo, hi = e2_pair.bootstrap_ci(ratios, 2000, 1)
    assert lo <= statistics.median(ratios) <= hi
    assert (lo, hi) == e2_pair.bootstrap_ci(ratios, 2000, 1)
    assert e2_pair.bootstrap_ci([0.5] * 10, 500, 3) == (0.5, 0.5)


def test_completion_names_its_measure_and_an_app_timeout_completes_the_handshake():
    """2026-11-16, the paper-1 run: an app_timeout trial completed its handshake (hs_result ok), not its session."""
    a = {t: {**_t(10), "hs_result": "ok"} for t in range(4)}
    b = {t: {**_t(9), "hs_result": "ok"} for t in range(4)}
    b[0]["result"] = "app_timeout"                                   # handshake ok, session not
    b[1]["result"] = b[1]["hs_result"] = "hs_fail"                   # neither
    s, h = e2_pair.completion(a, b, "session"), e2_pair.completion(a, b, "handshake")
    assert (s["measure"], s["both"], s["a_only"]) == ("session", 2, 2)
    assert (h["measure"], h["both"], h["a_only"]) == ("handshake", 3, 1)
    with pytest.raises(ValueError):
        e2_pair.completion(a, b, "trial")
