"""orchestrator.index: the committed summaries are what the index regenerates from data/raw."""

from __future__ import annotations

from orchestrator import index
from tests import needs


def test_committed_summaries_regenerate_exactly_from_the_raw_data(tmp_path):
    assert index.main(["--db", str(tmp_path / "index.sqlite"), "--summaries", "--check"]) == 0


def test_index_tables(tmp_path):
    con = index.build(tmp_path / "index.sqlite")
    kinds = dict(con.execute("select kind, count(*) from runs group by kind").fetchall())
    needs.present(kinds.get("clockcheck", 0) >= 20, "the clock-check runs, 20 or more")
    assert kinds["e2"] >= 68 and kinds["e1_harness"] >= 20 and kinds["clockcheck"] >= 20
    n_e2 = con.execute("select count(*) from e2_trials").fetchone()[0]
    assert n_e2 > 300
    sel = index.selection(con)
    assert any("reparsed" in str(p) for p in sel["e2"])  # the corrected copy, not the raw e2.csv
    assert all(r for _, r in sel["excluded"])  # every run left out says why


def test_the_check_skips_only_an_absent_note_the_checkout_ignores():
    """A copy whose .gitignore lists the local selection note (the release) has no data/processed/index_selection.md;
    the check leaves it out there. A tracked or unignored path is still compared."""
    assert index._ignored(index.ROOT / "data" / "index.sqlite")
    assert not index._ignored(index.ROOT / "data" / "processed" / "e1" / "e1_summary.csv")
