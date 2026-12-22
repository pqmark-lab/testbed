"""Paper 1, W9 (the decision of 2026-12-02 20:25 ET): what triggers the Finished copies at window 3, from the frame logs
of the dedicated run's rate-limit-off window-3 runs; the committed files are what the tool gives, and run 0006 is split
into its 87 completed and 13 failed trials."""

import csv

import pytest

from orchestrator import paper1_finished_cause as p


@pytest.mark.report_freshness
def test_the_files_are_up_to_date() -> None:
    assert p.main(["--check"]) == 0


def test_run_0006_splits_into_its_completed_and_failed_trials() -> None:
    with p.OUT_CSV.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["run_id"].startswith("paper1_run-85230a6-0006")]
    assert sum(r["result"] == "ok" for r in rows) == 87 and sum(r["result"] != "ok" for r in rows) == 13
    md = p.OUT_MD.read_text()
    assert "`paper1_run-85230a6-0006`, failed | 13 |" in md and "by timing, because the record numbers" in md


def test_the_rate_limit_on_runs_are_rows_and_0005_splits() -> None:
    md = p.OUT_MD.read_text()
    assert "`paper1_run-85230a6-0005`, rate limit on, ok | 29 |" in md
    assert "`paper1_run-85230a6-0005`, rate limit on, failed | 1 |" in md
    assert "`paper1_run-85230a6-0007`, rate limit on, ok | 100 |" in md
    assert "per trial: median (max)" in md
