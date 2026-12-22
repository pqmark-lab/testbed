"""Paper 1, P-2 (the decision of 2026-12-02 03:35Z): the share of fragment-triggered Finished copies whose fragment was
sent before the client's first Finished, on the dedicated run's six rate-limit-off runs, with October's definition
(orchestrator/e2_fragment_age.py defaults: window 1.5 s, burst gap 0.5 s); the committed files are what the tool gives."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
D = "data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-"
RUNS = ("0000", "0001", "0004", "0006", "0016", "0017")
# the paper's "6,071 of 6,153": the window-255 runs together (scripts/regen_reports.sh, the same argument)
TOTAL = "paper1_run-85230a6-0016 + 0017=paper1_run-85230a6-0016,paper1_run-85230a6-0017"


@pytest.mark.report_freshness
def test_the_committed_fragment_age_files_are_the_tools(tmp_path: Path) -> None:
    args = [a for n in RUNS for a in ("--run", str(ROOT / f"{D}{n}-s00"))]
    subprocess.run([sys.executable, "-m", "orchestrator.e2_fragment_age", *args, "--out-dir", str(tmp_path),
                    "--name", "paper1_fragment_age", "--total", TOTAL], cwd=ROOT, check=True, capture_output=True)
    for ext in ("csv", "md"):
        assert (tmp_path / f"paper1_fragment_age.{ext}").read_text() == \
            (ROOT / "data" / "processed" / "e2" / f"paper1_fragment_age.{ext}").read_text(), ext


def test_the_pooled_share_as_reported() -> None:
    with (ROOT / "data" / "processed" / "e2" / "paper1_fragment_age.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["result"] == "ok"]
    a = sum(int(r["sent_before_first_finished"]) for r in rows)
    b = sum(int(r["by_fragment"]) for r in rows)
    assert (a, b) == (18233, 18629)


def test_the_papers_window_255_sum_is_printed() -> None:
    md = (ROOT / "data" / "processed" / "e2" / "paper1_fragment_age.md").read_text()
    row = next(line for line in md.splitlines() if line.startswith("| paper1_run-85230a6-0016 + 0017 (sum) |"))
    assert "| 6,153 (96.7 %) |" in row and "| 6,071 (98.7 %) |" in row
