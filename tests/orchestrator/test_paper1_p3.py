"""Paper 1, P-3: the summary of the two host reproductions is what their files give, and states the outcomes found."""

import csv

import pytest

from orchestrator import paper1_p3


@pytest.mark.report_freshness
def test_the_p3_summary_is_up_to_date() -> None:
    assert paper1_p3.main(["--check"]) == 0


def test_five_runs_each_with_the_reproduced_outcomes() -> None:
    with paper1_p3.OUT.open(newline="") as f:
        rows = list(csv.DictReader(f))
    loop = [r for r in rows if r["case"] == "loop2400"]
    hrr = [r for r in rows if r["case"] == "hrr"]
    on = [r for r in rows if r["case"] == "loop2400_on"]
    assert len(loop) == 5 and len(hrr) == 5 and len(on) == 5
    # the rate-limit-on arm (F4's pair, 2026-12-02): every handshake completes, with a handful of Finished copies
    assert all(r["outcome"] == "ok" and 20.0 < float(r["handshake_s"]) < 21.0 and int(r["finished_up"]) < 10 for r in on)
    assert all(r["outcome"].startswith("killed at 180 s") and int(r["finished_up"]) > 500 and r["dropped"] == "0"
               for r in loop)
    assert all(r["outcome"] == "hs_fail" and r["err"] == "-308" and r["dropped"] == "1" for r in hrr)


def test_a_copy_of_the_runs_elsewhere_summarises_the_same(tmp_path) -> None:
    p3 = paper1_p3
    """scripts/reproduce_host.sh summarises its own run directories with --src/--out; the recorded runs copied
    elsewhere give the recorded table, and the default paths stay the recorded ones."""
    import shutil
    from tests import needs
    needs.inputs(str(p3.SRC.relative_to(p3.ROOT)))
    src = tmp_path / "runs"
    shutil.copytree(p3.SRC, src)
    out = tmp_path / "p3.csv"
    assert p3.main(["--src", str(src), "--out", str(out)]) == 0
    assert out.read_text() == p3.OUT.read_text()
    assert p3.main(["--src", str(src), "--out", str(out), "--check"]) == 0
