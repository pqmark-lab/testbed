"""Convert pqm4 benchmark output into harness CSV schema v2 rows.

Input: a raw run directory written by `scripts/e1_l4r5zi.sh pqm4 ...`, i.e.
pqm4's own `benchmarks/{speed,stack,size}/<type>/<scheme>/<impl>/<file>`
tree copied under data/raw/. Output (--out-dir; default runs/parse_pqm4/<run>[+n]/,
git-ignored; the committed tables in data/processed/e1/ are rewritten only with
--out-dir data/processed/e1 --overwrite and every pqm4 run of that commit):

  <board>_pqm4_<commit>.csv        schema v2 rows, one per measured operation
  <board>_pqm4_<commit>_size.csv   code size per implementation (not per op)

    python -m orchestrator.parse_pqm4 data/raw/e1/l4r5zi/pqm4/<commit>/<run> [...]
        [--board l4r5zi] [--out-dir DIR] [--overwrite]

How pqm4 output maps onto the schema (also in orchestrator/schema.md):
  fw       "pqm4-<commit>": pqm4's own firmware produced the row
  seed     empty: pqm4's randombytes() reads the hardware TRNG
  counter  "pqm4_systick": SysTick on HCLK plus an overflow interrupt,
           core cycles, no wrap (counter_wraps = 0)
  elapsed  from speed runs; empty on stack-run rows
  stack_bytes  from stack runs; empty on speed-run rows
  msg_bytes    59 for sign/verify (MLEN in mupq/crypto_sign/{speed,stack}.c)
  op       pqm4's crypto_sign is reported as `sign`, crypto_sign_open as
           `verify` (attached signatures, unlike the harness)
  status   ok, or mismatch if the binary printed ERROR
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HEADER = ("schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,"
          "stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status").split(",")

PQM4_MLEN = 59

# FIPS 203 / 204 sizes and NIST categories of the schemes we convert.
SCHEMES = {
    "ml-kem-512": dict(alg="ML-KEM-512", level=1, pk=800, sk=1632, ct=768, sig=0),
    "ml-kem-768": dict(alg="ML-KEM-768", level=3, pk=1184, sk=2400, ct=1088, sig=0),
    "ml-kem-1024": dict(alg="ML-KEM-1024", level=5, pk=1568, sk=3168, ct=1568, sig=0),
    "ml-dsa-44": dict(alg="ML-DSA-44", level=2, pk=1312, sk=2560, ct=0, sig=2420),
    "ml-dsa-65": dict(alg="ML-DSA-65", level=3, pk=1952, sk=4032, ct=0, sig=3309),
    "ml-dsa-87": dict(alg="ML-DSA-87", level=5, pk=2592, sk=4896, ct=0, sig=4627),
}

OPS = {"keypair": "keypair", "encaps": "encaps", "decaps": "decaps", "sign": "sign", "verify": "verify"}
_RESULT = re.compile(r"^(keypair|encaps|decaps|sign|verify) (cycles|stack usage):\s*\n\s*(\d+)\s*$", re.M)


@dataclass(frozen=True)
class Measurement:
    op: str
    kind: str   # "speed" or "stack"
    value: int


def parse_output(text: str) -> tuple[list[Measurement], bool]:
    """Measurements in one pqm4 output, and whether it reported an error."""
    text = text.replace("\r\n", "\n")
    out = [Measurement(OPS[m.group(1)], "speed" if m.group(2) == "cycles" else "stack", int(m.group(3)))
           for m in _RESULT.finditer(text)]
    return out, "ERROR" in text


def parse_size(text: str) -> dict[str, int]:
    vals = dict(re.findall(r"^\.(text|data|bss|total) bytes:\s*\n\s*(\d+)", text.replace("\r\n", "\n"), re.M))
    return {k: int(v) for k, v in vals.items()}


def _iteration(path: Path) -> int:
    m = re.search(r"_(\d+)$", path.name)
    return int(m.group(1)) if m else 0


def convert_run(run_dir: Path, board: str) -> tuple[str, list[dict[str, object]], list[dict[str, object]]]:
    manifest = json.loads((run_dir / "manifest.json").read_text())
    commit = manifest["libs"]["pqm4"]["commit"][:12]
    rows: list[dict[str, object]] = []
    sizes: list[dict[str, object]] = []
    bench = run_dir / "benchmarks"
    for kind in ("speed", "stack"):
        for path in sorted((bench / kind).glob("*/*/*/*"), key=lambda p: (p.parent, _iteration(p))):
            _, scheme, impl = path.parent.parts[-3:]
            info = SCHEMES.get(scheme)
            if info is None:
                continue
            measurements, error = parse_output(path.read_text(errors="replace"))
            for m in measurements:
                is_sig = m.op in ("sign", "verify")
                rows.append({
                    "schema": 2, "board": board, "fw": f"pqm4-{commit}", "lib": "pqm4", "lib_commit": commit,
                    "impl": impl, "alg": info["alg"], "level": info["level"], "op": m.op,
                    "iter": _iteration(path) if kind == "speed" else 0, "seed": "",
                    "counter": "pqm4_systick",
                    "elapsed": m.value if kind == "speed" else "",
                    "counter_wraps": 0,
                    "stack_bytes": m.value if kind == "stack" else "",
                    "pk_bytes": info["pk"], "sk_bytes": info["sk"], "ct_bytes": info["ct"],
                    "sig_bytes": info["sig"], "msg_bytes": PQM4_MLEN if is_sig else 0,
                    "rc": 1 if error else 0, "status": "mismatch" if error else "ok",
                })
    for path in sorted((bench / "size").glob("*/*/*/*")):
        _, scheme, impl = path.parent.parts[-3:]
        if scheme in SCHEMES:
            sizes.append({"board": board, "lib": "pqm4", "lib_commit": commit, "impl": impl,
                          "alg": SCHEMES[scheme]["alg"], **parse_size(path.read_text())})
    return commit, rows, sizes


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dirs", type=Path, nargs="+")
    ap.add_argument("--board", default="l4r5zi")
    ap.add_argument("--out-dir", type=Path, help="default: runs/parse_pqm4/<run>[+n]/ (git-ignored)")
    ap.add_argument("--overwrite", action="store_true", help="allow replacing committed tables")
    args = ap.parse_args(argv)
    from orchestrator.outputs import default_out_dir, refuse_tracked
    if args.out_dir is None:
        args.out_dir = default_out_dir("parse_pqm4", args.run_dirs)

    by_commit: dict[str, tuple[list[dict[str, object]], list[dict[str, object]]]] = {}
    for run_dir in args.run_dirs:
        commit, rows, sizes = convert_run(run_dir, args.board)
        acc = by_commit.setdefault(commit, ([], []))
        acc[0].extend(rows)
        acc[1].extend(sizes)
    outs = [args.out_dir / f"{args.board}_pqm4_{c}{sfx}.csv" for c in by_commit for sfx in ("", "_size")]
    if refuse_tracked(outs, args.overwrite, "parse_pqm4"):
        return 2
    for commit, (rows, sizes) in by_commit.items():
        out = args.out_dir / f"{args.board}_pqm4_{commit}.csv"
        write_csv(out, HEADER, rows)
        print(f"parse_pqm4: {len(rows)} rows -> {out}")
        if sizes:
            sout = args.out_dir / f"{args.board}_pqm4_{commit}_size.csv"
            write_csv(sout, ["board", "lib", "lib_commit", "impl", "alg", "text", "data", "bss", "total"], sizes)
            print(f"parse_pqm4: {len(sizes)} size rows -> {sout}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
