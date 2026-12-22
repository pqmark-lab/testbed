"""Paper 1: the lost HelloRetryRequest on the board, from the dedicated run's records (arm B3: paper1_run-85230a6 run
0018, cookie off, against run 0019, cookie on; cell a, leo_narrow phase 0, 100 trials each, rate limit on).

Per trial:
- late: the trial is in e2.json's server_margin.flagged_trials (its first datagrams reached the previous trial's server;
  orchestrator/e2_late_server.py), so its first server datagram is not this trial's server's answer;
- hrr_bytes: the server's first datagram of the trial as the server recorded it (e2_server_flights.csv, the first
  downlink flight; one datagram): the HelloRetryRequest;
- hrr: what the link emulator did with it (link.csv, the trial's first downlink frame of that length after its
  trial_start): forward or drop; none if no such frame was offered;
- result, hs_result, err and handshake_ms from the client's e2.csv.

The summary counts, per run, the trials not flagged late by whether the HelloRetryRequest reached the client and how
the trial ended, with the failures' error codes and handshake times (min to max). Late trials are counted apart.

    python -m orchestrator.paper1_hrr            # data/processed/e2/paper1_hrr.{csv,md}
    python -m orchestrator.paper1_hrr --check
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data" / "raw" / "e2" / "l552zeq" / "wolfssl" / "3c5eead44904"
RUNS = {"paper1_run-85230a6-0018-s00": "off", "paper1_run-85230a6-0019-s00": "on"}  # segment -> cookie
OUT_CSV = ROOT / "data" / "processed" / "e2" / "paper1_hrr.csv"
OUT_MD = ROOT / "data" / "processed" / "e2" / "paper1_hrr.md"
COLUMNS = ["run", "cookie", "trial", "late", "hrr_bytes", "hrr", "result", "hs_result", "err", "handshake_ms"]


def first_down_bytes(seg: Path) -> dict[int, int | None]:
    """Per trial, the bytes of the server's first downlink flight when it is one datagram (else None)."""
    out: dict[int, int | None] = {}
    for r in csv.DictReader((seg / "e2_server_flights.csv").open(newline="")):
        t = int(r["trial"])
        if t not in out and r["dir"] == "down":
            out[t] = int(r["bytes"]) if r["datagrams"] == "1" else None
    return out


def link_fate(seg: Path, first_trial: int, size: dict[int, int | None]) -> dict[int, str]:
    """Per trial, forward or drop for the trial's first downlink frame of the server's first-datagram size."""
    fate: dict[int, str] = {}
    t = first_trial - 1
    for r in csv.DictReader((seg / "link.csv").open(newline="")):
        if r["action"] == "trial_start":
            t += 1
            continue
        if (t >= first_trial and t not in fate and r["direction"] == "ground_to_mcu"
                and size.get(t) is not None and r["length"] == str(size[t])):
            fate[t] = r["action"]
    return fate


def rows() -> list[dict[str, object]]:
    out = []
    for name, cookie in RUNS.items():
        seg = D / name
        man = json.loads((seg / "manifest.json").read_text())
        first = int(man["campaign"].get("first_trial", 0))
        late = {int(t) for t in (json.loads((seg / "e2.json").read_text()).get("server_margin") or {}).get("flagged_trials", [])}
        size = first_down_bytes(seg)
        fate = link_fate(seg, first, size)
        for r in csv.DictReader((seg / "e2.csv").open(newline="")):
            t = int(r["trial"])
            out.append({"run": name.removesuffix("-s00"), "cookie": cookie, "trial": t, "late": int(t in late),
                        "hrr_bytes": "" if size.get(t) is None else size[t], "hrr": fate.get(t, "none"),
                        "result": r["result"], "hs_result": r.get("hs_result", ""), "err": r["err"],
                        "handshake_ms": r["handshake_ms"]})
    return out


def summary(rs: list[dict[str, object]]) -> str:
    lines = [
        "# Paper 1: the lost HelloRetryRequest (arm B3; orchestrator/paper1_hrr.py)",
        "",
        "Runs `paper1_run-85230a6-0018` (cookie off) and `-0019` (cookie on): cell a, leo_narrow phase 0, rate limit on. "
        "The HelloRetryRequest is the server's first datagram of each trial as the server recorded it; whether it "
        "reached the client is the link emulator's record. Trials flagged late (their first datagrams reached the "
        "previous trial's server, `late_server.csv`) are counted apart. Per-trial rows: `paper1_hrr.csv`.",
        "",
        "| run | cookie | trials | late | on time | HelloRetryRequest bytes | lost: completed | lost: failed | "
        "forwarded: completed | forwarded: failed | failures: error, handshake s (min-max) |",
        "| --- | --- | --: | --: | --: | --- | --: | --: | --: | --: | --- |",
    ]
    for run in dict.fromkeys(r["run"] for r in rs):
        tr = [r for r in rs if r["run"] == run]
        on = [r for r in tr if not r["late"]]
        n = Counter((r["hrr"], r["result"] == "ok") for r in on)
        fail = [r for r in on if r["result"] != "ok"]
        errs = ", ".join(f"{e} ({k})" for e, k in sorted(Counter(str(r["err"]) for r in fail).items()))
        hs = [float(r["handshake_ms"]) / 1000 for r in fail if r["handshake_ms"]]
        span = f"; {min(hs):.1f}-{max(hs):.1f}" if hs else ""
        sizes = ", ".join(f"{b} B ({k})" for b, k in sorted(Counter(r["hrr_bytes"] for r in on).items(), key=str))
        other = sum(v for (h, _), v in n.items() if h not in ("drop", "forward"))
        lines.append(f"| `{run}` | {tr[0]['cookie']} | {len(tr)} | {len(tr) - len(on)} | {len(on)} | {sizes} | "
                     f"{n[('drop', True)]} | {n[('drop', False)]} | {n[('forward', True)]} | {n[('forward', False)]} | "
                     f"{(errs + span) if fail else '–'} |" + (f" ({other} without a matching frame)" if other else ""))
    return "\n".join(lines) + "\n"


def build() -> tuple[str, str]:
    rs = rows()
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rs)
    return buf.getvalue(), summary(rs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    c, m = build()
    if a.check:
        stale = [p.name for p, t in ((OUT_CSV, c), (OUT_MD, m)) if not p.exists() or p.read_text() != t]
        print(f"paper1_hrr: {'STALE: ' + ', '.join(stale) if stale else 'up to date'}")
        return 1 if stale else 0
    OUT_CSV.write_text(c)
    OUT_MD.write_text(m)
    print(m, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
