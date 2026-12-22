"""Known-answer check of a board (or host) KAT run against the host reference (2026-10-25).

A KAT image (firmware/harness/kat.c, `make ... KAT=1`, scripts/e1_harness.sh kat)
prints `#kat,<alg>,<impl>,<k>,<item>,<value>`: FNV-1a 64 digests of pk, sk,
ct, ss / sig for seeds seed .. seed+n-1, and ok/fail for decaps, verify and
the two rejection checks. This builds the host harness of the reference
library (PQClean clean, all six sets; its official KATs pass in
scripts/build_host.sh, and mlkem-native and mldsa-native give identical
digests from the same bytes), runs it with the same seed, vector count and
message length, and compares line by line.

FrodoKEM (stage 14, 2026-10-28) is a different function from anything PQClean holds, so its reference is
the host harness of FrodoKEM's own reference implementation (LIB=frodokem, one set per build; upstream's
NIST KATs for every set pass in scripts/build_host.sh): the board image against the same source compiled
for the host.

    python -m orchestrator.kat_check --run-dir data/raw/e1/<board>/<lib>/<c>/<stamp>_kat_<impl>_fw<fw>
    python -m orchestrator.kat_check --log some_kat_output.txt --seed 1 --vectors 10 --msg-bytes 59

Writes kat.json into the run directory (with --run-dir): per algorithm the
vectors and items checked, mismatches (item, vector, board value, reference
value), and the reference command and binary SHA-256.

Exit status: 0 every line matches and every check is ok; 1 a mismatch, a
failed check or a missing algorithm; 2 no KAT lines.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALL = ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024", "ML-DSA-44", "ML-DSA-65", "ML-DSA-87"]
FRODO = ["FrodoKEM-640-SHAKE", "FrodoKEM-976-SHAKE", "eFrodoKEM-640-SHAKE", "eFrodoKEM-976-SHAKE"]
REF_BIN = ROOT / "build" / "harness" / ("host-pqclean-" + "+".join(a.lower() for a in ALL)) / "harness_host"


def ref_build(algs: list[str]) -> tuple[list[str], Path, dict[str, str]]:
    """(make arguments, host binary, reference lib/impl) for the algorithms of one KAT run: PQClean clean for
    ML-KEM / ML-DSA, the FrodoKEM reference implementation for its one set."""
    frodo = [a for a in algs if a in FRODO]
    if not frodo:
        return ["LIB=pqclean", f"ALGS={' '.join(ALL)}"], REF_BIN, {"lib": "pqclean", "impl": "pqclean_c"}
    if len(frodo) != 1 or len(algs) != 1:
        raise SystemExit(f"kat_check: a FrodoKEM image holds one set, this run has {algs}")
    binary = ROOT / "build" / "harness" / f"host-frodokem-{frodo[0].lower()}" / "harness_host"
    return ["LIB=frodokem", f"ALGS={frodo[0]}"], binary, {"lib": "frodokem", "impl": "fast_generic"}


def parse(text: str) -> dict[tuple[str, int, str], str]:
    """(alg, vector, item) -> value, and the impl under the key (alg, -1, "impl"), from the lines after the
    last #kat_header: a capture can begin with lines of the image flashed before (OpenOCD's reset lets
    it run for a moment while the port is already open)."""
    out: dict[tuple[str, int, str], str] = {}
    lines = text.splitlines()
    # the header may be glued to a fragment of the previous image's last line ("##kat_header", "...b#kat_header")
    heads = [i for i, l in enumerate(lines) if "#kat_header," in l]
    for line in lines[heads[-1] + 1:] if heads else lines:
        line = line.strip("\x00\r ")
        if not line.startswith("#kat,"):
            continue
        parts = line.split(",")
        if len(parts) != 6:
            continue
        _, alg, impl, k, item, value = parts
        out[(alg, int(k), item)] = value
        out.setdefault((alg, -1, "impl"), impl)
    return out


def reference(algs: list[str], seed: int, vectors: int, msg_bytes: int) -> tuple[dict, list[str], str, dict]:
    make, binary, which = ref_build(algs)
    subprocess.run(["make", "-s", "-C", str(ROOT / "firmware" / "harness"), *make, "host"], check=True,
                   capture_output=True)
    cmd = [str(binary), "--kat", str(vectors), "--seed", str(seed), "--msg-bytes", str(msg_bytes), *algs]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    return parse(out), cmd, hashlib.sha256(binary.read_bytes()).hexdigest(), which


def compare(board: dict, ref: dict, algs: list[str]) -> dict:
    res: dict = {"algs": {}, "ok": True}
    for alg in algs:
        mine = {k: v for k, v in board.items() if k[0] == alg and k[1] >= 0}
        theirs = {k: v for k, v in ref.items() if k[0] == alg and k[1] >= 0}
        unsupported = mine.get((alg, 0, "setup")) == "unsupported"
        mism = [{"vector": k[1], "item": k[2], "board": mine.get(k), "reference": v}
                for k, v in sorted(theirs.items()) if mine.get(k) != v]
        failed = [{"vector": k[1], "item": k[2]} for k, v in sorted(mine.items()) if v == "fail"]
        entry = {"impl": board.get((alg, -1, "impl"), ""), "vectors": len({k[1] for k in mine}),
                 "items_checked": len(theirs), "mismatches": mism, "failed_checks": failed,
                 "unsupported": unsupported}
        entry["ok"] = not unsupported and bool(theirs) and not mism and not failed
        res["algs"][alg] = entry
        res["ok"] = res["ok"] and entry["ok"]
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", type=Path, help="a KAT run directory (serial.csv and manifest-to-be)")
    ap.add_argument("--log", type=Path, help="any file with #kat lines (no kat.json written)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--vectors", type=int, default=10)
    ap.add_argument("--msg-bytes", type=int, default=59)
    a = ap.parse_args(argv)
    if (a.run_dir is None) == (a.log is None):
        ap.error("give --run-dir or --log")
    src = a.log if a.log is not None else a.run_dir / "serial.csv"
    board = parse(src.read_text(errors="replace"))
    if not board:
        print(f"kat_check: no #kat lines in {src}", file=sys.stderr)
        return 2
    algs = [alg for alg in ALL + FRODO if any(k[0] == alg for k in board)]
    ref, cmd, sha, which = reference(algs, a.seed, a.vectors, a.msg_bytes)
    res = compare(board, ref, algs)
    res.update({"seed": a.seed, "vectors": a.vectors, "msg_bytes": a.msg_bytes,
                "reference": {**which, "command": " ".join(
                    str(Path(c).relative_to(ROOT)) if c.startswith(str(ROOT)) else c for c in cmd), "sha256": sha}})
    for alg, e in res["algs"].items():
        print(f"kat_check: {alg} {e['impl'] or '-'}: {'ok' if e['ok'] else 'FAIL'} ({e['items_checked']} items, "
              f"{len(e['mismatches'])} mismatches, {len(e['failed_checks'])} failed checks"
              f"{', unsupported' if e['unsupported'] else ''})")
    if a.run_dir is not None:
        (a.run_dir / "kat.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
