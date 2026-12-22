"""Rows the parsers drop, listed by run (the exclusion is in the data, not in
a script's stderr). Every harness capture under data/raw/e1 and data/raw/r1 is read as e1_summary reads it (from its
last header); a row is listed when it holds a NUL or an undecodable byte (noise), has a field count other than the
header's (fields), fails its CRC (crc, schema 5+), or names an algorithm
that is not among its run's manifest algorithms (alg; the decision of 2026-12-13). Written to data/dropped_rows.csv: run, line, kind.

    python -m orchestrator.dropped_rows            # regenerate data/dropped_rows.csv
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from orchestrator import rows as rows_check
from orchestrator.e1_summary import HEADER, from_header

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "dropped_rows.csv"


def dropped(ser: Path) -> list[tuple[int, str]]:
    """(line number in the file, kind) of each dropped row of one capture."""
    lines = ser.read_bytes().decode("utf-8", errors="replace").splitlines()
    starts = [i for i, l in enumerate(lines) if HEADER in l]
    if not starts:
        return []
    first = starts[-1]
    body = from_header(lines)
    width = body[0].count(",")
    hdr = body[0].strip().split(",")
    ai = hdr.index("alg") if "alg" in hdr else None
    man = ser.parent / "manifest.json"
    algs = set((json.loads(man.read_text()).get("algs") or []) if man.exists() else [])
    out = []
    for k, l in enumerate(body[1:], first + 2):
        if not l.strip() or l.startswith("#"):
            continue
        if "\0" in l or "�" in l:
            out.append((k, "noise"))
        elif l.count(",") != width:
            out.append((k, "fields"))
        elif not rows_check.row_ok(l):
            out.append((k, "crc"))
        elif algs and ai is not None and l.split(",")[ai] and l.split(",")[ai] not in algs:
            out.append((k, "alg"))
    return out


def table(root: Path = ROOT) -> list[list[str]]:
    rows = []
    for ser in sorted((root / "data" / "raw").glob("e1/**/serial.csv")) + sorted((root / "data" / "raw").glob("r1/**/serial.csv")):
        for line, kind in dropped(ser):
            rows.append([str(ser.parent.relative_to(root)), str(line), kind])
    return rows


def main(argv: list[str] | None = None) -> int:
    rows = table()
    with OUT.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["run", "line", "kind"])
        w.writerows(rows)
    print(f"dropped_rows: {len(rows)} rows -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
