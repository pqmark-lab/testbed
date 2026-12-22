"""What each client Finished copy answers, from the emulator's frame log (2026-10-23).

docs/wolfssl_ack_loop.md has two candidate triggers for a resent Finished
besides the client's timer: a server ACK the client does not match to its
Finished (the record-number window), or a retransmitted server flight that
the client answers by resending its own flight. The record numbers are
encrypted, so this classifies by timing: for each up datagram of
--finished-bytes, the forwarded down frames that reached the client
(timestamp + queue delay, as orchestrator/e2_link.py) within --window-s
before it are

    ack       server ACKs (--ack-bytes) only
    fragment  server-flight datagrams (any other down length) only
    both      at least one of each
    none      nothing (timer-driven)

and `last` is the class of the latest such arrival before it, at any distance.

In flight: for each forwarded copy, the first server ACK the server offered
after the copy reached it, and how many more Finished copies the client sent
before that ACK reached the client. A copy whose ACK comes back after more
than the window's worth of newer copies has had its record number overwritten
(DTLS13_RETRANS_RN_SIZE entries per message), so the ACK cannot be matched.
Which copy an ACK acknowledges is encrypted; the first ACK after the copy is
the earliest it can be.
Trials are cut at the trial markers (stage 9 runs only). Per trial:

    python -m orchestrator.e2_finished_cause --run RUN ... --out-dir DIR --name NAME

<name>.csv: run_id, trial, result, retrans_rn, finished_up, ack, fragment,
both, none, last_ack, last_fragment (the first copy of a trial answers the
server's first flight, so it counts as fragment), rtt_s (median, copy sent to
that ACK's arrival), inflight_median, inflight_p90, over_window (copies with
more newer copies in flight than the run's window). <name>.md: per run, the
totals over ok trials and the share of each class.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import statistics
import sys
from pathlib import Path

from orchestrator import e2_link as el

CLASSES = ("ack", "fragment", "both", "none")
COLUMNS = ["run_id", "trial", "result", "retrans_rn", "finished_up", *CLASSES, "last_ack", "last_fragment",
           "rtt_s", "inflight_median", "inflight_p90", "over_window"]


def classify(fr: list[tuple[float, str, int, str, float]], finished_bytes: int, window_s: float,
             ack_bytes: int = el.ACK_BYTES) -> dict[str, int]:
    """Counts per class over one trial's frames ((t s, direction, length, action, queue delay s))."""
    down = sorted((t + q, n == ack_bytes) for t, d, n, a, q in fr if d != el.UP and a == "forward")
    out = dict.fromkeys(["finished_up", *CLASSES, "last_ack", "last_fragment"], 0)
    lo = hi = 0  # down[lo:hi]: arrivals in (t - window_s, t]
    for t, d, n, a, q in fr:  # frames in time order
        if d != el.UP or n != finished_bytes:
            continue
        while hi < len(down) and down[hi][0] <= t:
            hi += 1
        while lo < hi and down[lo][0] <= t - window_s:
            lo += 1
        kinds = {is_ack for _, is_ack in down[lo:hi]}
        out["finished_up"] += 1
        out["both" if len(kinds) == 2 else "ack" if True in kinds else "fragment" if kinds else "none"] += 1
        if hi:
            out["last_ack" if down[hi - 1][1] else "last_fragment"] += 1
    return out


def in_flight(fr: list[tuple[float, str, int, str, float]], finished_bytes: int, window: int,
              ack_bytes: int = el.ACK_BYTES) -> dict[str, object]:
    sends = [t for t, d, n, a, q in fr if d == el.UP and n == finished_bytes]
    acks = sorted((t, t + q) for t, d, n, a, q in fr if d != el.UP and n == ack_bytes and a == "forward")
    offered = [t for t, _ in acks]
    rtt, inflight = [], []
    for t, d, n, a, q in fr:
        if d != el.UP or n != finished_bytes or a != "forward":
            continue
        j = bisect.bisect_left(offered, t + q)
        if j == len(acks):
            continue
        rtt.append(acks[j][1] - t)
        inflight.append(bisect.bisect_right(sends, acks[j][1]) - bisect.bisect_right(sends, t))
    if not inflight:
        return {"rtt_s": "", "inflight_median": "", "inflight_p90": "", "over_window": 0, "_rtt": [], "_inflight": []}
    q = sorted(inflight)
    return {"rtt_s": f"{statistics.median(rtt):.2f}", "inflight_median": f"{statistics.median(q):g}",
            "inflight_p90": q[min(len(q) - 1, (9 * len(q)) // 10)], "over_window": sum(v > window for v in q),
            "_rtt": rtt, "_inflight": q}  # per copy, for the pooled columns of the .md (not in the .csv)


def run_rows(run: Path, finished_bytes: int, window_s: float) -> list[dict[str, object]]:
    frames = el.read_csv(run / "link.csv")
    starts = [i for i, f in enumerate(frames) if f["action"] == "trial_start"]
    if not starts:
        raise SystemExit(f"e2_finished_cause: {run}: link.csv has no trial markers (before stage 9)")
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
        r = trials[t]
        fr = el.as_frames([f for f in frames[i0 + 1:i1] if f["action"] not in el.NOT_TRAFFIC])
        rn = r.get("retrans_rn", "3")
        out.append({"run_id": r["run_id"], "trial": t, "result": r["result"], "retrans_rn": rn,
                    **classify(fr, finished_bytes, window_s), **in_flight(fr, finished_bytes, int(rn))})
    return out


def med(vals: list[object]) -> str:
    """Median over trials of a per-trial median (trials without one left out)."""
    v = [float(x) for x in vals if x != ""]
    return f"{statistics.median(v):g}" if v else "–"


def pooled(rs: list[dict[str, object]]) -> str:
    rtt = [v for r in rs for v in r.get("_rtt", [])]
    q = sorted(v for r in rs for v in r.get("_inflight", []))
    if not q:
        return "–"
    return f"{statistics.median(rtt):.2f}, {statistics.median(q):g} ({q[len(q) // 10]}-{q[(9 * len(q)) // 10]})"


def markdown(rows: list[dict[str, object]], window_s: float) -> str:
    lines = [f"Client Finished copies by what reached the client in the {window_s:g} s before each "
             "(orchestrator/e2_finished_cause.py); ok trials, totals; round trip and copies in flight: "
             "median over trials of each trial's median, and pooled over all copies.", "",
             "| run | window | ok trials | Finished copies | ack | fragment | both | none | last: ack / fragment | "
             "round trip s | newer copies in flight | pooled: round trip s, in flight (p10-p90) | copies beyond the window |",
             "| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |"]
    run_of = lambda r: str(r["run_id"]).rsplit("-s", 1)[0]  # a run's segments pool
    for run_id in dict.fromkeys(run_of(r) for r in rows):
        rs = [r for r in rows if run_of(r) == run_id and r["result"] == "ok"]
        n = sum(int(r["finished_up"]) for r in rs)
        share = {c: sum(int(r[c]) for r in rs) for c in CLASSES}
        pct = {c: f"{share[c]:,} ({100 * share[c] / n:.1f} %)" if n else "0" for c in CLASSES}
        lines.append(f"| {run_id} | {rs[0]['retrans_rn'] if rs else ''} | {len(rs)} | {n:,} | {pct['ack']} | "
                     f"{pct['fragment']} | {pct['both']} | {pct['none']} | "
                     f"{sum(int(r['last_ack']) for r in rs):,} / {sum(int(r['last_fragment']) for r in rs):,} | "
                     f"{med([r['rtt_s'] for r in rs])} | {med([r['inflight_median'] for r in rs])} | "
                     f"{pooled(rs)} | "
                     f"{sum(int(r['over_window']) for r in rs):,} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, action="append", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--name", default="e2_finished_cause")
    ap.add_argument("--finished-bytes", type=int, default=82)
    ap.add_argument("--window-s", type=float, default=1.5)
    args = ap.parse_args(argv)
    rows: list[dict[str, object]] = []
    for run in args.run:
        rows += run_rows(run, args.finished_bytes, args.window_s)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / f"{args.name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (args.out_dir / f"{args.name}.md").write_text(markdown(rows, args.window_s))
    print(f"e2_finished_cause: {len(rows)} trials from {len(args.run)} runs -> {args.out_dir}/{args.name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
