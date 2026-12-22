"""ML-DSA signing attempts of an E1 harness run, by host replay, checked per iteration.

The harness times sign as one call and does not count the rejection loop's
attempts. They are a pure function of the run's seed, so this replays every
ML-DSA set of the run on the host (firmware/harness/replay/mldsa_attempts.c:
mldsa-native's deterministic internal API with its FINISH hook, fed the bytes
the harness drew) and keeps an iteration's attempt count only when the replayed
signature's FNV-1a 64 equals the board row's out_fnv64 (harness schema >= 4).
PQClean and mldsa-native sign identically from the same bytes; the per-iteration
check is what shows it for each run.

Writes into the run directory, before its manifest is written (scripts/e1_harness.sh):
  attempts.csv   alg,iter,attempts,board_fnv64,replay_fnv64,match
                 match: yes | no | no_board_digest (sign row not ok)
  attempts.json  per alg: n, matched, mean_attempts (matched rows), the replay
                 command, its binary's sha256 and the mldsa-native commit

    python -m orchestrator.e1_attempts --run-dir data/raw/e1/<board>/<lib>/<c>/<run>

Exit status: 0 all iterations matched (or no ML-DSA sign rows), 1 a mismatch,
2 no usable capture.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from orchestrator import e1_summary

ROOT = Path(__file__).resolve().parents[1]
LIBS = ROOT / "libs"


def read_capture(run: Path) -> list[dict[str, str]]:
    """Harness rows of the run's serial.csv (from its header on; '#' trailers skipped)."""
    lines = e1_summary.from_header((run / "serial.csv").read_text(errors="replace").splitlines())
    if lines is None:
        return []
    return list(csv.DictReader([l for l in lines if l.strip() and not l.startswith("#")]))


def sign_rows(rows: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    """ML-DSA sign rows by alg, in iteration order."""
    out: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        if r["op"] == "sign" and r["alg"].startswith("ML-DSA-"):
            out[r["alg"]].append(r)
    return {a: sorted(v, key=lambda r: int(r["iter"])) for a, v in out.items()}


def replay_bin(param_set: str, libs: Path = LIBS) -> Path:
    """Build (make replay) and return the replay binary of one ML-DSA set."""
    subprocess.run(["make", "-s", "-C", str(ROOT / "firmware" / "harness"), "replay", f"REPLAY_SET={param_set}",
                    f"LIBS={libs}"], check=True, stdout=subprocess.DEVNULL)
    return ROOT / "build" / "harness" / f"replay-ml-dsa-{param_set}" / "mldsa_attempts"


def replay(binary: Path, seed: str, iterations: int, msg_bytes: str) -> tuple[list[str], dict[int, tuple[int, str]]]:
    cmd = [str(binary), "--seed", seed, "--iterations", str(iterations), "--msg-bytes", msg_bytes]
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    got = {int(r["iter"]): (int(r["attempts"]), r["sig_fnv64"]) for r in csv.DictReader(out.splitlines())}
    return cmd, got


def compare(rows: list[dict[str, str]], got: dict[int, tuple[int, str]]) -> list[dict[str, object]]:
    out = []
    for r in rows:
        i = int(r["iter"])
        att, fnv = got[i]
        board = r.get("out_fnv64", "")
        match = "no_board_digest" if r["status"] != "ok" or not board else ("yes" if board == fnv else "no")
        out.append({"alg": r["alg"], "iter": i, "attempts": att, "board_fnv64": board, "replay_fnv64": fnv,
                    "match": match})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--libs", type=Path, default=LIBS, help="submodule root (default libs/)")
    ap.add_argument("--out-dir", type=Path, help="where attempts.csv / attempts.json go (default: the run "
                    "directory; for a run in data/raw whose own replay failed: "
                    "data/processed/e1/attempts/<run>/, which e1_summary reads)")
    args = ap.parse_args(argv)
    if not (args.run_dir / "serial.csv").exists():
        print(f"e1_attempts: {args.run_dir}: no serial.csv", file=sys.stderr)
        return 2
    by_alg = sign_rows(read_capture(args.run_dir))
    if not by_alg:
        print(f"e1_attempts: {args.run_dir}: no ML-DSA sign rows, nothing to replay")
        return 0
    if any("out_fnv64" not in v[0] for v in by_alg.values()):
        print(f"e1_attempts: {args.run_dir}: capture has no out_fnv64 (harness schema < 4)", file=sys.stderr)
        return 2
    table: list[dict[str, object]] = []
    meta: dict[str, object] = {"mldsa_native_commit": subprocess.run(
        ["git", "-C", str(args.libs / "mldsa-native"), "rev-parse", "HEAD"], check=True, capture_output=True,
        text=True).stdout.strip(), "algs": {}}
    for alg, rows in sorted(by_alg.items()):
        seeds, msgs = {r["seed"] for r in rows}, {r["msg_bytes"] for r in rows}
        if len(seeds) != 1 or len(msgs) != 1:
            print(f"e1_attempts: {alg}: several seeds or message lengths in one run", file=sys.stderr)
            return 2
        binary = replay_bin(alg.rsplit("-", 1)[1], args.libs)
        cmd, got = replay(binary, seeds.pop(), max(int(r["iter"]) for r in rows) + 1, msgs.pop())
        part = compare(rows, got)
        ok = [p["attempts"] for p in part if p["match"] == "yes"]
        meta["algs"][alg] = {
            "n": len(part), "matched": len(ok),
            "mismatched": sum(p["match"] == "no" for p in part),
            "no_board_digest": sum(p["match"] == "no_board_digest" for p in part),
            "mean_attempts": sum(ok) / len(ok) if ok else None,
            "command": " ".join([str(Path(cmd[0]).relative_to(ROOT))] + cmd[1:]),
            "replay_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        }
        table += part
    out = args.out_dir or args.run_dir
    if args.out_dir:  # recovered outside the run directory: name the capture it replays
        meta["recovered_from"] = {"run_dir": str(args.run_dir), "serial_sha256": hashlib.sha256(
            (args.run_dir / "serial.csv").read_bytes()).hexdigest()}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "attempts.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    (out / "attempts.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    bad = sum(a["mismatched"] for a in meta["algs"].values())
    for alg, a in meta["algs"].items():
        mean = f"{a['mean_attempts']:.3f}" if a["mean_attempts"] is not None else "-"
        print(f"e1_attempts: {alg}: {a['matched']}/{a['n']} signatures match the replay, mean attempts {mean}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
