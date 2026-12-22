"""What a test needs beyond the code: the development history, or an input that only some trees carry (ruling 5 of
2026-12-12, the public test suite).

    from tests import needs
    needs.history("581d0c45")                      # a commit, tag or rev the test reads with git
    needs.inputs("campaigns/smoke.yaml")           # files or directories, relative to the repository root
    needs.present(len(runs) == 12, "the e2_throttle runs")   # anything else, named

In a tree without the development repository's quality system (orchestrator/qualification.py: the public release
copy) a missing requirement skips the test with an allowed reason, "allowed-skip: needs the development history (<ref>)"
or "allowed-skip: input not in this tree (<path>)". In the development repository it fails: there everything a test
needs is present, so none of these tests skips here (tests/test_needs.py checks both behaviours).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def development_repo() -> bool:
    return (ROOT / "orchestrator" / "qualification.py").exists()


def absent(why: str) -> None:
    if development_repo():
        pytest.fail(f"{why}: absent in the development repository, where every test's inputs are present")
    pytest.skip(f"allowed-skip: {why}")


def has_rev(rev: str) -> bool:
    r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "--quiet", f"{rev}^{{object}}"],
                       capture_output=True)
    return r.returncode == 0


def history(*revs: str) -> None:
    for rev in revs:
        if not has_rev(rev):
            absent(f"needs the development history ({rev})")


def inputs(*paths: str | Path) -> None:
    for p in paths:
        if not (ROOT / p).exists():
            absent(f"input not in this tree ({p})")


def present(ok: bool, what: str) -> None:
    if not ok:
        absent(f"input not in this tree ({what})")
