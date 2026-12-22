"""orchestrator.e1_attempts: ML-DSA signing attempts by host replay, accepted per iteration only on a digest match."""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orchestrator import e1_attempts

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "firmware" / "harness"

pytestmark = pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None,
                                reason="needs make and a C compiler")


def capture(tmp_path: Path, lib: str, algs: list[str], seed: int = 5, iterations: int = 12) -> Path:
    """A run directory whose serial.csv is a host harness capture (same rows as a board's, board=host)."""
    subprocess.run(["make", "-s", "-C", str(HARNESS), f"LIB={lib}", f"ALGS={' '.join(algs)}", "host"],
                   check=True, capture_output=True)
    binary = ROOT / "build" / "harness" / f"host-{lib}-{'+'.join(a.lower() for a in algs)}" / "harness_host"
    run = tmp_path / f"{lib}-run"
    run.mkdir()
    out = subprocess.run([str(binary), "--seed", str(seed), "--iterations", str(iterations), "--msg-bytes", "59",
                          *algs], check=True, capture_output=True, text=True).stdout
    (run / "serial.csv").write_text(out)
    return run


def test_mldsa_native_and_pqclean_signatures_all_match_the_replay(tmp_path):
    for lib, algs in (("mldsa_native", ["ML-DSA-44"]), ("pqclean", ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87"])):
        run = capture(tmp_path, lib, algs)
        assert e1_attempts.main(["--run-dir", str(run)]) == 0
        rows = list(csv.DictReader((run / "attempts.csv").open()))
        assert len(rows) == 12 * len(algs) and all(r["match"] == "yes" for r in rows)
        assert all(1 <= int(r["attempts"]) <= 100 for r in rows)
        meta = json.loads((run / "attempts.json").read_text())
        assert sorted(meta["algs"]) == algs and all(a["matched"] == 12 for a in meta["algs"].values())
    # sign_mu (mldsa-native, every set since 9e) carries the same digest as its iteration's sign.
    serial = list(csv.DictReader(l for l in (tmp_path / "mldsa_native-run" / "serial.csv").open()))
    by_iter = {}
    for r in serial:
        if r["op"] in ("sign", "sign_mu"):
            by_iter.setdefault(r["iter"], {})[r["op"]] = r["out_fnv64"]
    assert len(by_iter) == 12 and all(d["sign"] == d["sign_mu"] != "" for d in by_iter.values())


def test_a_digest_that_differs_is_not_counted(tmp_path):
    run = capture(tmp_path, "mldsa_native", ["ML-DSA-44"])
    lines = (run / "serial.csv").read_text().splitlines()
    head = lines[0].split(",")
    i_op, i_iter, i_fnv = head.index("op"), head.index("iter"), head.index("out_fnv64")
    for n, line in enumerate(lines[1:], 1):
        f = line.split(",")
        if f[i_op] == "sign" and f[i_iter] == "3":
            f[i_fnv] = "0" * 16
            lines[n] = ",".join(f)
    (run / "serial.csv").write_text("\n".join(lines) + "\n")
    assert e1_attempts.main(["--run-dir", str(run)]) == 1
    rows = list(csv.DictReader((run / "attempts.csv").open()))
    assert [r["iter"] for r in rows if r["match"] == "no"] == ["3"]
    a = json.loads((run / "attempts.json").read_text())["algs"]["ML-DSA-44"]
    assert (a["matched"], a["mismatched"]) == (11, 1)


def test_a_capture_without_digests_is_refused(tmp_path):
    run = tmp_path / "old"
    run.mkdir()
    (run / "serial.csv").write_text(
        "schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,stack_bytes,"
        "pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status,energy_mj,v_supply\n"
        "3,l552zeq,x,mldsa_native,y,c,ML-DSA-44,2,sign,0,1,dwt_cyccnt,10,0,1,1,1,0,1,59,0,ok,,\n")
    assert e1_attempts.main(["--run-dir", str(run)]) == 2
