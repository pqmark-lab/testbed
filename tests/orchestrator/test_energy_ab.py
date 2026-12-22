"""orchestrator.energy_ab: the A/B table (2026-11-09) stays in step with its raw runs."""

from __future__ import annotations

import pytest

from orchestrator import energy_ab
from tests import needs


@pytest.mark.report_freshness
def test_energy_ab_table_is_up_to_date() -> None:
    assert energy_ab.main(["--check"]) == 0


def test_the_ab_covers_four_sets_at_two_clocks_paired() -> None:
    r = energy_ab.runs()
    needs.present(len(r) > 0, "the UART energy A/B runs")
    assert len(r) == 8 and all(set(u) == {"vcp", "ftdi"} for u in r.values())
