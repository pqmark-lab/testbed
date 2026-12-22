"""Which server fragments the client's resent Finished copies answer, and how old they are (2026-10-25).

e2_finished_cause.py counts most Finished copies as answers to a server-flight
fragment that reached the client just before. Raising either side's RTO to
its own flight's serialisation time left those copies in place (e2_main_mldsa
0014, e2_rto_client 0000), so this asks what the fragments are. From the
emulator's frame log, per trial (cut at the trial markers):

The server's down datagrams other than ACKs (--ack-bytes) split into bursts at
offer-time gaps over --gap-s (the ground server writes a whole transmission
at LAN speed). The first burst that starts with the server's largest flight
(orchestrator/e2_flight_size.py) is copy 0; each later burst made only of
that flight's datagram lengths is a resend (copy 1, 2, ...; after an ACK the
server resends only the fragments not yet acknowledged, so a resend may be
partial). For each Finished copy after the client's first, the trigger is
the latest flight fragment that reached the client (offer time + queue
delay) within --window-s before it; its queue age is that queue delay.

Per fragment or per flight: each flight fragment that reached the client
after its first Finished is "answered" when a Finished copy follows it before
the next down datagram arrives. A client that answers a retransmitted flight
once would answer about one fragment per arriving burst; one that answers
every fragment, nearly all of them.

    python -m orchestrator.e2_fragment_age --run RUN ... --out-dir DIR --name NAME

<name>.csv: run_id, trial, result, finished_after_first, by_fragment,
by_first_copy, by_resend, sent_before_first_finished, arrived_after_server_stopped
(after the server's last flight burst was offered), age_median_s, age_p90_s,
fragments_after_first, answered, bursts_after_first, drain_s (last flight
fragment's arrival minus the server's last flight offer). <name>.md: per
run, totals over ok trials and the pooled ages.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import statistics
import sys
from pathlib import Path

from orchestrator import e2_flight_size as fs
from orchestrator import e2_link as el

COLUMNS = ["run_id", "trial", "result", "finished_after_first", "by_fragment", "by_first_copy", "by_resend",
           "sent_before_first_finished", "arrived_after_server_stopped", "age_median_s", "age_p90_s",
           "fragments_after_first", "answered", "bursts_after_first", "drain_s"]
COUNTS = COLUMNS[3:9] + ["fragments_after_first", "answered", "bursts_after_first"]


def p90(v: list[float]) -> float:
    q = sorted(v)
    return q[min(len(q) - 1, (9 * len(q)) // 10)]


def trial_ages(fr: list[tuple[float, str, int, str, float]], finished_bytes: int, window_s: float, gap_s: float,
               ack_bytes: int = el.ACK_BYTES) -> dict[str, object] | None:
    """One trial's columns, or None when it has no Finished or no server flight."""
    fin = [t for t, d, n, a, q in fr if d == el.UP and n == finished_bytes]
    flight = fs.largest_flights(fr, finished_bytes).get("server")
    if not fin or not flight:
        return None
    lengths = set(flight)
    down = [(t, n, a, q) for t, d, n, a, q in fr if d != el.UP and n != ack_bytes]
    burst = []
    for j, (t, *_rest) in enumerate(down):
        burst.append(0 if j == 0 else burst[-1] + (t - down[j - 1][0] > gap_s))
    starts = [j for j in range(len(down)) if [x[1] for x in down[j:j + len(flight)]] == flight]
    if not starts:
        return None
    first = burst[starts[0]]
    members: dict[int, list[int]] = {}
    for j, b in enumerate(burst):
        members.setdefault(b, []).append(j)
    copies = [first] + [b for b in sorted(members) if b > first and all(down[j][1] in lengths for j in members[b])]
    copy_of = {j: k for k, b in enumerate(copies) for j in members[b] if down[j][1] in lengths}
    last_offer = max(down[j][0] for j in copy_of)
    arr = sorted((down[j][0] + down[j][3], j) for j in copy_of if down[j][2] == "forward")
    at = [a for a, _ in arr]
    every_down = sorted(t + q for t, d, n, a, q in fr if d != el.UP and a == "forward")
    out = dict.fromkeys(COUNTS, 0)
    out["finished_after_first"] = len(fin) - 1
    ages = []
    for t in fin[1:]:
        k = bisect.bisect_right(at, t) - 1
        if k < 0 or t - at[k] > window_s:
            continue
        a, j = arr[k]
        out["by_fragment"] += 1
        out["by_first_copy" if copy_of[j] == 0 else "by_resend"] += 1
        out["sent_before_first_finished"] += down[j][0] < fin[0]
        out["arrived_after_server_stopped"] += a > last_offer
        ages.append(down[j][3])
    after = [(a, j) for a, j in arr if a > fin[0]]
    for a, _ in after:
        p = bisect.bisect_right(every_down, a)
        nxt = every_down[p] if p < len(every_down) else float("inf")
        q = bisect.bisect_right(fin, a)
        out["fragments_after_first"] += 1
        out["answered"] += q < len(fin) and fin[q] < nxt
    out["bursts_after_first"] = len({copy_of[j] for _, j in after})
    out["age_median_s"] = f"{statistics.median(ages):.1f}" if ages else ""
    out["age_p90_s"] = f"{p90(ages):.1f}" if ages else ""
    out["drain_s"] = f"{at[-1] - last_offer:.1f}" if at else ""
    out["_ages"] = ages
    return out


def run_rows(run: Path, finished_bytes: int, window_s: float, gap_s: float) -> list[dict[str, object]]:
    frames = el.read_csv(run / "link.csv")
    starts = [i for i, f in enumerate(frames) if f["action"] == "trial_start"]
    if not starts:
        raise SystemExit(f"e2_fragment_age: {run}: link.csv has no trial markers (before stage 9)")
    lt = run / "link_trials.csv"
    names = list({r["trial"]: r for r in el.read_csv(lt)}.values()) if lt.exists() else []
    trials = {int(r["trial"]): r for r in el.read_csv(run / "e2.csv")}
    out = []
    for k, i0 in enumerate(starts):
        i1 = next((j for j in range(i0 + 1, len(frames)) if frames[j]["action"] in ("trial_start", "trial_end")),
                  len(frames))
        t = int(names[k]["trial"]) if k < len(names) else k
        if t not in trials:
            continue  # the run ended inside this trial
        fr = el.as_frames([f for f in frames[i0 + 1:i1] if f["action"] not in el.NOT_TRAFFIC])
        got = trial_ages(fr, finished_bytes, window_s, gap_s)
        if got is not None:
            out.append({"run_id": trials[t]["run_id"], "trial": t, "result": trials[t]["result"], **got})
    return out


def markdown(rows: list[dict[str, object]], window_s: float, totals: list[tuple[str, list[str]]] = ()) -> str:
    lines = [f"Client Finished copies after the first, by the server-flight fragment that reached the client in the "
             f"{window_s:g} s before each (orchestrator/e2_fragment_age.py); ok trials, totals; ages pooled over "
             "copies; drain: median over trials.", "",
             "| run | ok trials | Finished copies | by a fragment | of which a resend | sent before the first Finished | "
             "arrived after the server stopped | queue age s, median (p10-p90) | fragments after the first Finished | "
             "answered | Finished per arriving burst | drain s |",
             "| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |"]
    run_of = lambda r: str(r["run_id"]).rsplit("-s", 1)[0]  # a run's segments pool
    groups = [(run_id, [run_id]) for run_id in dict.fromkeys(run_of(r) for r in rows)]
    # --total: runs taken together, as a paper states them (the decision of 2026-12-12 09:45 ET, item 4: the paper's
    # "6,071 of 6,153" is printed here, not summed by hand)
    for label, runs in totals:
        missing = sorted(set(runs) - {g[0] for g in groups})
        if missing:
            raise SystemExit(f"e2_fragment_age: --total {label}: runs not given with --run: {missing}")
        groups.append((f"{label} (sum)", runs))
    for run_id, members in groups:
        rs = [r for r in rows if run_of(r) in members and r["result"] == "ok"]
        tot = {c: sum(int(r[c]) for r in rs) for c in COUNTS}
        pct = lambda a, b: f"{tot[a]:,} ({100 * tot[a] / tot[b]:.1f} %)" if tot[b] else "0"
        ages = sorted(v for r in rs for v in r.get("_ages", []))
        age = f"{statistics.median(ages):.1f} ({ages[len(ages) // 10]:.1f}-{p90(ages):.1f})" if ages else "–"
        drain = [float(r["drain_s"]) for r in rs if r["drain_s"] != ""]
        drain_s = f"{statistics.median(drain):.1f}" if drain else "–"
        per = f"{tot['by_fragment'] / tot['bursts_after_first']:.1f}" if tot["bursts_after_first"] else "–"
        lines.append(f"| {run_id} | {len(rs)} | {tot['finished_after_first']:,} | "
                     f"{pct('by_fragment', 'finished_after_first')} | {pct('by_resend', 'by_fragment')} | "
                     f"{pct('sent_before_first_finished', 'by_fragment')} | "
                     f"{pct('arrived_after_server_stopped', 'by_fragment')} | {age} | "
                     f"{tot['fragments_after_first']:,} | {pct('answered', 'fragments_after_first')} | {per} | "
                     f"{drain_s} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, action="append", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--name", default="e2_fragment_age")
    ap.add_argument("--finished-bytes", type=int, default=82)
    ap.add_argument("--window-s", type=float, default=1.5)
    ap.add_argument("--gap-s", type=float, default=0.5)
    ap.add_argument("--total", action="append", default=[], metavar="LABEL=RUN,RUN",
                    help="a row summing these runs (run ids without the segment), after the per-run rows")
    args = ap.parse_args(argv)
    totals = []
    for t in args.total:
        label, _, runs = t.partition("=")
        if not label or not runs:
            ap.error(f"--total {t!r}: LABEL=RUN,RUN")
        totals.append((label, runs.split(",")))
    rows: list[dict[str, object]] = []
    for run in args.run:
        rows += run_rows(run, args.finished_bytes, args.window_s, args.gap_s)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / f"{args.name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (args.out_dir / f"{args.name}.md").write_text(markdown(rows, args.window_s, totals))
    print(f"e2_fragment_age: {len(rows)} trials from {len(args.run)} runs -> {args.out_dir}/{args.name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
