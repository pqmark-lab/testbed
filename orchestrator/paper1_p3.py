"""Paper 1, P-3 (the decision of 2026-12-02 03:35Z): the two host reproductions at the dedicated run's commit
(85230a61), five runs each, from data/processed/e2/paper1_p3/<case>/<n>/ (the runs' client log, the emulator's frame
log and its sidecars, copied from runs/p3/; the driver beside them, run_p3.sh).

  loop2400  docs/wolfssl_ack_loop.md's no-loss case: the stock client (rate limit off), cell a, MTU 256, 2400 bit/s,
            8 ms, no loss (docs/wolfssl_ack_loop_2400.yaml), client RTO 1000 ms, 180 s. One 256 B datagram takes
            853 ms at this rate, more than half the RTO: the emulator's RTO-collapse regime, run with
            --allow-rto-collapse as the documented case was.
  loop2400_on  the same with the rate-limit-on client (THROTTLE=on, the default build), the same seeds (the project on
            2026-12-02 (b): F4 draws run 1 of each arm).
  hrr       docs/wolfssl_hrr_loss.md: the default client (rate limit on), cell a, cookie off, 9600 bit/s, 8 ms, MTU
            256, the server's first datagram (the HelloRetryRequest) dropped, 240 s.

Per run: the client's outcome (its result row, or "killed at <timeout> s" when it was still in the handshake), the
handshake time (the result row's `handshake`, ns), the link's data frames up and down and drops, and the client's
Finished-sized datagrams up (82 B) with the first one's time on the link.

    python -m orchestrator.paper1_p3            # write data/processed/e2/paper1_p3.csv
    python -m orchestrator.paper1_p3 --check    # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "processed" / "e2" / "paper1_p3"
OUT = ROOT / "data" / "processed" / "e2" / "paper1_p3.csv"
FINISHED_BYTES = 82
TIMEOUT_S = {"loop2400": 180, "loop2400_on": 180, "hrr": 240}
FIELDS = ["case", "run", "outcome", "err", "handshake_s", "frames_up", "frames_down", "dropped", "finished_up",
          "first_finished_s"]


def result_row(log: Path) -> dict[str, str] | None:
    lines = log.read_text(errors="replace").splitlines()
    head = next((l for l in lines if l.startswith("e2_raw_schema,")), None)
    rows = [l for l in lines if l.split(",", 1)[0].isdigit() and ",host," in l]
    if not head or not rows:
        return None
    return dict(zip(head.split(","), rows[-1].split(",")))


def summarise(case: str, run_dir: Path) -> dict[str, object]:
    with (run_dir / "link.csv").open(newline="") as f:
        frames = [r for r in csv.DictReader(f) if r["action"] in ("forward", "drop")]
    t0 = float(frames[0]["timestamp"]) if frames else 0.0
    up = [r for r in frames if r["direction"] == "mcu_to_ground"]
    fin = [float(r["timestamp"]) - t0 for r in up if int(r["length"]) == FINISHED_BYTES]
    r = result_row(run_dir / "client.log")
    return {"case": case, "run": run_dir.name,
            "outcome": r["result"] if r else f"killed at {TIMEOUT_S[case]} s (still in the handshake)",
            "err": r["err"] if r else "",
            "handshake_s": f"{int(r['handshake']) / 1e9:.3f}" if r and r.get("handshake") else "",
            "frames_up": len(up), "frames_down": len(frames) - len(up),
            "dropped": sum(1 for x in frames if x["action"] == "drop"),
            "finished_up": len(fin), "first_finished_s": f"{fin[0]:.1f}" if fin else ""}


def build(src: Path = SRC) -> str:
    out = io.StringIO()
    w = csv.DictWriter(out, FIELDS, lineterminator="\n")
    w.writeheader()
    for case in ("loop2400", "loop2400_on", "hrr"):
        for d in sorted((src / case).iterdir(), key=lambda p: int(p.name)):
            w.writerow(summarise(case, d))
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--src", type=Path, default=SRC, help="the cases' run directories (default: the recorded runs; "
                    "scripts/reproduce_host.sh passes its own)")
    ap.add_argument("--out", type=Path, default=OUT, help=f"the summary CSV (default {OUT.relative_to(ROOT)})")
    a = ap.parse_args(argv)
    text = build(a.src)
    if a.check:
        same = a.out.exists() and a.out.read_text() == text
        print(f"paper1_p3: {'up to date' if same else 'STALE'}")
        return 0 if same else 1
    a.out.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
