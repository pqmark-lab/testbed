"""Largest handshake flight per cell, side, cookie and MTU, from the emulator's frame logs (2026-10-23).

The RTO collapse check (emulator.profile.rto_collapse) asks whether a side's
retransmission timer fires while its own largest flight is still being
serialised. This module measures that flight on the link. Per trial (cut at
the trial markers, stage 9 runs only), the offered datagrams before the
client's first Finished (--finished-bytes) split into runs of one direction.
A retransmission repeats the flight's datagram lengths, so one copy of a run
is its shortest period: the smallest p with len[i] == len[i mod p] for every
datagram of the run (a run with no repeat is one copy). A side's flight in
that trial is its largest one-copy run, in bytes; the table keeps the most
common value over the trials of every run of that cell, cookie and MTU (ties
to the larger), with its count.

    python -m orchestrator.e2_flight_size --run RUN ... --out data/processed/e2/e2_flight_size.csv
    python -m orchestrator.e2_flight_size --lookup b on 256 server   # prints the bytes, or nothing

Columns: cell, cookie, mtu, side (client | server), bytes, datagrams,
trials (with that value), of (trials measured), runs.
"""

from __future__ import annotations

import argparse
import collections
import csv
import sys
from pathlib import Path

from orchestrator import e2_link as el

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "data" / "processed" / "e2" / "e2_flight_size.csv"
COLUMNS = ["cell", "cookie", "mtu", "side", "bytes", "datagrams", "trials", "of", "runs"]


def one_copy(lengths: list[int]) -> list[int]:
    """The shortest period of a run of datagram lengths (the whole run if it never repeats)."""
    for p in range(1, len(lengths)):
        if all(n == lengths[i % p] for i, n in enumerate(lengths)):
            return lengths[:p]
    return lengths


def largest_flights(fr: list[tuple[float, str, int, str, float]], finished_bytes: int) -> dict[str, list[int]]:
    """Per side, the largest one-copy run before the client's first Finished."""
    runs: list[tuple[str, list[int]]] = []
    for t, d, n, a, q in fr:
        if d == el.UP and n == finished_bytes:
            break
        if runs and runs[-1][0] == d:
            runs[-1][1].append(n)
        else:
            runs.append((d, [n]))
    out: dict[str, list[int]] = {}
    for d, lengths in runs:
        side = "client" if d == el.UP else "server"
        c = one_copy(lengths)
        if sum(c) > sum(out.get(side, [])):
            out[side] = c
    return out


def run_flights(run: Path, finished_bytes: int) -> tuple[tuple[str, str, str], list[dict[str, list[int]]]] | None:
    if not (run / "e2.csv").exists() or not (run / "link.csv").exists():
        return None  # not a handshake run (e.g. e2_prim), or no link log
    e2 = el.read_csv(run / "e2.csv")
    if not e2:
        return None
    frames = el.read_csv(run / "link.csv")
    starts = [i for i, f in enumerate(frames) if f["action"] == "trial_start"] + [len(frames)]
    if len(starts) < 2:
        return None  # before stage 9: no trial markers
    key = (e2[0]["cell"], e2[0].get("cookie", ""), e2[0]["mtu"])
    trials = []
    for i0, i1 in zip(starts, starts[1:]):
        fr = el.as_frames([f for f in frames[i0 + 1:i1] if f["action"] not in el.NOT_TRAFFIC])
        if fr:
            trials.append(largest_flights(fr, finished_bytes))
    return key, trials


def table(runs: list[Path], finished_bytes: int) -> list[dict[str, object]]:
    seen: dict[tuple[str, str, str, str], collections.Counter] = collections.defaultdict(collections.Counter)
    nruns: collections.Counter = collections.Counter()
    for run in runs:
        got = run_flights(run, finished_bytes)
        if got is None:
            continue
        key, trials = got
        nruns[key] += 1
        for tr in trials:
            for side, c in tr.items():
                seen[(*key, side)][(sum(c), len(c))] += 1
    rows = []
    for (cell, cookie, mtu, side), cnt in sorted(seen.items()):
        (b, dg), k = max(cnt.items(), key=lambda kv: (kv[1], kv[0][0]))
        rows.append({"cell": cell, "cookie": cookie, "mtu": mtu, "side": side, "bytes": b, "datagrams": dg,
                     "trials": k, "of": sum(cnt.values()), "runs": nruns[(cell, cookie, mtu)]})
    return rows


def lookup(cell: str, cookie: str, mtu: int, side: str, path: Path = TABLE) -> int | None:
    """The measured largest flight of one side, or None when that cell, cookie and MTU were not measured."""
    if not path.exists():
        return None
    for r in el.read_csv(path):
        if (r["cell"], r["cookie"], r["mtu"], r["side"]) == (cell, cookie, str(mtu), side):
            return int(r["bytes"])
    return None


def recorded(raw: Path | None = None) -> list[dict]:
    """The flight sizes each E2 run in data/raw ran with: per segment with an emulator record
    (link.csv.meta.json, flight_check), its cell (the client build's CELL=), cookie (the ground's --cookie, default on)
    and MTU (the emulator's --mtu), and per side the bytes. The runner set them from this table at run time, so this is
    the release's own record of the table's values (the decision of 2026-12-13, condition 1)."""
    import json
    import re
    raw = raw or ROOT / "data" / "raw" / "e2"
    out = []
    for meta in sorted(raw.rglob("link.csv.meta.json")):
        m = json.loads(meta.read_text())
        man = meta.parent / "manifest.json"
        if not m.get("flight_check") or not man.exists():
            continue
        cmds = " ".join(json.loads(man.read_text()).get("commands") or [])
        cell = re.search(r"\bCELL=(\w+)", cmds)
        argv = m.get("argv") or []
        mtu = argv[argv.index("--mtu") + 1] if "--mtu" in argv else None
        cookie = re.search(r"--cookie (on|off)\b", cmds)
        if not cell or not mtu:
            continue
        for f in m["flight_check"]:
            out.append({"segment": meta.parent.name, "cell": cell.group(1), "cookie": cookie.group(1) if cookie else "on",
                        "mtu": str(mtu), "side": f["side"], "bytes": int(f["flight_bytes"])})
    return out


def crosscheck(path: Path = TABLE, raw: Path | None = None) -> tuple[list[dict], list[dict], list[tuple]]:
    """(agree, differ, uncovered): the recorded flights that equal the table's value, those that do not (or that the
    table lacks), and the table's (cell, cookie, mtu, side) keys no run in `raw` recorded."""
    rec = recorded(raw)
    agree, differ = [], []
    for r in rec:
        t = lookup(r["cell"], r["cookie"], int(r["mtu"]), r["side"], path)
        (agree if t == r["bytes"] else differ).append({**r, "table": t})
    seen = {(r["cell"], r["cookie"], r["mtu"], r["side"]) for r in rec}
    keys = [(r["cell"], r["cookie"], r["mtu"], r["side"]) for r in el.read_csv(path)] if path.exists() else []
    return agree, differ, [k for k in keys if k not in seen]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, action="append", default=[])
    ap.add_argument("--out", type=Path, default=TABLE)
    ap.add_argument("--finished-bytes", type=int, default=82)
    ap.add_argument("--lookup", nargs=4, metavar=("CELL", "COOKIE", "MTU", "SIDE"))
    ap.add_argument("--crosscheck", action="store_true", help="compare the table with the flights the runs in "
                    "data/raw recorded; exit 1 if any differs")
    args = ap.parse_args(argv)
    if args.lookup:
        cell, cookie, mtu, side = args.lookup
        b = lookup(cell, cookie, int(mtu), side, args.out)
        if b is not None:
            print(b)
        return 0
    if args.crosscheck:
        agree, differ, uncovered = crosscheck(args.out)
        keys = collections.Counter((r["cell"], r["cookie"], r["mtu"], r["side"]) for r in agree)
        for k, n in sorted(keys.items()):
            print(f"agree    cell {k[0]} cookie {k[1]} MTU {k[2]} {k[3]}: {n} run segment(s)")
        for r in differ:
            print(f"DIFFER   {r['segment']}: cell {r['cell']} cookie {r['cookie']} MTU {r['mtu']} {r['side']}: "
                  f"recorded {r['bytes']} B, table {r['table']}")
        for k in uncovered:
            print(f"no run   cell {k[0]} cookie {k[1]} MTU {k[2]} {k[3]}")
        print(f"e2_flight_size: {len(agree)} recorded flights agree, {len(differ)} differ, "
              f"{len(uncovered)} table rows without a run")
        return 1 if differ else 0
    if not args.run:
        ap.error("give --run, --lookup or --crosscheck")
    rows = table(args.run, args.finished_bytes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"e2_flight_size: {len(rows)} rows from {len(args.run)} runs -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
