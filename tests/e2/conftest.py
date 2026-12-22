"""Host E2 tests: keep the evidence of a failure (tests/e2/evidence.py; the project, 2026-11-20)."""

from __future__ import annotations

import pytest

from tests.e2 import evidence


@pytest.fixture(autouse=True)
def _e2_cell_runs():
    evidence.CELL_RUNS.clear()
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call" or not rep.failed:
        return
    tmp = item.funcargs.get("tmp_path")
    try:
        dest = evidence.save(item.nodeid, list(evidence.CELL_RUNS), tmp)
    except OSError as e:  # never turn a test failure into an error of the hook
        rep.sections.append(("e2 evidence", f"not saved: {e}"))
        return
    rep.sections.append(("e2 evidence", f"client and server output of this failed test: {dest}"))
