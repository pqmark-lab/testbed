"""The E2 summary's qualified column without the history (ruling 6 of 2026-12-12): the rule's answer (a wolfSSL stack
with qualified_since counts for a run whose fw descends from that commit) is recorded in data/processed/qualified_at.csv
as e2_since/wolfssl/<crypto>, and a tree without the history reads it there. Here, with the history, both must agree."""

import csv
from pathlib import Path

import pytest

from orchestrator import e2_summary as es
from orchestrator import planned_tags as pt
from orchestrator import qualified_at as qa
from tests import needs

SUMMARY = Path(__file__).resolve().parents[2] / "data" / "processed" / "e2" / "e2_summary.csv"


def _rows():
    with SUMMARY.open(newline="") as fh:
        return list(csv.DictReader(fh))


def test_the_table_and_git_answer_alike_on_every_summary_row():
    reg = es._registry()
    needs.history(*{r["fw"].split("-")[0] for r in _rows()})  # git's side of the comparison
    n = 0
    for r in _rows():
        since = reg.libraries["wolfssl"]["impls"].get(r["crypto"], {}).get("qualified_since")
        if not since:
            continue
        table = not qa.table_unqualified(r["fw"].split("-")[0], [("e2_since", "wolfssl", r["crypto"])])
        assert table == es._descends(r["fw"], since), (r["fw"], r["crypto"])
        n += 1
    assert n > 0


def test_without_history_the_qualified_column_is_unchanged(monkeypatch):
    rows = _rows()
    before = [es.qualified(r) for r in rows]
    monkeypatch.setattr(pt, "history", lambda commit: False)
    monkeypatch.setattr(es, "_descends", lambda fw, since: pytest.fail("git asked without history"))
    assert [es.qualified(r) for r in rows] == before


def test_the_e2_rows_of_the_table_are_fresh():
    """The table's e2_since rows were derived from this repository's e2.csv files with git; a tree holding fewer runs
    (the release) keeps the table as an input and cannot rederive it."""
    needs.history(*{r["fw"].split("-")[0] for r in _rows()})
    with qa.TABLE.open(newline="") as fh:
        have = [r for r in csv.DictReader(fh) if r["component"].startswith("e2_since/")]
    assert have == qa.e2_rows()


def test_a_fw_the_table_does_not_list_is_refused_never_guessed():
    with pytest.raises(qa.NotInTable):
        qa.table_unqualified("0000000deadbeef", [("e2_since", "wolfssl", "asm")])
