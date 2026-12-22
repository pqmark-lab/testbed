"""E2 link cost per trial, from the emulator's frame log (stage 8c).

The client's own counters stop at its 96-slot flight table, and its
`retransmissions` count only timer-driven rounds. The Finished/ACK loop
(docs/wolfssl_ack_loop.md) resends the Finished on every incoming ACK
without a timeout, so it never shows there. The emulator's link.csv sees
every datagram. This module cuts link.csv into trials at the per-trial
server stops in server.csv and counts per trial:

    python -m orchestrator.e2_link --run RUN1 --run RUN2 ... \\
        --out-dir data/processed/e2 --name e2_link

Columns of <name>.csv: run_id, cell, profile, rto_ms, retrans_rn, cookie,
trial, result, handshake_ms, pass_t_s (trial start, s after link start),
pass_phase_s (the pass schedule's time at the trial marker, stage 9;
empty before), rate_bps (the profile's rate then), link_up, link_down (datagrams offered
per direction), link_drops (not forwarded, both directions), finished_up
(up datagrams of --finished-bytes: the client's Finished, 82 B with
TLS13-AES256-GCM-SHA384 in every cell; the first copy included),
client_retx (e2.csv `retransmissions`), timeouts, and the retransmission-
window signature (docs/wolfssl_ack_loop.md, since 2026-10-22):
ack_down (down datagrams of --ack-bytes, 40 B: the server's ACKs, forwarded),
finished_after_ack (Finished copies sent less than --ack-window x the
client RTO after a forwarded server ACK reached the client: copies that
answer an ACK the client did not recognise; a timer-driven copy comes one
RTO after the client's own last send), server_msg_copies (copies per server
message: the median, over the distinct down lengths other than the ACK and
MTU-sized fragments, of how often each occurs, as each message's last
fragment has its own length; approximate when two messages end in the same
length) and queue_drops (frames the emulator dropped on a full queue). The
record numbers are encrypted, so which ACK went unrecognised is inferred
from timing, not read. <name>.md gives per run the ok count and medians. Runs without server.csv (shared server) are
refused: their trials have no boundaries.

Cutting, since stage 9: link.csv holds the client's trial markers
(`trial_start` rows, emulator/trials.py), and each trial is the frames from
its marker to the next marker; link_trials.csv names the trials and gives
the rate at each start. Marker, `flushed` and `crc_drop` rows are not
counted as link traffic.

Cutting, before stage 9: a server is stopped 20-50 ms after its trial's row, and the client
sends nothing for GAP_MS (1 s) after the row, so the cut for trial k sits
--cut seconds (0.5) after its server's stop, inside that silence. Stops are
in UTC and link.csv in seconds after started_utc, which has whole-second
resolution, so stops read up to 1 s late. A first cut at each (late) stop
still falls in the following silence; the smallest gap between a trial's
last frame and its stop, less 20 ms, then estimates the lost fraction,
which is printed and taken off before the final cut.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

from emulator import load_profile
from emulator.profile import PROFILES_DIR

COLUMNS = ["run_id", "cell", "profile", "rto_ms", "retrans_rn", "cookie", "throttle", "trial", "result", "handshake_ms",
           "pass_t_s", "pass_phase_s", "rate_bps", "link_up", "link_down", "link_drops", "finished_up", "client_retx", "timeouts",
           "ack_down", "finished_after_ack", "server_msg_copies", "queue_drops"]
UP = "mcu_to_ground"


def utc(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def stops(server_csv: Path, t0: float) -> dict[int, float]:
    """trial -> its server's stop, in seconds after started_utc."""
    return {int(e["trial"]): utc(e["utc"]) - t0 for e in read_csv(server_csv) if e["event"] == "stop"}


def cut(times: list[float], bounds: list[float]) -> list[list[int]]:
    """Indices of `times` per segment (-inf, b0], (b0, b1], ..."""
    seg: list[list[int]] = [[] for _ in bounds]
    k = 0
    for i, t in enumerate(times):
        while k < len(bounds) and t > bounds[k]:
            k += 1
        if k < len(bounds):
            seg[k].append(i)
    return seg


NOT_TRAFFIC = {"trial_start", "trial_end", "flushed", "crc_drop"}
ACK_BYTES = 40
ACK_WINDOW = 0.5  # of the client RTO


def ack_window(fr: list[tuple[float, str, int, str, float]], finished_bytes: int, mtu: int | None,
               rto_s: float, ack_bytes: int = ACK_BYTES, window: float = ACK_WINDOW) -> dict[str, object]:
    """The retransmission-window columns of one trial; fr: (t s, direction, length, action, queue delay s)."""
    acks = sorted(t + q for t, d, n, a, q in fr if d != UP and n == ack_bytes and a == "forward")
    after, k = 0, 0
    for t, d, n, a, q in fr:  # frames in time order
        if d != UP or n != finished_bytes:
            continue
        while k < len(acks) and acks[k] <= t:
            k += 1
        after += k > 0 and t - acks[k - 1] < window * rto_s
    tails: dict[int, int] = {}
    for t, d, n, a, q in fr:
        if d != UP and n != ack_bytes and n != mtu:
            tails[n] = tails.get(n, 0) + 1
    return {"ack_down": len(acks), "finished_after_ack": after,
            "server_msg_copies": f"{statistics.median(tails.values()):g}" if tails else "",
            "queue_drops": sum(a == "drop_queue_full" for t, d, n, a, q in fr)}


def as_frames(rows: list[dict[str, str]]) -> list[tuple[float, str, int, str, float]]:
    return [(float(f["timestamp"]), f["direction"], int(f["length"]), f["action"],
             float(f.get("queue_delay_ms") or 0) / 1e3) for f in rows]


def mtu_of(r: dict[str, str]) -> int | None:
    return int(r["mtu"]) if r.get("mtu") else None


def marker_rows(run: Path, finished_bytes: int) -> list[dict[str, object]] | None:
    """Per-trial rows cut at the trial markers, or None if link.csv has none."""
    frames = read_csv(run / "link.csv")
    starts = [i for i, f in enumerate(frames) if f["action"] == "trial_start"]
    if not starts:
        return None
    lt_path = run / "link_trials.csv"
    names = list({r["trial"]: r for r in read_csv(lt_path)}.values()) if lt_path.exists() else []  # last row per trial
    trials = {int(r["trial"]): r for r in read_csv(run / "e2.csv")}
    out: list[dict[str, object]] = []
    for k, i0 in enumerate(starts):
        i1 = next((j for j in range(i0 + 1, len(frames)) if frames[j]["action"] in ("trial_start", "trial_end")),
                  len(frames))
        meta = names[k] if k < len(names) else {}
        t = int(meta.get("trial", k))
        if t not in trials:
            continue  # the run ended inside this trial
        r = trials[t]
        fr = [f for f in frames[i0 + 1:i1] if f["action"] not in NOT_TRAFFIC]
        up = [f for f in fr if f["direction"] == UP]
        out.append({
            "run_id": r["run_id"], "cell": r["cell"], "profile": r["profile"], "rto_ms": r.get("rto_ms", "1000"),
            "retrans_rn": r.get("retrans_rn", "3"), "cookie": r.get("cookie", "on"),
            "throttle": r.get("throttle") or "off", "trial": t,
            "result": r["result"], "handshake_ms": r["handshake_ms"],
            "pass_t_s": f"{float(frames[i0]['timestamp']):.1f}", "pass_phase_s": meta.get("pass_phase_s", ""),
            "rate_bps": f"{float(meta['rate_bps']):.0f}" if meta else "",
            "link_up": len(up), "link_down": len(fr) - len(up),
            "link_drops": sum(f["action"] != "forward" for f in fr),
            "finished_up": sum(int(f["length"]) == finished_bytes for f in up),
            "client_retx": r["retransmissions"], "timeouts": r["timeouts"],
            **ack_window(as_frames(fr), finished_bytes, mtu_of(r), float(r.get("rto_ms") or 1000) / 1e3),
        })
    return out


def recorded_profile(meta: dict):
    """The run's link profile: its recorded path, or on another machine (CI) the bundled file of that name; either way
    the bytes must hash to the recorded profile_sha256."""
    path = Path(meta.get("profile_path") or "")
    if not path.is_file():
        path = PROFILES_DIR / f"{meta['profile_name']}.yaml"
    profile = load_profile(path)
    if meta.get("profile_sha256") and profile.source_sha256 != meta["profile_sha256"]:
        raise ValueError(f"{path}: sha256 {profile.source_sha256[:12]} is not the run's {meta['profile_sha256'][:12]}")
    return profile


def run_rows(run: Path, finished_bytes: int = 82, cut_s: float = 0.5) -> tuple[list[dict[str, object]], float]:
    """Per-trial rows and the estimated offset (s) of started_utc's lost fraction (0 when cut at markers)."""
    by_marker = marker_rows(run, finished_bytes)
    if by_marker is not None:
        return by_marker, 0.0
    if not (run / "server.csv").exists():
        raise ValueError(f"{run}: no server.csv (shared server); trials have no boundaries")
    meta = json.loads((run / "link.csv.meta.json").read_text())
    t0 = utc(meta["started_utc"])
    profile = recorded_profile(meta)
    frames = sorted(as_frames(read_csv(run / "link.csv")))
    times = [f[0] for f in frames]
    trials = {int(r["trial"]): r for r in read_csv(run / "e2.csv")}
    st = stops(run / "server.csv", t0)
    order = sorted(t for t in st if t in trials)
    # First pass at the stops as read: late by the lost fraction (< 1 s), so
    # still before the next trial's first frame, about 1 s after the stop.
    seg = cut(times, [st[t] for t in order])
    gaps = [st[t] - times[ix[-1]] for t, ix in zip(order, seg) if ix]
    frac = min(max(min(gaps) - 0.02, 0.0), 1.0) if gaps else 0.0
    seg = cut(times, [st[t] - frac + cut_s for t in order])
    out: list[dict[str, object]] = []
    for t, ix in zip(order, seg):
        r = trials[t]
        fr = [frames[i] for i in ix]
        up = [f for f in fr if f[1] == UP]
        t_first = fr[0][0] if fr else 0.0
        out.append({
            "run_id": r["run_id"], "cell": r["cell"], "profile": r["profile"], "rto_ms": r.get("rto_ms", "1000"),
            "retrans_rn": r.get("retrans_rn", "3"), "cookie": r.get("cookie", "on"),
            "throttle": r.get("throttle") or "off", "trial": t,
            "result": r["result"], "handshake_ms": r["handshake_ms"], "pass_t_s": f"{t_first:.1f}", "pass_phase_s": "",
            "rate_bps": f"{profile.state_at(t_first).rate_bytes_per_s * 8:.0f}",
            "link_up": len(up), "link_down": len(fr) - len(up),
            "link_drops": sum(f[3] != "forward" for f in fr),
            "finished_up": sum(f[2] == finished_bytes for f in up),
            "client_retx": r["retransmissions"], "timeouts": r["timeouts"],
            **ack_window(fr, finished_bytes, mtu_of(r), float(r.get("rto_ms") or 1000) / 1e3),
        })
    return out, frac


def med(vals: list[float]) -> str:
    return f"{statistics.median(vals):g}" if vals else ""


def markdown(rows: list[dict[str, object]], runs: list[Path]) -> str:
    head = ["run", "cell", "profile", "RTO ms", "RN", "cookie", "throttle", "ok", "handshake s (median, min-max, ok)",
            "link up / down (median)", "Finished copies (median, max)", "client retx (median, max)", "drops (sum)",
            "Finished after ACK (median, max)", "server ACKs (median)", "server msg copies (median, max)",
            "queue drops (sum)"]
    md = ["# E2 link cost per trial", "",
          "Generated by `orchestrator/e2_link.py`: link.csv cut into trials by server.csv. "
          "`Finished copies` counts the client's 82 B Finished datagrams on the link, the first one included; "
          "`client retx` is the client's timer-driven count. `Finished after ACK`: copies sent within "
          "half an RTO of a server ACK's arrival (an ACK the client did not recognise, inferred from timing); "
          "`server msg copies`: copies per server message, from its last fragment's length.", "",
          "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    by: dict[str, list[dict[str, object]]] = {}
    for r in rows:
        by.setdefault(str(r["run_id"]), []).append(r)
    for run_id, rs in by.items():
        ok = [r for r in rs if r["result"] == "ok"]
        hs = [float(r["handshake_ms"]) / 1e3 for r in ok]
        fin = [int(r["finished_up"]) for r in rs]
        rtx = [int(r["client_retx"]) for r in rs]
        f = rs[0]
        md.append("| " + " | ".join([
            run_id[:16], str(f["cell"]), str(f["profile"]), str(f["rto_ms"]), str(f["retrans_rn"]), str(f["cookie"]),
            str(f["throttle"]), f"{len(ok)}/{len(rs)}",
            f"{statistics.median(hs):.1f} ({min(hs):.1f}-{max(hs):.1f})" if hs else "-",
            f"{med([int(r['link_up']) for r in rs])} / {med([int(r['link_down']) for r in rs])}",
            f"{med(fin)}, {max(fin)}", f"{med(rtx)}, {max(rtx)}",
            str(sum(int(r["link_drops"]) for r in rs)),
            f"{med([int(r['finished_after_ack']) for r in rs])}, {max(int(r['finished_after_ack']) for r in rs)}",
            med([int(r["ack_down"]) for r in rs]),
            (f"{med(cp)}, {max(cp):g}" if (cp := [float(r["server_msg_copies"]) for r in rs if r["server_msg_copies"] != ""])
             else "-"),
            str(sum(int(r["queue_drops"]) for r in rs))]) + " |")
    md += ["", "Inputs: " + ", ".join(str(p) for p in runs) + "."]
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, action="append", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--name", default="e2_link")
    ap.add_argument("--finished-bytes", type=int, default=82)
    ap.add_argument("--cut", type=float, default=0.5, help="seconds after a server stop to cut (< GAP_MS)")
    args = ap.parse_args(argv)
    rows: list[dict[str, object]] = []
    for run in args.run:
        got, frac = run_rows(run, args.finished_bytes, args.cut)
        rows += got
        print(f"e2_link: {run.name}: {len(got)} trials, started_utc offset {frac:.3f} s")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / f"{args.name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (args.out_dir / f"{args.name}.md").write_text(markdown(rows, args.run))
    print(f"e2_link: {len(rows)} trials from {len(args.run)} runs -> {args.out_dir}/{args.name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
