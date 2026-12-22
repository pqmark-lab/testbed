"""The qualification rule's answers as data (the decision of 2026-12-12 09:45 ET, ruling 1(a)): what the public tree reads
where orchestrator/qualification.py, the quality system, is absent.

The rule (orchestrator/qualification.py) asks the registry as it was at a run's firmware commit, with `git show` and
`git merge-base`: a tree without the history cannot answer it. Its answer per (commit, component) is a recorded fact, so
it is written here as a table, data/processed/qualified_at.csv:

    commit,component,status          status: qualified | unqualified | no_claim (an entry without a `qualified` field)

one line for every component in the registry at every commit a run in data/raw was built at; a component missing at a
commit has no line and counts as not qualified, as in the rule. With qualification.py present every answer comes from it
(behaviour here unchanged); without it, from the table, and a commit the table does not list is refused, never guessed.

    python -m orchestrator.qualified_at            # write the table (needs orchestrator/qualification.py and git history)
"""

from __future__ import annotations

import csv
import functools
import json
import sys
from pathlib import Path

from orchestrator.optional import optional

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "data" / "processed" / "qualified_at.csv"
FIELDS = ("commit", "component", "status")


class NotInTable(Exception):
    pass


def e1_parts(board: str, lib: str, impl: str) -> list[tuple[str, ...]]:
    """The components an E1 row depends on: its library's implementation and its board (qualification.e1_parts)."""
    return [("libraries", lib, "impls", impl), ("boards", board)]


def _components(reg: dict) -> list[tuple[str, ...]]:
    out = []
    for kind, entries in reg.items():
        for name, e in (entries or {}).items():
            if not isinstance(e, dict):
                continue
            out.append((kind, name))
            if kind == "libraries":
                out += [(kind, name, "impls", i) for i, v in (e.get("impls") or {}).items() if isinstance(v, dict)]
    return out


def run_commits(raw: Path = ROOT / "data" / "raw") -> list[str]:
    """Every firmware commit a run in data/raw was built at (its manifest's campaign.commit)."""
    out = set()
    for m in raw.rglob("manifest.json"):
        c = (json.loads(m.read_text()).get("campaign") or {}).get("commit")
        if c:
            out.add(str(c))
    return sorted(out)


def rows(commits: list[str]) -> list[dict[str, str]]:
    q = optional("qualification")
    if q is None:
        raise SystemExit("qualified_at: the table is written where orchestrator/qualification.py and the history are")
    out = []
    for c in commits:
        for path in _components(q.registry_at(c)):
            e = q.registry_at(c)
            for k in path:
                e = e.get(k)
            status = "no_claim" if "qualified" not in e else ("unqualified" if q.unqualified_at(c, [path]) else "qualified")
            out.append({"commit": c, "component": "/".join(path), "status": status})
    return out


def e2_rows(raw: Path = ROOT / "data" / "raw" / "e2") -> list[dict[str, str]]:
    """The E2 summary's rule (e2_summary.qualified: a wolfSSL stack with qualified_since counts for a run whose fw
    descends from that commit), answered with git here and recorded per E2 fw id, so that a tree without the history
    reads the same answer (ruling 6 of 2026-12-12): component e2_since/wolfssl/<crypto>, qualified or unqualified."""
    import csv as _csv
    from orchestrator import e2_summary as es
    impls = {k: v["qualified_since"] for k, v in es._registry().libraries["wolfssl"]["impls"].items()
             if isinstance(v, dict) and v.get("qualified_since")}
    fws = set()
    for e in raw.rglob("e2.csv"):
        with e.open(newline="") as fh:
            fws |= {r["fw"].split("-")[0] for r in _csv.DictReader(fh) if r.get("fw")}
    return [{"commit": fw, "component": f"e2_since/wolfssl/{crypto}",
             "status": "qualified" if es._descends(fw, since) else "unqualified"}
            for fw in sorted(fws) for crypto, since in sorted(impls.items())]


def write(path: Path = TABLE) -> int:
    r = rows(run_commits()) + e2_rows()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(r)
    return len(r)


@functools.cache
def _table(path: Path = TABLE) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    with path.open(newline="") as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r["commit"], {})[r["component"]] = r["status"]
    return out


def unqualified_at(commit: str, parts: list[tuple[str, ...]]) -> list[str]:
    """qualification.unqualified_at where it is present; else the same answer read from the table."""
    q = optional("qualification")
    if q is not None:
        return q.unqualified_at(commit, parts)
    return table_unqualified(commit, parts)


def table_unqualified(commit: str, parts: list[tuple[str, ...]]) -> list[str]:
    """The table's answer alone. `commit` may be an abbreviation (a run's 12-hex fw id) that names one commit of the
    table; none or several is NotInTable, never a guess."""
    t = _table()
    if commit not in t:
        hits = [c for c in t if c.startswith(commit.split("-")[0])] if len(commit) >= 7 else []
        if len(hits) != 1:
            raise NotInTable(f"qualified_at: commit {commit} is not in {TABLE.relative_to(ROOT)}"
                             + (f" ({len(hits)} commits begin with it)" if hits else ""))
        commit = hits[0]
    bad = []
    for path in parts:
        s = t[commit].get("/".join(path))
        if s is None or s == "unqualified":
            bad.append("/".join(path[1:]))
    return bad


def main(argv: list[str] | None = None) -> int:
    n = write()
    print(f"qualified_at: {n} lines -> {TABLE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
