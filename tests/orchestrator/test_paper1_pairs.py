"""orchestrator/paper1_pairs.py: every pair differs only in the setting it compares, and the tables are fresh."""

from __future__ import annotations

import csv

import pytest

from orchestrator import paper1_pairs as pp
from tests import needs

SETTINGS = ("cell", "retrans_rn", "rto_ms", "cookie", "pass_phase_s", "throttle", "profile", "link_seed")
# what each comparison is allowed to change (October's runs predate the throttle column: empty means off)
VARIES = {"B1": {"throttle"}, "B2": {"retrans_rn"}, "B3": {"cookie"}, "B4": {"rto_ms"}, "repro": set()}


def settings(seg: str) -> dict[str, str]:
    rows = list(csv.DictReader((pp.run_dir(seg) / "e2.csv").open()))
    out = {}
    for k in SETTINGS:
        vals = {(r.get(k) or "off") if k == "throttle" else r.get(k, "") for r in rows}
        assert len(vals) == 1, f"{seg}: {k} varies within the run: {vals}"
        out[k] = vals.pop()
    return out


@pytest.mark.parametrize("c", pp.comparisons() + pp.reproductions(), ids=lambda c: f"{c['run_a']}->{c['run_b']}")
def test_a_pair_differs_only_in_what_it_compares(c):
    for seg in (str(c["run_a"]), str(c["run_b"])):
        try:
            pp.run_dir(seg)
        except SystemExit:
            needs.absent(f"input not in this tree (run {seg})")
    a, b = settings(str(c["run_a"])), settings(str(c["run_b"]))
    differ = {k for k in SETTINGS if a[k] != b[k]}
    assert differ == VARIES[str(c["group"])], f"{c['run_a']} vs {c['run_b']}: differ in {differ}"
    assert a["cell"] == c["cell"] and float(a["pass_phase_s"]) == float(c["phase"])


def test_the_tables_are_up_to_date():
    assert pp.main(["--check"]) == 0


def test_the_queue_delay_section_has_both_directions_of_the_four_runs() -> None:
    """The decision of 2026-12-07 07:20 ET: the delay D of the paper's equation (4), per run and direction."""
    from orchestrator import paper1_pairs as p
    md = p.OUT_MD.read_text()
    sec = md[md.index("## The queue delay D"):]
    for n in ("0004", "0005", "0006", "0007"):
        for d in ("ground_to_mcu", "mcu_to_ground"):
            assert f"| `paper1_run-85230a6-{n}` |" in sec and f"| {d} |" in sec
    assert sec.count("| `paper1_run-85230a6-") == 8
