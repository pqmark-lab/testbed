"""The E4 verifiers' table renders each column group from its own source (ruling 2 of 2026-12-12): the self-test
columns from the self-test runs, flash and RAM from sizes.json, the last two from the link runs; a tree without a
source has no column from it (the 1.0 release carries no self-test run)."""

from orchestrator import e4_report
from tests import needs


def _table(text: str) -> list[str]:
    i = text.index("### Verifiers on the board")
    return [l for l in text[i:].split("### Delivery")[0].splitlines() if l.startswith("|")]


def test_with_every_source_the_table_has_all_thirteen_columns():
    needs.present(bool(e4_report.selftests()) and e4_report.SIZES.exists(), "the E4 self-test runs and sizes.json")
    head = _table(e4_report.tables())[0]
    assert head.count("|") - 1 == 13 and "verify after delivery" in head and "flash added" in head


def test_without_the_self_tests_or_sizes_only_their_columns_go(monkeypatch, tmp_path):
    saved = e4_report.ARMS
    monkeypatch.setattr(e4_report, "ARMS", e4_report.FINAL_ARMS)
    full = _table(e4_report.tables())
    monkeypatch.setattr(e4_report, "selftests", lambda: {})
    monkeypatch.setattr(e4_report, "SIZES", tmp_path / "absent.json")
    rows = _table(e4_report.tables())
    assert rows[0] == ("| scheme | signature | public key | signature share of image + signature | "
                       "verify in the link runs | reject in the link runs |")
    assert len(rows) == len(full)  # every scheme keeps its row
    for a, b in zip(full[2:], rows[2:]):
        fa, fb = a.strip("|").split(" | "), b.strip("|").split(" | ")
        assert fb == fa[:4] + fa[-2:]  # the remaining cells are the same values
    csv_head = e4_report.verify_csv().splitlines()[0]
    assert csv_head == "scheme,verify_ms_link,reject_ms_link"
    monkeypatch.setattr(e4_report, "ARMS", saved)
