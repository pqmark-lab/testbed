import pytest

from orchestrator import leo_broad_validation as v


@pytest.mark.report_freshness
def test_report_tables_are_up_to_date():
    assert v.main(["--check"]) == 0


def test_the_emulator_realises_leo_broads_loss_rates():
    from emulator import load_profile
    p = load_profile("leo_broad")
    k, n = v.persistent_loss(p, n=50_000)
    lo, hi = v.ci95(k, n)
    assert lo <= 1.0 <= hi  # the profile's 1 % (Kwon & Yoon's persistent PER)
    k, n, _ = v.burst_loss(p, seeds=500)
    lo, hi = v.ci95(k, n)
    assert lo <= 30.0 <= hi  # the 50 ms rain-fade burst at 30 %


def test_the_figure_is_reproducible_and_carries_no_date(tmp_path):
    a = v.figure(tmp_path / "a")
    b = v.figure(tmp_path / "b")
    svg_a, svg_b = (x for x in (a[0], b[0]))
    assert svg_a.read_bytes() == svg_b.read_bytes()  # same input, same bytes: the committed SVG can be checked
    assert "<dc:date>" not in svg_a.read_text()
