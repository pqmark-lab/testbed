"""A test that fails on purpose, run only by test_evidence.py (its name keeps pytest from collecting it)."""
import os

import pytest

from tests.e2 import evidence


@pytest.mark.skipif("E2_EVIDENCE_PROBE" not in os.environ, reason="run by tests/e2/test_evidence.py only")
def test_probe(tmp_path):
    evidence.CELL_RUNS.append({"cell": "probe", "rc": 1, "stdout": "probe client line\n", "stderr": "", "server": ""})
    (tmp_path / "probe.txt").write_text("kept\n")
    assert False, "probe"
