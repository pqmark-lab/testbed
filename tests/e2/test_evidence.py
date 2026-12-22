"""The evidence of a failed host E2 test is written (tests/e2/evidence.py, conftest.py)."""
import subprocess
import sys
from pathlib import Path

from tests.e2 import evidence

ROOT = Path(__file__).resolve().parents[2]


def test_save_writes_the_cell_runs_and_the_tmp_path(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "client.log").write_text("#e2_client,board=host\n")
    runs = [{"cell": "h", "port": 40000, "rc": 1, "stdout": "trial,0,hs_fail\n#end,1\n", "stderr": "wolfSSL -308\n",
             "server": "server: listening\n"}]
    dest = evidence.save("tests/e2/test_e2_host.py::test_every_cell_completes_over_udp[h-ML-KEM-768-mldsa44]", runs,
                         work, root=tmp_path / "failures")
    assert dest.parent == tmp_path / "failures" and dest.name.startswith("test_every_cell_completes_over_udp_h-")
    text = (dest / "cell_run_0.txt").read_text()
    assert "cell: h" in text and "trial,0,hs_fail" in text and "wolfSSL -308" in text and "server: listening" in text
    assert (dest / "tmp_path" / "client.log").read_text() == "#e2_client,board=host\n"


def test_a_failed_test_in_this_directory_reports_where_its_evidence_is(tmp_path):
    """The hook, end to end: a failing test run by pytest under tests/e2 prints the evidence path, and the directory
    holds what its run_cell recorded. The failing test is a file of this directory that only this test runs."""
    probe = ROOT / "tests" / "e2" / "evidence_probe.py"   # not collected by default (no test_ prefix)
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(probe)],
                       capture_output=True, text=True, cwd=ROOT, env={**__import__("os").environ,
                                                                      "E2_EVIDENCE_PROBE": str(tmp_path)})
    assert p.returncode == 1, p.stdout + p.stderr
    line = next(ln for ln in p.stdout.splitlines() if "client and server output of this failed test:" in ln)
    dest = Path(line.rsplit(": ", 1)[1])
    assert dest.is_dir() and "probe client line" in (dest / "cell_run_0.txt").read_text()
    assert (dest / "tmp_path" / "probe.txt").read_text() == "kept\n"
    __import__("shutil").rmtree(dest)
