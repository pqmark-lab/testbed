"""orchestrator.index.ground_of: a segment's ground when its manifest has no ground block (the ruling 6,
2026-12-12 12:40 ET). Reads data/raw; writes nothing there."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from orchestrator import index
from tests import needs

RAW = index.ROOT / "data" / "raw"
E2 = RAW / "e2" / "l552zeq" / "wolfssl" / "3c5eead44904"


def _man(run: Path) -> dict:
    return json.loads((run / "manifest.json").read_text())


@pytest.mark.parametrize("seg", ["final_e2_main-86b1a06-0054-s00", "final_e2_main-86b1a06-0055-s00"])
def test_the_two_interrupted_segments_are_the_pis(seg):
    """No ground block and no ground_check.json; their ground.json shows the emulator and server on the Pi."""
    run = E2 / seg
    man = _man(run)
    assert "ground" not in man and not (run / "ground_check.json").exists() and (run / "ground.json").exists()
    assert index.ground_of(run, man) == "pi4b"
    resumed = E2 / seg.replace("-s00", "-s01")  # the segment that finished the run says so itself
    assert _man(resumed)["ground"]["id"] == "pi4b"


def test_e2_throttle_stays_the_laptops():
    runs = sorted(E2.glob("e2_throttle-*"))
    needs.present(len(runs) > 0, "the e2_throttle runs")
    assert len(runs) == 12
    for run in runs:
        man = _man(run)
        assert "ground" not in man and not (run / "ground.json").exists()
        assert index.ground_of(run, man) == "laptop"


def test_order_of_the_sources(tmp_path):
    run = tmp_path / "seg"
    run.mkdir()
    assert index.ground_of(run, {}, ("pi4b",)) == "laptop"
    (run / "ground.json").write_text("{}")
    assert index.ground_of(run, {}, ("pi4b",)) == "pi4b"
    assert index.ground_of(run, {}, ("pi4b", "pi5")) == "remote"  # several remote grounds: not guessed
    (run / "ground_check.json").write_text(json.dumps({"id": "pi5"}))
    assert index.ground_of(run, {}, ("pi4b", "pi5")) == "pi5"
    assert index.ground_of(run, {"ground": {"id": "pi4b"}}, ("pi4b", "pi5")) == "pi4b"
