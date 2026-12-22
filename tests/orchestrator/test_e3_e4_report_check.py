"""--check on the E3 and E4 reports (docs/AUDIT.md item 3): the committed reports and processed files match what
the generators make from data/raw, and a stale block is caught without anything being written."""

from __future__ import annotations

from pathlib import Path

import pytest

from orchestrator import e3_report, e4_report


@pytest.mark.report_freshness
def test_e3_report_is_up_to_date() -> None:
    assert e3_report.main(["--check"]) == 0


@pytest.mark.report_freshness
def test_e4_report_is_up_to_date() -> None:
    assert e4_report.main(["--check"]) == 0


def _stale_copy(src: Path, tmp: Path, marker: str) -> Path:
    doc = src.read_text()
    i = doc.index(marker) + len(marker)
    j = doc.index("|", i)  # change one character inside the block's first table
    out = tmp / src.name
    out.write_text(doc[:j] + "|x" + doc[j + 1:])
    return out


def test_e3_check_catches_a_stale_block_and_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    stale = _stale_copy(e3_report.REPORT, tmp_path, "<!-- e3_report final_e3_main begin -->\n")
    before = stale.read_text()
    monkeypatch.setattr(e3_report, "REPORT", stale)
    monkeypatch.setattr(e3_report, "OUT", tmp_path / "out")
    assert e3_report.check({"final_e3_main": None}) == 1
    assert stale.read_text() == before and not (tmp_path / "out").exists()


def test_e4_check_catches_a_stale_block_and_writes_nothing(tmp_path: Path) -> None:
    stale = _stale_copy(e4_report.REPORT, tmp_path, "<!-- e4_report final begin -->\n")
    before = stale.read_text()
    assert e4_report.main(["--check", "--write", str(stale)]) == 1
    assert stale.read_text() == before
    assert e4_report.ARMS is not e4_report.FINAL_ARMS  # the global is restored


def _without_earlier_half(doc: str) -> str:
    """The report without its earlier campaigns' half: as the release ships it, or cut here from the full report."""
    i = doc.find("\n\n---\n\n# Earlier campaigns (before the final matrix)")
    return doc if i < 0 else doc[:i] + "\n"


@pytest.mark.report_freshness
def test_e4_report_without_the_earlier_half_checks_and_writes_only_the_final_block(tmp_path: Path) -> None:
    """The earlier campaigns' block is optional (the release cuts that half): a report without both of its markers is
    up to date when its final block is, and --write leaves it untouched."""
    doc = e4_report.REPORT.read_text()
    short = tmp_path / "e4_report.md"
    short.write_text(_without_earlier_half(doc))
    assert not e4_report.has_markers(short.read_text(), False)
    assert e4_report.main(["--check", "--write", str(short)]) == 0
    assert e4_report.main(["--write", str(short)]) == 0 and short.read_text() == _without_earlier_half(doc)


def test_e4_report_with_one_earlier_marker_is_a_broken_block(tmp_path: Path) -> None:
    doc = e4_report.REPORT.read_text()
    short = tmp_path / "e4_report.md"
    short.write_text(_without_earlier_half(doc) + "<!-- e4_report begin -->\n")
    assert e4_report.main(["--check", "--write", str(short)]) == 1
