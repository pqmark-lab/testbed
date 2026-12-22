"""orchestrator.e2_final_report: docs/e2_report.md's tables stay in step with the final E2 summary."""

from __future__ import annotations

import pytest

from orchestrator import e2_final_report


@pytest.mark.report_freshness
def test_e2_report_tables_are_up_to_date() -> None:
    assert e2_final_report.main(["--check"]) == 0
