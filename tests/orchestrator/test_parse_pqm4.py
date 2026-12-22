"""orchestrator.parse_pqm4: pqm4 benchmark output -> schema v2 rows."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from orchestrator import parse_pqm4 as pp

ROOT = Path(__file__).resolve().parents[2]

KEM_SPEED = "keypair cycles:\n986515\nencaps cycles:\n1136009\ndecaps cycles:\n1385772\nOK KEYS\n"
SIG_STACK = "keypair stack usage:\n60832\nsign stack usage:\n79624\nverify stack usage:\n57736\nSignature valid!\n"
SIZE = ".text bytes:\n5120\n.data bytes:\n0\n.bss bytes:\n0\n.total bytes:\n5120\n"


def test_parse_output_speed_and_stack() -> None:
    m, err = pp.parse_output(KEM_SPEED)
    assert [(x.op, x.kind, x.value) for x in m] == [
        ("keypair", "speed", 986515), ("encaps", "speed", 1136009), ("decaps", "speed", 1385772)]
    assert not err
    m, err = pp.parse_output(SIG_STACK.replace("\n", "\r\n"))  # CRLF from the serial line
    assert [(x.op, x.kind) for x in m] == [("keypair", "stack"), ("sign", "stack"), ("verify", "stack")]
    assert not err


def test_parse_output_flags_errors() -> None:
    _, err = pp.parse_output(KEM_SPEED.replace("OK KEYS", "ERROR KEYS"))
    assert err


def test_parse_size() -> None:
    assert pp.parse_size(SIZE) == {"text": 5120, "data": 0, "bss": 0, "total": 5120}


def _run_dir(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    b = run / "benchmarks"
    for i, v in enumerate((986515, 986700)):
        p = b / "speed" / "crypto_kem" / "ml-kem-768" / "clean" / f"20261018132620_{i}"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(KEM_SPEED.replace("986515", str(v)))
    p = b / "stack" / "crypto_sign" / "ml-dsa-65" / "m4f" / "20261018140000"
    p.parent.mkdir(parents=True)
    p.write_text(SIG_STACK)
    p = b / "size" / "crypto_kem" / "ml-kem-768" / "clean" / "20261018132624"
    p.parent.mkdir(parents=True)
    p.write_text(SIZE)
    (run / "manifest.json").write_text(json.dumps({"libs": {"pqm4": {"commit": "5e5cc76d0b072ee7077e58afcbc619a1a67a53b4"}}}))
    return run


def test_convert_run_rows(tmp_path: Path) -> None:
    commit, rows, sizes = pp.convert_run(_run_dir(tmp_path), "l4r5zi")
    assert commit == "5e5cc76d0b07"
    speed = [r for r in rows if r["elapsed"] != ""]
    stack = [r for r in rows if r["stack_bytes"] != ""]
    assert [(r["iter"], r["op"], r["elapsed"]) for r in speed][:4] == [
        (0, "keypair", 986515), (0, "encaps", 1136009), (0, "decaps", 1385772), (1, "keypair", 986700)]
    assert {r["impl"] for r in speed} == {"clean"} and {r["impl"] for r in stack} == {"m4f"}
    sign = next(r for r in stack if r["op"] == "sign")
    assert (sign["alg"], sign["stack_bytes"], sign["msg_bytes"], sign["sig_bytes"], sign["level"]) == \
        ("ML-DSA-65", 79624, 59, 3309, 3)
    for r in rows:
        assert list(r) == pp.HEADER
        assert (r["schema"], r["fw"], r["seed"], r["counter"], r["status"]) == \
            (2, "pqm4-5e5cc76d0b07", "", "pqm4_systick", "ok")
    assert sizes == [{"board": "l4r5zi", "lib": "pqm4", "lib_commit": "5e5cc76d0b07", "impl": "clean",
                      "alg": "ML-KEM-768", "text": 5120, "data": 0, "bss": 0, "total": 5120}]


def test_cli_writes_schema_v2_csv(tmp_path: Path) -> None:
    out = tmp_path / "processed"
    assert pp.main([str(_run_dir(tmp_path)), "--out-dir", str(out)]) == 0
    with (out / "l4r5zi_pqm4_5e5cc76d0b07.csv").open() as f:
        reader = csv.reader(f)
        assert next(reader) == pp.HEADER
        assert len(list(reader)) == 9
    assert (out / "l4r5zi_pqm4_5e5cc76d0b07_size.csv").exists()


def test_header_matches_schema_doc() -> None:
    doc = (ROOT / "orchestrator" / "schema.md").read_text()
    m = re.search(r"Header line:\s*```\s*\n(.+?)\n```", doc)
    # Converted pqm4 data stays schema v2: the v5 header without its energy columns, out_fnv64 and crc.
    assert m and m.group(1).strip().split(",") == pp.HEADER + ["energy_mj", "v_supply", "out_fnv64", "crc"]
