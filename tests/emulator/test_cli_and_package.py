"""CLI loopback run, log sidecar, public API and Python 3.11 / dependency constraints."""

from __future__ import annotations

import ast
import csv
import json
import sys
from pathlib import Path

import emulator
from emulator.cli import main

PACKAGE_DIR = Path(emulator.__file__).parent
ALLOWED_THIRD_PARTY = {"numpy", "yaml", "serial"}


def test_cli_loopback_run_writes_log_and_meta(tmp_path: Path, capsys) -> None:
    log = tmp_path / "run.csv"
    rc = main(["--profile", "ot_serial", "--seed", "5", "--loop", "--duration", "1",
               "--loop-interval", "0.05", "--log", str(log)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "ended by duration_limit" in out and "demo: sent" in out
    rows = list(csv.DictReader(log.open()))
    assert len(rows) > 10
    assert {r["direction"] for r in rows} == {"mcu_to_ground", "ground_to_mcu"}
    meta = json.loads((tmp_path / "run.csv.meta.json").read_text())
    assert meta["seed"] == 5
    assert meta["profile_name"] == "ot_serial"
    assert len(meta["profile_sha256"]) == 64
    assert meta["summary"]["reason"] == "duration_limit"
    total = sum(d["total"] for d in meta["summary"]["directions"].values())
    assert total == len(rows)


def test_cli_requires_mode(capsys) -> None:
    assert main(["--profile", "ot_serial", "--seed", "1"]) == 2
    assert "--loop" in capsys.readouterr().err


def test_public_api_exports_resolve() -> None:
    for name in emulator.__all__:
        assert hasattr(emulator, name), name


def test_sources_parse_as_python_3_11() -> None:
    for path in PACKAGE_DIR.glob("*.py"):
        ast.parse(path.read_text(), filename=str(path), feature_version=(3, 11))


def test_only_allowed_third_party_imports() -> None:
    stdlib = set(sys.stdlib_module_names)
    for path in PACKAGE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots = [node.module.split(".")[0]]
            else:
                continue
            for root in roots:
                assert root in stdlib or root in ALLOWED_THIRD_PARTY, f"{path.name}: {root}"
