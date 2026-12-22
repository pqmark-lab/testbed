"""Paper 1's F1 (the decision of 2026-12-02 03:35Z, P-1): the figure's points are paper1_pairs.csv's B1 pairs from the
dedicated run. For each of the four B1 `new` rows: as many points as dur_pairs_as_measured, as many in-step points as
dur_pairs, as many late points as dur_late_dropped, and the in-step median ratio equal to dur_median_ratio; the figure
script reads exactly that file."""

from __future__ import annotations

import csv
import statistics as st
from pathlib import Path

from tests import needs

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed" / "e2"
FIG = ROOT / "paper" / "1_wolfssl_dtls13" / "figures" / "fig1_throttle_pairs.py"


def _rows(name: str) -> list[dict[str, str]]:
    with (PROC / name).open(newline="") as f:
        return list(csv.DictReader(f))


def test_the_figure_points_are_the_b1_pairs_of_the_table() -> None:
    pts = _rows("paper1_b1_points.csv")
    b1 = [r for r in _rows("paper1_pairs.csv") if r["group"] == "B1" and r["source"] == "new"]
    assert len(b1) == 4
    for r in b1:
        p = [x for x in pts if x["cell"] == r["cell"] and x["phase"] == r["phase"]]
        assert {(x["run_a"], x["run_b"]) for x in p} == {(r["run_a"], r["run_b"])}
        ins = [x for x in p if x["late"] == "0"]
        assert len(p) == int(r["dur_pairs_as_measured"])
        assert len(ins) == int(r["dur_pairs"])
        assert len(p) - len(ins) == int(r["dur_late_dropped"])
        ratio = st.median(float(x["handshake_s_b"]) / float(x["handshake_s_a"]) for x in ins)
        assert f"{ratio:.3f}" == r["dur_median_ratio"], (r["cell"], r["phase"])
    assert {x["run_a"][:17] for x in pts} == {"paper1_run-85230a"}  # the dedicated run only


def test_the_figure_script_reads_the_points_file() -> None:
    needs.inputs(FIG.relative_to(ROOT))
    text = FIG.read_text()
    assert 'read("paper1_b1_points.csv")' in text and "e2_link.csv" not in text
