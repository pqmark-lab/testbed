"""A fresh ground server per E2 trial (stage 8c; our own server since stage 9).

The example server keeps one DTLS session per peer address and, after the
echo, blocks without a timeout until the client's close_notify arrives
(examples/server/server.c, the wolfSSL_dtls13_has_pending_msg loop). On a
lossy link one lost close_notify or echo leaves it deaf to every later
ClientHello from the same address (2026-10-21, leo_narrow). So each trial
gets its own server process:

    python -m orchestrator.e2_servers --live RUN/vcp.live --cell a --port 11111 --mtu 256 \\
        --cookie off --trials 10 --out-dir RUN [--server own|example --rto-ms 1000 --retrans-rn 3 --seed 1]

--server own (default) is ground/e2_server (build/ground/e2_server[-rn<n>]/
e2_server): it takes the run's cookie, RTO (--rto-ms / 1000 s) and
retransmission window (the -rn<n> builds), and seeds its DRBG with
--seed + trial. --server example is wolfSSL's example server
(scripts/e2_server.sh run), kept for regression comparisons: wolfSSL's
default 1 s timer and 3-entry window, unseeded.

starts the server for trial 0, then follows the client's output as it is
written (--live). When trial t's e2_raw row appears (the client prints it
last, after the trial's flight lines), the server of trial t gets SIGTERM
and, if trials remain, the one for trial t + 1 is started and waited for
until its UDP port is bound. The client's GAP_MS pause before each trial
covers the restart; the logged restart time shows whether it did.

Writes RUN/server.csv (trial,event,utc,t_s,pid,rc,note; event start | ready
| stop; t_s from this process's start), and RUN/server_t<NN>.log per trial.
Stops at the client's #end line, at --timeout, or on SIGTERM / SIGINT,
always stopping the running server first. Exit status 0 if every trial got
a server that bound its port, else 1.
"""

from __future__ import annotations

import argparse
import csv
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from orchestrator.e2_capture import parse_log

ROOT = Path(__file__).resolve().parents[1]
SERVER_COLUMNS = ["trial", "event", "utc", "t_s", "pid", "rc", "note"]
SERVERS = ("own", "example")


def own_server_bin(retrans_rn: int = 3) -> Path:
    return ROOT / "build" / "ground" / ("e2_server" if retrans_rn == 3 else f"e2_server-rn{retrans_rn}") / "e2_server"


E4_SCHEMES = ("mldsa44", "mldsa44_extmu", "slhdsa128s", "lms", "ecdsa")


def server_cmd(server: str, cell: str, port: int, mtu: int, cookie: str, rto_ms: int = 1000,
               retrans_rn: int = 3, seed: int = 1, hold_session: bool = False, e4: str | None = None,
               e4_corrupt: bool = False, e4_idle_s: int | None = None) -> list[str]:
    """The command line of one trial's server."""
    if server == "example":
        return ["bash", str(ROOT / "scripts" / "e2_server.sh"), "run", cell, str(port), str(mtu), cookie]
    return [str(own_server_bin(retrans_rn)), "--cell", cell, "--port", str(port), "--mtu", str(mtu),
            "--cookie", cookie, "--rto-s", str(rto_ms // 1000), "--seed", str(seed),
            "--certs", str(ROOT / "data" / "certs" / "test")] + (["--hold-session"] if hold_session else []) \
        + (["--e4-dir", str(ROOT / "ground" / "e4_vectors"), "--e4-scheme", e4] if e4 else []) \
        + (["--e4-corrupt"] if e4 and e4_corrupt else []) \
        + (["--e4-idle-s", str(e4_idle_s)] if e4 and e4_idle_s else [])


def udp_port_bound(port: int) -> bool:
    """True if some socket is bound to UDP `port` (IPv4 or IPv6)."""
    want = f":{port:04X}"
    for name in ("/proc/net/udp", "/proc/net/udp6"):
        try:
            lines = Path(name).read_text().splitlines()[1:]
        except OSError:
            continue
        if any(line.split()[1].endswith(want) for line in lines if len(line.split()) > 1):
            return True
    return False


class Servers:
    def __init__(self, cell: str, port: int, mtu: int, cookie: str, out_dir: Path, server: str = "own",
                 rto_ms: int = 1000, retrans_rn: int = 3, seed: int = 1, hold_session: bool = False,
                 e4: str | None = None, e4_corrupt_trial: int | None = None, e4_idle_s: int | None = None) -> None:
        self.args = (server, cell, port, mtu, cookie, rto_ms, retrans_rn)
        self.hold_session = hold_session
        self.e4, self.e4_corrupt_trial = e4, e4_corrupt_trial  # E4: the scheme; the trial whose signature is corrupted
        self.e4_idle_s = e4_idle_s  # E4 resume: the server ends a session this long without progress
        self.seed = seed
        self.port = port
        self.out_dir = out_dir
        self.t0 = time.monotonic()
        self.proc: subprocess.Popen[bytes] | None = None
        self.trial = -1
        self.ok = True
        self.fh = (out_dir / "server.csv").open("w", newline="")
        self.w = csv.DictWriter(self.fh, fieldnames=SERVER_COLUMNS, lineterminator="\n")
        self.w.writeheader()

    def log(self, event: str, pid: int | str = "", rc: int | str = "", note: str = "") -> None:
        self.w.writerow({"trial": self.trial, "event": event,
                         "utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                         "t_s": f"{time.monotonic() - self.t0:.3f}", "pid": pid, "rc": rc, "note": note})
        self.fh.flush()

    def start(self, trial: int, ready_timeout: float = 5.0) -> None:
        self.trial = trial
        out = (self.out_dir / f"server_t{trial:02d}.log").open("wb")
        cmd = server_cmd(*self.args, seed=self.seed + trial, hold_session=self.hold_session, e4=self.e4,
                         e4_corrupt=self.e4_corrupt_trial is not None and trial == self.e4_corrupt_trial,
                         e4_idle_s=self.e4_idle_s)
        self.proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT)
        out.close()
        self.log("start", self.proc.pid, note=" ".join(cmd[2:] if self.args[0] == "example" else
                                                         [Path(cmd[0]).parent.name] + cmd[1:-2]))
        t = time.monotonic()
        while time.monotonic() - t < ready_timeout:
            if self.proc.poll() is not None:
                self.ok = False
                self.log("stop", self.proc.pid, self.proc.returncode, "exited before binding its port")
                self.proc = None
                return
            if udp_port_bound(self.port):
                self.log("ready", self.proc.pid, note=f"udp {self.port} bound after {time.monotonic() - t:.3f} s")
                return
            time.sleep(0.005)
        self.ok = False
        self.log("ready", self.proc.pid, note=f"udp {self.port} NOT bound after {ready_timeout:g} s")

    def stop(self, note: str = "") -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
                note = (note + "; " if note else "") + "SIGKILL after 5 s"
        self.log("stop", self.proc.pid, self.proc.returncode, note)
        self.proc = None

    def session_ended(self) -> bool:
        """The open trial's own server has finished a session: its log holds a #srow line (e2_server prints one as
        a session ends, after the client's close_notify or a failure). Always true for the example server."""
        if self.args[0] != "own" or self.trial < 0:
            return True
        try:
            return "\n#srow," in "\n" + (self.out_dir / f"server_t{self.trial:02d}.log").read_text(errors="replace")
        except OSError:
            return False

    def close(self) -> None:
        self.stop("controller exit")
        self.fh.close()


# The client prints a trial's row after sending its close_notify; the server may not have read it yet (under load the
# controller stopped it first: server_result stopped_after_echo instead of ok, the test_a_lost_close_notify race,
# 2026-10-25 to 2026-11-05). Before stopping a completed trial's own server the controller waits for that server's
# session to end (its #srow line), at most SESSION_END_GRACE_S; a close_notify really lost waits it out.
#
# 2026-11-16 (the ruling, 23:39Z): from 2026-11-05 this grace was 2.0 s and applied after every trial.
# A failed handshake never ends its session by itself (its #srow comes only at SIGTERM), so after every failure the
# swap came 2 s after the row, while the client starts its next trial E2_GAP_MS (1000 ms) after it: the next
# trial's first ClientHello met the previous trial's server (e2.json server_margin < 0; server_late in e2.csv). Now
# (1) the grace applies only after an ok row: a failed trial's server is stopped at once; (2) it is capped well under
# the client's gap (orchestrator/run.py refuses a campaign whose gap is not at least GRACE_GAP_FACTOR times it).
SESSION_END_GRACE_S = 0.4
# The client's results of a completed session, the ones whose close_notify it sent (firmware/e2_client/e2_client.c:
# wolfSSL_shutdown on the success path; "stack_saturated" is a completed "ok" whose stack paint saturated, the experimenter's
# review): only these wait for the session's end.
COMPLETED_RESULTS = ("ok", "stack_saturated")
GRACE_GAP_FACTOR = 2.0  # the client's gap must be at least this many graces (run.py pre-flight)


def follow(live: Path, servers: Servers, trials: int, timeout: float, poll_s: float = 0.02, first: int = 0) -> None:
    stopping = False

    def _stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    servers.start(first)
    deadline = time.monotonic() + timeout
    done = first  # the client runs trials first..trials-1 (FIRST_TRIAL on resume)
    while not stopping and time.monotonic() < deadline:
        text = live.read_text(errors="replace") if live.exists() else ""
        parsed = parse_log(text)
        rows = len(parsed["rows"])
        while done < first + rows:
            result = parsed["rows"][done - first]["result"]
            if result in COMPLETED_RESULTS:  # only a completed session can still be reading its close_notify
                grace = time.monotonic() + SESSION_END_GRACE_S
                while not servers.session_ended() and time.monotonic() < grace and not stopping:
                    time.sleep(poll_s)
            servers.stop(f"after trial {done} ({result})")
            done += 1
            if done < trials:
                servers.start(done)
        if parsed["end"] is not None or done >= trials:
            break
        time.sleep(poll_s)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", type=Path, required=True, help="the client's output, as it is written")
    ap.add_argument("--cell", required=True, choices=list("abcdefgh"))
    ap.add_argument("--port", type=int, default=11111)
    ap.add_argument("--mtu", type=int, default=1400)
    ap.add_argument("--cookie", default="on", choices=["on", "off"])
    ap.add_argument("--trials", type=int, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--timeout", type=float, default=3600.0)
    ap.add_argument("--server", default="own", choices=SERVERS)
    ap.add_argument("--rto-ms", type=int, default=1000, help="own server: initial DTLS timeout (whole seconds)")
    ap.add_argument("--retrans-rn", type=int, default=3, choices=[3, 16, 255], help="own server: the -rn<n> build for n != 3")
    ap.add_argument("--seed", type=int, default=1, help="own server: DRBG seed of trial 0 (trial t: seed + t)")
    ap.add_argument("--first-trial", type=int, default=0, help="the client starts at this trial (resume)")
    ap.add_argument("--e4", choices=E4_SCHEMES, help="own server: E4 delivery of the image and this scheme's signature")
    ap.add_argument("--e4-corrupt-trial", type=int, help="E4: the trial whose signature has one bit flipped")
    ap.add_argument("--e4-idle-s", type=int, help="E4 resume: end a session after this many s without the request "
                                                  "or an ack, so the next pass's session can be accepted")
    ap.add_argument("--hold-session", action="store_true",
                    help="own server: keep an idle session open without DTLS timeouts (E3 session runs)")
    args = ap.parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.hold_session and args.server != "own":
        print("e2_servers: --hold-session needs the own server", file=sys.stderr)
        return 2
    if args.server == "own" and not own_server_bin(args.retrans_rn).exists():
        print(f"e2_servers: {own_server_bin(args.retrans_rn)} missing; make -C ground/e2_server"
              + (" RETRANS_RN=16" if args.retrans_rn == 16 else ""), file=sys.stderr)
        return 2
    servers = Servers(args.cell, args.port, args.mtu, args.cookie, args.out_dir, args.server, args.rto_ms,
                      args.retrans_rn, args.seed, args.hold_session, args.e4, args.e4_corrupt_trial, args.e4_idle_s)
    try:
        follow(args.live, servers, args.trials, args.timeout, first=args.first_trial)
    finally:
        servers.close()
    return 0 if servers.ok else 1


if __name__ == "__main__":
    sys.exit(main())
