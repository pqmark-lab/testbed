"""Repository-wide pytest hooks: the `board` and `report_freshness` markers.

A test that needs the rig (a board, the FTDI link or the PPK2 on USB) is
marked `@pytest.mark.board`. In CI (GitHub Actions sets CI=true) it skips
with "allowed-skip: no hardware in CI", the one skip reason the gate
(scripts/test_gate.sh) accepts there; locally it runs.

A test that checks a generated report is up to date with the committed data is marked
`@pytest.mark.report_freshness`. With GATE_ALLOW_STALE_REPORTS=1 and a GATE_STALE_REASON (set only by
scripts/push.sh, and only for a push whose target is not master: the option (c), the maintainer "ok" on
the decisions log, 2026-10-30) it skips with "allowed-skip: stale reports allowed (<reason>)".

The campaign runner's lock: tests (and the runners they start as
subprocesses) take build/pytest/run.lock (PQC_RUN_LOCK), never the rig's
~/.pqc_testbed/rig.lock (orchestrator/rig_lock.py), so a test can neither leave a file there nor make a board run
refuse to start.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ["PQC_RUN_LOCK"] = str(ROOT / "build" / "pytest" / "run.lock")  # before any test imports orchestrator.run


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "board: needs the rig (board, FTDI link or PPK2 on USB); skipped in CI")
    config.addinivalue_line("markers", "report_freshness: a generated report matches the committed data")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    stale = os.environ.get("GATE_ALLOW_STALE_REPORTS") == "1"
    reason = os.environ.get("GATE_STALE_REASON", "").strip()
    if stale and not reason:
        raise pytest.UsageError("GATE_ALLOW_STALE_REPORTS=1 needs GATE_STALE_REASON")
    if stale:
        skip = pytest.mark.skip(reason=f"allowed-skip: stale reports allowed ({reason})")
        for item in items:
            if "report_freshness" in item.keywords:
                item.add_marker(skip)
    if os.environ.get("CI") != "true":
        return
    skip = pytest.mark.skip(reason="allowed-skip: no hardware in CI")
    for item in items:
        if "board" in item.keywords:
            item.add_marker(skip)
