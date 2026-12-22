"""The planned-tags table (the decision of 2026-12-09 09:00 ET, ruling 2): fresh where the history is; without the
run's commit, e2_summary reads it, and the summary's header names the table (ruling 6 of 2026-12-12: no tag)."""

from pathlib import Path

import pytest

from orchestrator import e2_summary as es
from orchestrator import planned_tags as pt


@pytest.mark.report_freshness
def test_the_table_is_up_to_date():
    assert pt.main(["--check"]) == 0


def test_without_history_the_table_is_read_and_gives_the_same_tags(monkeypatch):
    rows = list(__import__("csv").DictReader(pt.OUT.open(newline="")))
    tagged = next(r for r in rows if r["tags"])
    e2 = next(Path("data/raw/e2").rglob(f"{tagged['run_id']}/e2.csv"))
    with_history = es.campaign_tags(e2)
    assert with_history == tagged["tags"]
    monkeypatch.setattr(pt, "history", lambda commit: False)
    assert es.campaign_tags(e2) == with_history
    assert "planned_tags.csv" in es.markdown([], [])


def test_without_history_the_generator_writes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(pt, "history", lambda commit: False)
    before = pt.OUT.read_text()
    assert pt.main([]) == 0 and pt.OUT.read_text() == before
    assert "allowed-skip" in capsys.readouterr().out


def test_a_run_read_whole_finds_its_first_segments_row(tmp_path, monkeypatch):
    """The index reads a run whole, by run name; the table is keyed by segment directory (2026-12-12: the summaries'
    regeneration in a clone without history stopped on final_e2_main-86b1a06-0000)."""
    t = tmp_path / "planned_tags.csv"
    t.write_text("run_id,tags\nc-1234567-0000-s00,a;b\nc-1234567-0001,x\n")
    monkeypatch.setattr(pt, "OUT", t)
    assert pt.lookup("c-1234567-0000-s00") == "a;b"
    assert pt.lookup("c-1234567-0000") == "a;b"   # the run, by its first segment
    assert pt.lookup("c-1234567-0001") == "x"     # an exact row first
    assert pt.lookup("c-1234567-0002") is None
