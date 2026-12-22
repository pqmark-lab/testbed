"""The known-answer self-test (firmware/harness/kat.c) on the host: every harness library gives the reference digests."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from orchestrator import kat_check

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "firmware" / "harness"

pytestmark = pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None,
                                reason="needs make and a C compiler")


@pytest.mark.parametrize("lib,alg", [("mlkem_native", "ML-KEM-512"), ("mldsa_native", "ML-DSA-87"),
                                     ("pqclean", "ML-KEM-1024")])
def test_host_kat_matches_the_reference(lib, alg, tmp_path):
    subprocess.run(["make", "-s", "-C", str(HARNESS), f"LIB={lib}", f"ALGS={alg}", "host"], check=True,
                   capture_output=True)
    binary = ROOT / "build" / "harness" / f"host-{lib}-{alg.lower()}" / "harness_host"
    out = subprocess.run([str(binary), "--kat", "3", "--seed", "7", "--msg-bytes", "59", alg], capture_output=True,
                         text=True)
    assert out.returncode == 0 and out.stdout.count(f"#kat,{alg},") == (18 if "KEM" in alg else 15)
    log = tmp_path / "kat.txt"
    log.write_text(out.stdout)
    assert kat_check.main(["--log", str(log), "--seed", "7", "--vectors", "3", "--msg-bytes", "59"]) == 0
    lines = out.stdout.splitlines()  # one digest changed: the check must fail
    i = next(k for k, l in enumerate(lines) if ",ss," in l or ",sig," in l)
    lines[i] = lines[i][:-1] + ("0" if lines[i][-1] != "0" else "1")
    log.write_text("\n".join(lines) + "\n")
    assert kat_check.main(["--log", str(log), "--seed", "7", "--vectors", "3", "--msg-bytes", "59"]) == 1
