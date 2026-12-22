"""orchestrator/e4_report.py (2026-11-03)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from orchestrator import e4_report
from tests import needs

ROOT = Path(__file__).resolve().parents[2]


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_trial_classes():
    assert [e4_report.trial_class(r) for r in ("valid", "invalid", "timeout", "error")] == \
        ["delivered", "delivered", "pass_ended", "failed"]


def test_sample_gaps_are_judged_against_the_runs_drift_rate_not_an_absolute_offset(tmp_path):
    """Trials of 150 to 400 s at -1000 ppm differ by up to 250 ms in pulse - counter: drift, not a gap (an absolute
    50 ms test flagged 6 of 10 such trials in e4_resume's ECDSA run). A trial 300 ms short beyond the rate is a gap."""
    e4, en = [], []
    for t, total_s in enumerate([150, 200, 250, 300, 350, 400, 300]):
        total = total_s * 1e3
        pulse = total * (1 - 1000e-6) - (300.0 if t == 6 else 0.0)
        e4.append({"trial": t, "result": "valid", "delivery_ms": total - 1e3, "verify_ms": 14.0, "chunks": 351,
                   "repeats": 5, "dl_end_ms": total - 20.0})
        en.append({"trial": t, "pulse_ms": pulse, "total_ms": total, "v_supply": 3.3, "delivery_mj": 400.0,
                   "verify_mj": 0.6})
    _write(tmp_path / "e2_e4.csv", e4)
    _write(tmp_path / "e2_energy.csv", en)
    rows = e4_report.run_trials(tmp_path)
    assert [r["sample_gap"] for r in rows] == [False] * 6 + [True]
    assert rows[6]["delivery_mj"] is None and rows[0]["delivery_mj"] == pytest.approx(400.0)


def test_the_committed_report_tables_are_current():
    """docs/e4_report.md's tables block is what the generator makes from data/raw (regenerate:
    python -m orchestrator.e4_report --write docs/e4_report.md)."""
    doc = (ROOT / "docs" / "e4_report.md").read_text()
    needs.present(e4_report.has_markers(doc, False), "the earlier campaigns' half of docs/e4_report.md")
    b, e = "<!-- e4_report begin -->\n", "<!-- e4_report end -->"
    assert doc[doc.index(b) + len(b):doc.index(e)] == e4_report.tables()
