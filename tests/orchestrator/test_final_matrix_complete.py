"""Every frozen campaign file under campaigns/final/ has all its runs in data/raw (the decision of 2026-11-11;
a review): the -complete tag called the campaign fully measured while final_e3b_main and final_e3b_lp had never
run (279 of 284 runs)."""

from __future__ import annotations

from pathlib import Path

import pytest

from orchestrator import campaign as cmp

ROOT = Path(__file__).resolve().parents[2]
FINAL = sorted((ROOT / "campaigns" / "final").glob("*.yaml"))


@pytest.mark.parametrize("path", FINAL, ids=[p.stem for p in FINAL])
def test_every_planned_run_of_a_final_campaign_is_in_data_raw(path: Path) -> None:
    c = cmp.load(path)
    present = {d.name.rsplit("-s", 1)[0] for d in ROOT.glob(f"data/raw/e*/*/*/*/{c.name}-*-s[0-9][0-9]")}
    assert len(present) >= len(c.runs), f"{c.name}: {len(present)} of {len(c.runs)} planned runs in data/raw"
