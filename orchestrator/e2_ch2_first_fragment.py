"""The cookie and the second ClientHello's first fragment, per E2 trial of the released runs.

A DTLS 1.3 server that verifies a HelloRetryRequest cookie statelessly must judge a fragmented second ClientHello
(CH2) before it holds any state for the client. The ground server here is wolfSSL v5.9.4-stable (`libs/wolfssl`,
3c5eead4) with WOLFSSL_DTLS_CH_FRAG, which CMake turns on with ML-KEM and DTLS 1.3: it keeps a fragmented ClientHello
only when the fragment at offset 0 carries a valid cookie, and ignores every other fragment until one has
(`src/dtls13.c` lines 1977-2004 at that commit). This module counts, from the link captures, how CH2's copies fared:

- every trial whose server answered CH2: did some copy deliver CH2's first fragment before the answer;
- trials whose first copy lost its first fragment: which copy delivered it;
- of those, trials where the copies before and including that copy had together delivered every fragment, so the
  server could have answered had it kept the fragments that arrived before the first one, but it answered only after
  a later copy.

Released runs: the run directories the data bundle's run index names (`orchestrator.bundle`, built from
`release/sources/1.0.json`, every segment of a run), under `data/raw/e2/`, with a `link.csv`. Inputs: each run's
`link.csv` (time, direction, length, forward or drop, queue delay per datagram) and `e2.csv`.

Rules:
1. Link trials are matched to `e2.csv` rows by the order of the `trial_start` markers in `link.csv`.
2. CH2 is every up datagram from the first down datagram delivered (the HelloRetryRequest) to the server's next down
   datagram of another length; down datagrams of the HelloRetryRequest's length in between are skipped.
3. A copy of CH2 is a run of up datagrams whose offer times are less than 0.5 s apart. A datagram's delivery time is
   its offer time plus its recorded queue delay.

    python -m orchestrator.e2_ch2_first_fragment [--check]

Writes data/processed/e2/e2_ch2_first_fragment.csv (one row per trial of the released runs, counted or left out, with
the reason) and .md (the summary).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_CSV = ROOT / "data/processed/e2/e2_ch2_first_fragment.csv"
OUT_MD = ROOT / "data/processed/e2/e2_ch2_first_fragment.md"
SOURCE = ROOT / "release/sources/1.0.json"
COPY_GAP_S = 0.5
WAIT_S = 0.2  # an answer later than this after the first-fragment copy's last delivery came after a further copy
# The release's other E2 run directories with a link.csv: earlier-campaign inputs that the paper folder's map cites,
# outside the run index and not read here (named in the summary, by campaign)
OUTSIDE_INDEX = {"e2_throttle": 12, "e2_main": 3, "e2_main_mldsa": 2, "e2_rn255": 1}
COLUMNS = ["run_id", "trial", "cell", "profile", "mtu", "kex", "cookie", "result", "status", "reason",
           "ch2_datagrams", "copies", "pattern", "first_fragment_copy", "first_fragment_lost",
           "answered_without_first_fragment", "earlier_fragments_unused"]

LEFT_OUT = {
    "cookie_off": "cookie off: no stateless check",
    "no_mlkem": "no ML-KEM group (X25519 only)",
    "not_fragmented": "CH2 in one datagram",
    "no_hrr": "no HelloRetryRequest delivered",
    "no_link_trial": "no link trial for this row",
    "shape": "unusual copy shape: a copy whose datagram count differs from the first copy's, or a first datagram "
             "shorter than the MTU",
}


def link_trials(rows: list[dict[str, str]]) -> list[list[tuple[float, str, int, str, float]]]:
    """Each trial's datagrams, (offer s, direction, length, action, queue delay ms), cut at the trial_start markers."""
    trials: list[list[tuple[float, str, int, str, float]]] = []
    cur = None
    for r in rows:
        if r["action"] == "trial_start":
            cur = []
            trials.append(cur)
        elif cur is not None and r["action"] in ("forward", "drop"):
            cur.append((float(r["timestamp"]), r["direction"], int(r["length"]), r["action"],
                        float(r["queue_delay_ms"] or 0)))
    return trials


def trial(row: dict[str, str], ev: list[tuple[float, str, int, str, float]] | None, run_id: str) -> dict:
    """One output row for one e2.csv row and its link trial."""
    out = {c: "" for c in COLUMNS}
    out.update(run_id=run_id, trial=row.get("trial", ""), cell=row.get("cell", ""), profile=row.get("profile", ""),
               mtu=row.get("mtu", ""), kex=row.get("kex", ""), cookie=row.get("cookie", ""),
               result=row.get("result", ""), status="left_out")
    if ev is None:
        out["reason"] = LEFT_OUT["no_link_trial"]
        return out
    k = next((j for j, e in enumerate(ev) if e[1] == "ground_to_mcu" and e[3] == "forward"), None)
    if k is None:
        out["reason"] = LEFT_OUT["no_hrr"]
        return out
    hrr_len, up, j = ev[k][2], [], k + 1
    while j < len(ev):
        t, d, n, act, qd = ev[j]
        if d == "ground_to_mcu":
            if n == hrr_len:
                j += 1
                continue
            break
        up.append((t, n, act, qd))
        j += 1
    answered = j < len(ev)
    answer_t = ev[j][0] if answered else None
    copies: list[list[tuple[float, int, str, float]]] = []
    for x in up:
        if not copies or x[0] - copies[-1][-1][0] >= COPY_GAP_S:
            copies.append([])
        copies[-1].append(x)
    pattern = "|".join("".join("f" if x[2] == "forward" else "d" for x in c) for c in copies)
    out.update(ch2_datagrams=len(copies[0]) if copies else 0, copies=len(copies), pattern=pattern)
    if row.get("cookie") != "on":
        out["reason"] = LEFT_OUT["cookie_off"]
        return out
    if "MLKEM" not in row.get("kex", "").upper().replace("-", ""):
        out["reason"] = LEFT_OUT["no_mlkem"]
        return out
    if not copies or len(copies[0]) < 2:
        out["reason"] = LEFT_OUT["not_fragmented"]
        return out
    mtu = int(row["mtu"]) if row.get("mtu", "").isdigit() else None
    if any(len(c) != len(copies[0]) for c in copies) or copies[0][0][1] != mtu:
        out["reason"] = LEFT_OUT["shape"]
        return out
    out.update(status="counted", reason="")
    firsts = [c[0][2] == "forward" for c in copies]
    first_k = firsts.index(True) if True in firsts else None
    out["first_fragment_copy"] = "" if first_k is None else first_k
    out["first_fragment_lost"] = int(not firsts[0])
    out["answered_without_first_fragment"] = int(answered and first_k is None)
    unused = 0
    if answered and first_k is not None and first_k > 0:
        n = len(copies[first_k])
        early = {i for c in copies[:first_k] for i, x in enumerate(c) if x[2] == "forward"}
        own = {i for i, x in enumerate(copies[first_k]) if x[2] == "forward"}
        if own | early >= set(range(n)) and not own >= set(range(n)):
            last = max(x[0] + x[3] / 1000 for x in copies[first_k] if x[2] == "forward")
            unused = int(answer_t > last + WAIT_S)
    out["earlier_fragments_unused"] = unused
    return out


def run_trials(run_dir: Path) -> list[dict]:
    with open(run_dir / "e2.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    with open(run_dir / "link.csv", newline="") as f:
        lt = link_trials(list(csv.DictReader(f)))
    return [trial(r, lt[i] if i < len(lt) else None, run_dir.name) for i, r in enumerate(rows)]


def released_run_dirs() -> list[Path]:
    """The E2 run directories (every segment) of the bundle's run index, with a link.csv."""
    from orchestrator import bundle
    with tempfile.TemporaryDirectory() as d:
        bundle.build_from_source(Path(d), SOURCE)
        ri = json.loads((Path(d) / "bundle.json").read_text())["run_index"]
    dirs = set()
    for v in ri.values():
        m = Path(v["manifest"])
        if m.parts[:3] != ("data", "raw", "e2"):
            continue
        dd = ROOT / m.parent
        segs = sorted(dd.parent.glob(dd.name.rsplit("-s", 1)[0] + "-s[0-9][0-9]")) or [dd]
        dirs |= {s for s in segs if (s / "link.csv").exists()}
    return sorted(dirs)


def summary(rows: list[dict], n_runs: int) -> str:
    c = [r for r in rows if r["status"] == "counted"]
    by_mtu = Counter(int(r["mtu"]) for r in c)
    dg: dict[int, set[int]] = {}
    for r in c:
        dg.setdefault(int(r["mtu"]), set()).add(int(r["ch2_datagrams"]))
    lost = [r for r in c if r["first_fragment_lost"] == 1]
    lost_mtu = Counter(int(r["mtu"]) for r in lost)
    fk = Counter(r["first_fragment_copy"] for r in lost)
    unused = sum(r["earlier_fragments_unused"] for r in c)
    without = sum(r["answered_without_first_fragment"] for r in c)
    answered = sum(1 for r in c if r["first_fragment_copy"] != "")
    left = Counter(r["reason"] for r in rows if r["status"] == "left_out")
    runs_counted = len({r["run_id"] for r in c})
    mtus = ", ".join(f"MTU {m}: {by_mtu[m]:,}" for m in sorted(by_mtu))
    L = ["# The cookie and the second ClientHello's first fragment (E2, released runs)", "",
         "Generated by `orchestrator/e2_ch2_first_fragment.py` from each released E2 run's `link.csv` and `e2.csv`.", "",
         "## What is counted", "",
         "Trials with an ML-KEM group (X25519MLKEM768 or ML-KEM-768), the HelloRetryRequest cookie on, and a second "
         "ClientHello (CH2) that spans more than one datagram. CH2's datagrams per copy, by MTU: "
         + "; ".join(f"MTU {m}: {' or '.join(map(str, sorted(dg[m])))}" for m in sorted(dg)) + ".", "",
         "## Totals", "",
         f"- Released E2 runs read: {n_runs}; trials counted: **{len(c):,}** in {runs_counted} runs ({mtus}). The "
         f"release holds {sum(OUTSIDE_INDEX.values())} further E2 run directories, earlier-campaign inputs cited by the "
         f"paper folder's map, which are outside the run index and are not read.",
         f"- Server answers to CH2 before any copy had delivered CH2's first fragment: **{without}**. Trials whose "
         f"CH2 was answered after a copy delivered its first fragment: {answered:,}.",
         f"- First copy lost its first fragment: **{len(lost)}** ("
         + " + ".join(f"{lost_mtu[m]} at MTU {m}" for m in sorted(lost_mtu)) + "); results: "
         + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r["result"] for r in lost).items())) + ". "
         + "The first fragment arrived in the client's "
         + ", ".join(f"copy {k + 1} in {v}" for k, v in sorted(fk.items())) + ".",
         f"- Of those, every fragment had arrived across the copies up to and including the one that carried the "
         f"first fragment, and the server answered only after a further copy: **{unused}**.", "",
         "## Left out", "",
         "Listed by run and trial in the CSV (`status` `left_out`, with the `reason`):", ""]
    L += [f"- {left.get(v, 0):,}: {v}" for v in sorted(LEFT_OUT.values(), key=lambda t: (-left.get(t, 0), t))]
    L += ["", f"Not read: the {sum(OUTSIDE_INDEX.values())} earlier-campaign run directories outside the run index ("
          + ", ".join(f"{n} `{k}`" for k, n in OUTSIDE_INDEX.items()) + ")."]
    L += ["", "## Method", "",
          "1. Link trials are matched to `e2.csv` rows by the order of the `trial_start` markers in `link.csv`.",
          "2. CH2 is every up datagram from the first down datagram delivered (the HelloRetryRequest) to the server's "
          "next down datagram of another length.",
          f"3. A copy of CH2 is a run of up datagrams whose offer times are less than {COPY_GAP_S} s apart; a "
          "datagram's delivery time is its offer time plus its recorded queue delay.", "",
          "## Limit", "",
          "These counts rest on outcome and timing on the link, together with the server's source at the pinned "
          "commit (`libs/wolfssl` 3c5eead4, `src/dtls13.c` lines 1977-2004: a fragmented ClientHello is kept only when "
          "its first fragment carries a valid cookie), not on decoded bytes: the captures record each datagram's "
          "length and fate, not its content.", "",
          "wolfSSL changed this behaviour after these runs: issue #11697 was fixed by PR #11989, released in "
          "v5.9.6-stable; these runs use v5.9.4-stable.", ""]
    return "\n".join(L)


def build(dirs: list[Path]) -> tuple[str, str]:
    rows = [r for d in dirs for r in run_trials(d)]
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue(), summary(rows, len(dirs))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    c, m = build(released_run_dirs())
    if a.check:
        stale = [p.name for p, t in ((OUT_CSV, c), (OUT_MD, m)) if not p.exists() or p.read_text() != t]
        print(f"e2_ch2_first_fragment: {'STALE: ' + ', '.join(stale) if stale else 'up to date'}")
        return 1 if stale else 0
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    OUT_CSV.write_text(c)
    OUT_MD.write_text(m)
    print(f"e2_ch2_first_fragment: {OUT_CSV.relative_to(ROOT)}, {OUT_MD.relative_to(ROOT)} "
          f"({len(c.splitlines()) - 1} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
