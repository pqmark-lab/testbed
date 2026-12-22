"""Where derived tables go when no output is named, and the guard on committed ones.

Tools that derive tables from runs (parse_pqm4, e2_summary) used to write
into data/processed/ by default, so a command run on one new run silently
replaced a committed table built from many (a review, 2026-10-21). Now:

* without --out-dir they write to runs/<tool>/<run-name>/ (git-ignored),
  named after the inputs;
* writing over a git-tracked file needs --overwrite. Regenerating a
  committed table means passing its full input set (e2_summary:
  --inputs-from the committed JSON) and --overwrite.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_name(inputs: list[Path]) -> str:
    """<first input's run directory>[+<n more>]."""
    first = inputs[0]
    name = first.name if first.is_dir() else first.parent.name
    return name + (f"+{len(inputs) - 1}" if len(inputs) > 1 else "")


def default_out_dir(tool: str, inputs: list[Path]) -> Path:
    return ROOT / "runs" / tool / run_name(inputs)


def tracked(path: Path) -> bool:
    """True if git tracks `path` (in this repository)."""
    try:
        rel = path.resolve().relative_to(ROOT)
    except ValueError:
        return False
    r = subprocess.run(["git", "ls-files", "--error-unmatch", str(rel)], cwd=ROOT, capture_output=True)
    return r.returncode == 0


def refuse_tracked(paths: list[Path], overwrite: bool, tool: str) -> bool:
    """Print why and return True if any of `paths` is committed and --overwrite was not given."""
    hit = [p for p in paths if p.exists() and tracked(p)]
    if hit and not overwrite:
        import sys
        print(f"{tool}: refusing to overwrite committed {', '.join(str(p) for p in hit)}; pass --overwrite "
              f"(with the full input set) or name another --out-dir", file=sys.stderr)
        return True
    return False
