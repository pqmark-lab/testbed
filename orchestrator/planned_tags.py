"""The tags each E2 campaign run's campaign planned, as a table: data/processed/e2/planned_tags.csv (run_id, tags).

e2_summary fills a run's missing tags from its campaign file as it was at the run's commit (campaign_file, through git
history). A tree without that history (the public release copy, a fresh repository) reads this table instead (the
decision of 2026-12-09 09:00 ET, ruling 2). The table is built from the campaign files at the runs' commits, so it is the
check: no tag is added (ruling 6 of 2026-12-12; until then the run's tags carried campaign_file_unchecked). The table
is generated here, where the history is, and is checked fresh like every derived file.

    python -m orchestrator.planned_tags            # write the table
    python -m orchestrator.planned_tags --check    # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "e2" / "planned_tags.csv"
UNCHECKED = "campaign_file_unchecked"


def history(commit: str) -> bool:
    """True when this tree's git history holds the commit."""
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True)
    return r.returncode == 0


class NoHistory(Exception):
    pass


def build() -> str:
    """The table, from the campaign files at the runs' commits; NoHistory if any commit is missing (never a partial
    table: in a tree without history the committed table stays as it is)."""
    from orchestrator import e2_summary as es
    rows = []
    for m in sorted((ROOT / "data" / "raw" / "e2").rglob("manifest.json")):
        c = json.loads(m.read_text()).get("campaign") or {}
        if "commit" not in c or not m.with_name("e2.csv").exists():
            continue
        if not history(c["commit"]):
            raise NoHistory(f"no history for {c['commit'][:7]} ({m.parent.name})")
        try:
            t = es.planned_tags(c["commit"], c["campaign"], c["file_sha256"])[int(c["run_id"].rsplit("-", 1)[1])]
        except (subprocess.CalledProcessError, SystemExit, IndexError, ValueError):
            continue  # a run whose campaign file is not found at its commit is not a campaign run (e2_resume_check)
        rows.append((m.parent.name, t))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["run_id", "tags"])
    w.writerows(rows)
    return buf.getvalue()


def lookup(run_dir_name: str) -> str | None:
    """The planned tags of a run directory: its row, or (a run read whole, named without its segment, as the index's
    check reads a run) its first segment's row; the table is keyed by segment directory."""
    if not OUT.exists():
        return None
    with OUT.open(newline="") as f:
        rows = {r["run_id"]: r["tags"] for r in csv.DictReader(f)}
    if run_dir_name in rows:
        return rows[run_dir_name]
    return rows.get(f"{run_dir_name}-s00")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    try:
        text = build()
    except NoHistory as e:
        print(f"planned_tags: allowed-skip: {e}; the table is generated where the history is, and kept as committed")
        return 0
    if a.check:
        ok = OUT.exists() and OUT.read_text() == text
        print(f"planned_tags: {'up to date' if ok else 'STALE'}")
        return 0 if ok else 1
    OUT.write_text(text)
    print(f"planned_tags: {OUT.relative_to(ROOT)} ({text.count(chr(10)) - 1} runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
