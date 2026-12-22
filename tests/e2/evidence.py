"""Evidence of a failed host E2 test (the project, 2026-11-20: the three flaky tests).

`pytest -q` truncates the client's lines inside an assertion, so a failure in the gate lost what the client and the
server had printed. On a failed test of this directory, `save()` writes everything the test produced under
build/pytest/e2_failures/<test>_<UTC stamp>/ and the path is added to the failure report: the client's full stdout
and stderr and the server's output for every `run_cell`, and a copy of the test's tmp_path (client.log, servers.log,
emulator.log, link.csv, server.csv of an `e2_host.run`). Nothing is retried and no timing changes."""

from __future__ import annotations

import datetime as dt
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FAIL_DIR = ROOT / "build" / "pytest" / "e2_failures"
MAX_COPY_BYTES = 64 * 1024 * 1024  # a tmp_path larger than this is listed, not copied

CELL_RUNS: list[dict] = []  # filled by test_e2_host.run_cell, cleared before each test (conftest.py)


def save(nodeid: str, cell_runs: list[dict], tmp_dir: Path | None, root: Path = FAIL_DIR) -> Path:
    """Write one directory for a failed test and return it."""
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = root / f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', nodeid.split('::', 1)[-1])}_{stamp}"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "test.txt").write_text(f"{nodeid}\n{stamp}\ncell runs: {len(cell_runs)}\ntmp_path: {tmp_dir}\n")
    for i, r in enumerate(cell_runs):
        head = "".join(f"{k}: {r[k]}\n" for k in r if k not in ("stdout", "stderr", "server"))
        (dest / f"cell_run_{i}.txt").write_text(
            f"{head}\n==== client stdout ====\n{r.get('stdout', '')}\n==== client stderr ====\n{r.get('stderr', '')}\n"
            f"==== server stdout and stderr ====\n{r.get('server', '')}\n")
    if tmp_dir is not None and tmp_dir.is_dir():
        files = [p for p in tmp_dir.rglob("*") if p.is_file()]
        if sum(p.stat().st_size for p in files) <= MAX_COPY_BYTES:
            shutil.copytree(tmp_dir, dest / "tmp_path", dirs_exist_ok=True)
        else:
            (dest / "tmp_path_listing.txt").write_text("".join(f"{p.stat().st_size} {p}\n" for p in files))
    return dest
