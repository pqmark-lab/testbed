"""Measure a board's core clock against the host clock.

Flashes a clock-check image (`make BOARD=<b> CLOCK=<c> CLOCK_CHECK=1`),
which prints `#clk,<k>` each time its cycle counter passes k * N cycles,
k = 0..10, with N = the nominal SYSCLK (one line per second). The host
timestamps each line on arrival; the slope of a least-squares fit of cycles
against host time is the measured clock. Line 0 is left out of the fit: its
delivery carries a start-up delay (~8 ms, seen on both Nucleos), the later
lines do not. USB delivery jitter (~1 ms) over the 9 s span bounds the
error to about 1e-4.

    python -m orchestrator.clockcheck --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg \\
        --image build/harness/l552zeq-pqclean-clockcheck/harness_l552zeq.elf \\
        --nominal-hz 20000000 --out-dir data/raw/e1/l552zeq/clockcheck/<run>

Writes clockcheck.log (each received line with its host time, ns) and
clockcheck.json (nominal and measured Hz, relative deviation, fit residual).
Exit status as orchestrator.capture: 0 ok, 2 timeout, 3 flash failed,
4 serial port lost; 5 rejected (see below).

Rejection. A fit whose max residual exceeds --max-residual-ms (default
:data:`MAX_RESIDUAL_S`) is rejected: some lines arrived late, and the slope
is off by up to residual / span. The check then reflashes and tries again,
up to --retries more times. Every attempt is kept in the result's
``attempts`` list; earlier attempts' logs are clockcheck_attempt<n>.log
(and openocd_attempt<n>.log), the last one's are clockcheck.log and
openocd.log. If no attempt passes, the result is written as
clockcheck_rejected.json instead of clockcheck.json, so nothing that looks
for a clock check (scripts/e1_harness.sh, scripts/e2_run.sh, the campaign
runner) can pick it up, and the exit status is 5.

The threshold comes from the clean checks so far (:func:`derive_threshold`,
``python -m orchestrator.clockcheck --derive-threshold``): a check is clean
when its measured clock is within :data:`CLEAN_TOLERANCE` (twice the 1e-4
error bound above) of the median of all checks of its board and clock; the
threshold is the largest clean residual, rounded up to a whole ms.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path

import serial

from orchestrator.capture import flash

LINES = 11  # k = 0..10
MAX_RESIDUAL_S = 4e-3  # derive_threshold(until=DERIVED_UNTIL): 16 clean of 26 checks, largest 3.576 ms
DERIVED_UNTIL = "20261021T061315Z"  # stamp of the last check the threshold was derived from
CLEAN_TOLERANCE = 2e-4
RETRIES = 3
RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "e1"
_CLK = re.compile(r"#clk,(\d+)\s*$")


def fit(points: list[tuple[int, int]], cycles_per_line: int) -> dict[str, float]:
    """points: (k, host_ns). Least-squares slope of cycles vs seconds."""
    t = [ns / 1e9 for _, ns in points]
    c = [k * cycles_per_line for k, _ in points]
    tm, cm = statistics.fmean(t), statistics.fmean(c)
    slope = sum((a - tm) * (b - cm) for a, b in zip(t, c)) / sum((a - tm) ** 2 for a in t)
    resid = [b - (cm + slope * (a - tm)) for a, b in zip(t, c)]
    return {"measured_hz": slope, "max_residual_s": max(abs(r) for r in resid) / slope}


def derive_threshold(raw: Path = RAW, until: str | None = None) -> dict[str, object]:
    """The rejection threshold from the accepted checks under ``raw``/<board>/clockcheck/ (see module doc),
    those stamped ``until`` or earlier if given."""
    groups: dict[tuple[str, str], list[tuple[Path, dict]]] = {}
    for f in sorted(raw.glob("*/clockcheck/*/clockcheck.json")):
        if until is not None and f.parent.name.split("_")[0] > until:
            continue
        clock = f.parent.name.split("_")[1]
        groups.setdefault((f.parent.parent.parent.name, clock), []).append((f, json.loads(f.read_text())))
    rows = []
    for (board, clock), checks in sorted(groups.items()):
        med = statistics.median(c["measured_hz"] for _, c in checks)
        for f, c in checks:
            off = c["measured_hz"] / med - 1.0
            rows.append({"run": f.parent.name, "board": board, "clock": clock, "measured_hz": c["measured_hz"],
                         "off_median": off, "max_residual_s": c["max_residual_s"],
                         "clean": abs(off) <= CLEAN_TOLERANCE})
    clean = [r["max_residual_s"] for r in rows if r["clean"]]
    return {"checks": rows, "clean": len(clean), "max_clean_residual_s": max(clean),
            "threshold_s": math.ceil(max(clean) * 1e3) / 1e3}


def attempt(args: argparse.Namespace) -> tuple[int, str, list[tuple[int, bytes]], list[tuple[int, int]]]:
    """Flash and read the #clk lines once: (status, openocd output, log, points)."""
    log: list[tuple[int, bytes]] = []
    points: list[tuple[int, int]] = []
    with serial.Serial(args.tty, args.baud, timeout=0.05) as port:
        port.reset_input_buffer()
        result = flash(args.cfg, args.image, None, args.adapter_serial)
        ocd = result.stdout + result.stderr
        if result.returncode != 0:
            sys.stderr.write(ocd)
            return 3, ocd, log, points
        deadline = time.monotonic() + args.timeout
        buf = b""
        try:
            while time.monotonic() < deadline and len(points) < LINES:
                # read(n) returns early only once n bytes are in, so ask for
                # what is waiting (at least 1): the timestamp is then the
                # arrival time, not the end of a read timeout.
                chunk = port.read(max(1, port.in_waiting))
                now = time.monotonic_ns()
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    log.append((now, line))
                    # Search, not startswith: the first line can carry UART
                    # noise from the reset after flashing.
                    m = _CLK.search(line.decode(errors="replace"))
                    if m:
                        points.append((int(m.group(1)), now))
        except serial.SerialException as e:
            sys.stderr.write(f"clockcheck: serial port lost: {e}\n")
            return 4, ocd, log, points
    return (0 if len(points) == LINES else 2), ocd, log, points


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--derive-threshold", action="store_true",
                    help="print the rejection threshold derived from the checks in data/raw up to DERIVED_UNTIL and exit")
    ap.add_argument("--cfg", action="append", help="OpenOCD config file; repeat for several")
    ap.add_argument("--adapter-serial", default="")
    ap.add_argument("--image", type=Path)
    ap.add_argument("--tty", default="/dev/ttyACM0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--nominal-hz", type=int, help="the image's cycles per line (its SYSCLK)")
    ap.add_argument("--out-dir", type=Path)
    ap.add_argument("--timeout", type=float, default=60.0)
    ap.add_argument("--max-residual-ms", type=float, default=MAX_RESIDUAL_S * 1e3)
    ap.add_argument("--retries", type=int, default=RETRIES, help="further attempts after a rejected fit")
    args = ap.parse_args(argv)
    if args.derive_threshold:
        d = derive_threshold(until=DERIVED_UNTIL)
        for r in d["checks"]:
            print(f"{r['board']:8} {r['clock']:8} {r['measured_hz'] / 1e6:10.5f} MHz {r['off_median'] * 1e6:+7.0f} ppm"
                  f" {r['max_residual_s'] * 1e3:7.3f} ms {'clean' if r['clean'] else '-':5} {r['run']}")
        print(f"{d['clean']} clean of {len(d['checks'])}; largest clean residual "
              f"{d['max_clean_residual_s'] * 1e3:.3f} ms -> threshold {d['threshold_s'] * 1e3:g} ms")
        return 0
    for name in ("cfg", "image", "nominal_hz", "out_dir"):
        if getattr(args, name) is None:
            ap.error(f"--{name.replace('_', '-')} is required")

    limit = args.max_residual_ms / 1e3
    args.out_dir.mkdir(parents=True, exist_ok=True)
    attempts: list[dict[str, object]] = []
    for n in range(1, args.retries + 2):
        status, ocd, log, points = attempt(args)
        if n > 1:  # the previous attempt's logs keep their number
            for name in ("clockcheck", "openocd"):
                (args.out_dir / f"{name}.log").rename(args.out_dir / f"{name}_attempt{n - 1}.log")
        (args.out_dir / "openocd.log").write_text(ocd)
        with (args.out_dir / "clockcheck.log").open("wb") as f:
            for ns, line in log:
                f.write(b"%d\t" % ns + line + b"\n")
        if status == 2:
            print(f"clockcheck: TIMEOUT, {len(points)} of {LINES} lines")
        if status:
            return status
        res = {"nominal_hz": args.nominal_hz, "fit_lines": f"k = 1..{LINES - 1}", **fit(points[1:], args.nominal_hz)}
        res["deviation"] = res["measured_hz"] / args.nominal_hz - 1.0
        res["span_s"] = (points[-1][1] - points[1][1]) / 1e9
        res["accepted"] = res["max_residual_s"] <= limit
        attempts.append({"attempt": n, **res})
        print(f"clockcheck: attempt {n}: {res['measured_hz'] / 1e6:.4f} MHz (nominal {args.nominal_hz / 1e6:g}, "
              f"{res['deviation'] * 100:+.3f}%, residual {res['max_residual_s'] * 1e3:.2f} ms"
              f"{'' if res['accepted'] else f' > {args.max_residual_ms:g} ms, rejected'})")
        if res["accepted"]:
            break
    res = {**res, "max_residual_limit_s": limit, "attempts": attempts}
    out = args.out_dir / ("clockcheck.json" if res["accepted"] else "clockcheck_rejected.json")
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"clockcheck: {'accepted' if res['accepted'] else 'REJECTED'} after {len(attempts)} "
          f"attempt{'s' * (len(attempts) > 1)} -> {out}")
    return 0 if res["accepted"] else 5


if __name__ == "__main__":
    sys.exit(main())
