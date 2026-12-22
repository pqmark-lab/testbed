"""Host build of the C harness: build, run, decode its SLIP output, check the schema docs.

Needs a C compiler and make; skipped otherwise (e.g. a bare Python CI image).
"""

from __future__ import annotations

import csv
import io
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from emulator.slip import SlipDecoder

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "firmware" / "harness"
BINARY = ROOT / "build" / "harness" / "host-pqclean" / "harness_host"
DOCS = (HARNESS / "README.md", ROOT / "orchestrator" / "schema.md")

pytestmark = pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None,
                                reason="needs make and a C compiler")


@pytest.fixture(scope="module")
def harness_bin() -> Path:
    subprocess.run(["make", "-s", "-j4", "-C", str(HARNESS), "LIB=pqclean", "host"], check=True,
                   capture_output=True)
    return BINARY


def run(binary: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([str(binary), *args], capture_output=True, timeout=60)


def decode_slip(stream: bytes) -> list[str]:
    decoder = SlipDecoder()
    frames = decoder.feed(stream)
    assert decoder.errors == 0
    return [f.decode("ascii") for f in frames]


def documented_header(doc: Path) -> list[str]:
    """The header line in the doc's fenced block right after 'Header line:'."""
    m = re.search(r"Header line:\s*```\s*\n(.+?)\n```", doc.read_text(encoding="utf-8"))
    assert m, f"no header block in {doc}"
    return m.group(1).strip().split(",")


def documented_table(doc: Path) -> list[str]:
    """Column names from the '| # | column |' table, in order."""
    return re.findall(r"^\| (\d+) \| `([a-z0-9_]+)` \|", doc.read_text(encoding="utf-8"), flags=re.M)


def test_c_unit_tests_pass() -> None:
    result = subprocess.run(["make", "-s", "-C", str(HARNESS), "test"], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "test_slip: PASS" in result.stdout and "test_bench: PASS" in result.stdout


def test_slip_output_decodes_with_emulator_decoder_and_rows_are_ok(harness_bin: Path) -> None:
    result = run(harness_bin, "--slip", "--seed", "7")
    assert result.returncode == 0, result.stderr
    lines = decode_slip(result.stdout)
    rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
    assert [(r["alg"], r["op"]) for r in rows] == [
        ("ML-KEM-768", "keypair"), ("ML-KEM-768", "encaps"), ("ML-KEM-768", "decaps"),
        ("ML-KEM-768", "decaps_invalid"), ("ML-DSA-65", "keypair"), ("ML-DSA-65", "sign"), ("ML-DSA-65", "verify")]
    for r in rows:
        assert (r["schema"], r["board"], r["lib"], r["status"], r["rc"], r["seed"]) == \
            ("5", "host", "pqclean", "ok", "0", "7")
        assert int(r["elapsed"]) > 0 and int(r["stack_bytes"]) > 0
        assert r["counter_wraps"] == "0"  # the host clock is 64 bit; only dwt_cyccnt wraps
    sizes = {r["alg"]: (r["pk_bytes"], r["sk_bytes"], r["ct_bytes"], r["sig_bytes"]) for r in rows}
    assert sizes == {"ML-KEM-768": ("1184", "2400", "1088", "0"), "ML-DSA-65": ("1952", "4032", "0", "3309")}


def test_text_and_slip_modes_carry_the_same_lines(harness_bin: Path) -> None:
    text = run(harness_bin, "--seed", "3").stdout.decode("ascii").splitlines()
    slip = decode_slip(run(harness_bin, "--seed", "3", "--slip").stdout)
    # schema 5: the last field is the row's CRC, which covers elapsed: dropped with it, and checked on its own
    strip_elapsed = lambda ls: [l.split(",")[:12] + l.split(",")[13:-1] for l in ls]  # noqa: E731
    assert strip_elapsed(text) == strip_elapsed(slip)
    from orchestrator import rows as rows_check
    assert all(rows_check.row_ok(l) for l in text[1:] + slip[1:])


def test_same_seed_reproduces_everything_but_time(harness_bin: Path) -> None:
    a = run(harness_bin, "--no-header", "--seed", "11").stdout.decode().splitlines()
    b = run(harness_bin, "--no-header", "--seed", "11").stdout.decode().splitlines()
    drop_elapsed = lambda ls: [l.split(",")[:12] + l.split(",")[13:-1] for l in ls]  # noqa: E731
    assert drop_elapsed(a) == drop_elapsed(b)
    from orchestrator import rows as rows_check
    assert all(rows_check.row_ok(l) for l in a + b)


def test_unknown_algorithm_reported_not_skipped(harness_bin: Path) -> None:
    result = run(harness_bin, "--no-header", "ML-KEM-512")
    assert result.returncode == 1
    fields = result.stdout.decode().strip().split(",")
    assert fields[6:9] == ["ML-KEM-512", "0", "setup"] and fields[21:25] == ["unsupported", "", "", ""]
    from orchestrator import rows as rows_check
    assert len(fields) == 26 and rows_check.row_ok(result.stdout.decode().strip())


def test_schema_docs_match_binary_header(harness_bin: Path) -> None:
    header = run(harness_bin, "--no-header", "--iterations", "1")  # exercise arg parsing
    assert header.returncode == 0
    binary_header = run(harness_bin).stdout.decode().splitlines()[0].split(",")
    for doc in DOCS:
        assert documented_header(doc) == binary_header, doc
        table = documented_table(doc)
        assert [name for _, name in table] == binary_header, doc
        assert [int(n) for n, _ in table] == list(range(1, len(binary_header) + 1)), doc


def test_schema_tables_identical_in_both_docs() -> None:
    rows = [re.findall(r"^\| \d+ \| `[a-z0-9_]+` \|.*$", d.read_text(encoding="utf-8"), flags=re.M) for d in DOCS]
    assert rows[0] == rows[1]


def test_kem_runs_decaps_invalid_and_sign_rows_carry_the_signature_digest(harness_bin: Path) -> None:
    """Schema 4 (stage 9e): a decaps_invalid row after every decaps (implicit rejection checked: ok); out_fnv64
    is 16 hex digits on sign rows and empty on every other row."""
    out = run(harness_bin, "--iterations", "3", "ML-KEM-768", "ML-DSA-65")
    assert out.returncode == 0
    rows = list(csv.DictReader(io.StringIO(out.stdout.decode())))
    kem = [r["op"] for r in rows if r["alg"] == "ML-KEM-768"]
    assert kem == ["keypair", "encaps", "decaps", "decaps_invalid"] * 3
    assert all(r["status"] == "ok" for r in rows)
    for r in rows:
        if r["op"] == "sign":
            assert re.fullmatch(r"[0-9a-f]{16}", r["out_fnv64"]), r
        else:
            assert r["out_fnv64"] == "", r
    assert len({r["out_fnv64"] for r in rows if r["op"] == "sign"}) == 3
