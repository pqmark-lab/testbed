"""The ground half of an E2 run, on the ground platform: the server controller and the link emulator.

What orchestrator.e2_host (host client) or scripts/e2_run.sh board (the
L552) starts locally, for a ground platform other than the laptop
(registry grounds.yaml; docs/ground_station.md):

    host client (laptop) --SLIP over TCP--> python -m emulator --serial-listen  (--listen)
    L552 --SLIP--> FTDI on the ground --> python -m emulator --serial TTY       (--serial)
        then --(UDP, loopback)--> ground server, one per trial (orchestrator.e2_servers)

The client's output lines arrive on stdin (over ssh, from e2_host --ground)
and are written to OUT_DIR/client.log as they come: the server controller
follows that file to restart the server per trial, exactly as it follows
the client's log in a local run. Prints `e2_ground: listening on PORT`
when the emulator accepts connections (--listen), or `e2_ground: ready
serial TTY` when it has opened the FTDI (--serial). Writes OUT_DIR/ground.json:
the controller's and the emulator's command lines as run here, and their
ports. Stops when stdin closes (the client is done), the emulator first
(SIGINT, it prints its summary), then the controller (SIGTERM). If the
emulator exits while stdin is still open (the FTDI was lost), it stops at
once with status 5, so the board side sees a link fault.

    ssh ground-host 'cd ~/PQC_testbed && .venv/bin/python -m orchestrator.e2_ground --cell a \\
        --profile ideal --trials 5 --mtu 1400 --out-dir runs/e2_ground/a_ideal --listen 0.0.0.0:7000'

Exit status: the controller's (0 every trial got a server), 2 on setup errors, 5 if the emulator
exited before stdin closed (link fault), 6 if the emulator did not stop within EMULATOR_STOP_S of SIGINT and was
killed: it then wrote no summary and no link.csv.meta.json, so the run has no link record and must not read as a
success (2026-11-16: a CI run of test_ground_half_over_serial_end_to_end ended with exit 0 and no meta).
"""

from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def controller_cmd(live: Path, out_dir: Path, cell: str, port: int, mtu: int, cookie: str, trials: int,
                   timeout: float, server: str, server_rto_ms: int, retrans_rn: int, seed: int,
                   first_trial: int, hold_session: bool = False, e4: str | None = None,
                   e4_corrupt_trial: int | None = None, e4_idle_s: int | None = None) -> list[str]:
    """orchestrator.e2_servers, following the client's output in `live`."""
    return [sys.executable, "-m", "orchestrator.e2_servers", "--live", str(live), "--cell", cell,
            "--port", str(port), "--mtu", str(mtu), "--cookie", cookie, "--trials", str(trials),
            "--out-dir", str(out_dir), "--timeout", str(timeout), "--server", server,
            "--rto-ms", str(server_rto_ms), "--retrans-rn", str(retrans_rn), "--seed", str(seed),
            "--first-trial", str(first_trial)] + (["--hold-session"] if hold_session else []) \
        + (["--e4", e4] if e4 else []) + (["--e4-corrupt-trial", str(e4_corrupt_trial)] if e4 and e4_corrupt_trial is not None else []) \
        + (["--e4-idle-s", str(e4_idle_s)] if e4 and e4_idle_s else [])


def emulator_cmd(mcu: list[str], profile: str, link_seed: int, udp_bind: str, udp_peer: str, log: Path,
                 rto_ms: int, mtu: int, allow_rto_collapse: bool, trial_phase: str | None,
                 flights: list[str] | tuple[str, ...] = (), pass_gap_s: float | None = None) -> list[str]:
    """python -m emulator; `mcu` is its MCU side: ["--serial", tty, "--baud", b] or ["--serial-listen", host:port];
    `flights` its --flight SIDE:RTO_MS:BYTES checks (scripts/e2_run.sh)."""
    return ([sys.executable, "-m", "emulator", "--profile", profile, "--seed", str(link_seed), *mcu,
             "--udp-bind", udp_bind, "--udp-peer", udp_peer, "--log", str(log), "--rto-ms", str(rto_ms),
             "--mtu", str(mtu)]
            + (["--allow-rto-collapse"] if allow_rto_collapse else [])
            + [a for f in flights for a in ("--flight", f)]
            + (["--trial-phase", trial_phase] if trial_phase else [])
            + (["--passes", "2", "--pass-gap-s", f"{pass_gap_s:g}"] if pass_gap_s is not None else []))


EMULATOR_STOP_S = 10.0


def stop(proc: subprocess.Popen, sig: int, timeout: float = EMULATOR_STOP_S) -> bool:
    """Send `sig`, wait up to `timeout` s; kill it if it is still running. True if it had to be killed."""
    proc.send_signal(sig)
    try:
        proc.wait(timeout=timeout)
        return False
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        return True


def main(argv: list[str] | None = None) -> int:
    from orchestrator.e2_host import free_udp_ports

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cell", required=True, choices=list("abcdefgh"))
    ap.add_argument("--profile", required=True)
    ap.add_argument("--trials", type=int, required=True)
    ap.add_argument("--mtu", type=int, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    mcu = ap.add_mutually_exclusive_group(required=True)
    mcu.add_argument("--listen", help="HOST:PORT for a host client's SLIP over TCP (port 0: any)")
    mcu.add_argument("--serial", help="the FTDI on this machine (a board run), e.g. /dev/serial/by-id/usb-FTDI_...")
    ap.add_argument("--baud", type=int, default=115200, help="with --serial")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--link-seed", type=int, default=1)
    ap.add_argument("--cookie", default="on", choices=["on", "off"])
    ap.add_argument("--timeout", type=float, default=900.0)
    ap.add_argument("--rto-ms", type=int, default=1000, help="the client's RTO (the emulator's collapse check)")
    ap.add_argument("--server-rto-ms", type=int, help="default --rto-ms")
    ap.add_argument("--allow-rto-collapse", action="store_true")
    ap.add_argument("--server", default="own", choices=["own", "example"])
    ap.add_argument("--retrans-rn", type=int, default=3, choices=[3, 16, 255])
    ap.add_argument("--trial-phase")
    ap.add_argument("--flight", action="append", default=[], metavar="SIDE:RTO_MS:BYTES",
                    help="the emulator's flight check (repeatable; scripts/e2_run.sh)")
    ap.add_argument("--first-trial", type=int, default=0)
    ap.add_argument("--hold-session", action="store_true", help="the server keeps idle sessions open (E3)")
    ap.add_argument("--wake-preamble-ms", type=float, help="the emulator's wake preamble towards the MCU (stop1lp)")
    ap.add_argument("--e4", help="E4: the scheme the server delivers (orchestrator.e2_servers --e4)")
    ap.add_argument("--e4-corrupt-trial", type=int, help="E4: the trial whose signature has one bit flipped")
    ap.add_argument("--e4-idle-s", type=int, help="E4 resume: the server ends a session this long without progress")
    ap.add_argument("--pass-gap-s", type=float, help="E4 resume: two passes per trial, this gap between them")
    args = ap.parse_args(argv)

    out_dir = args.out_dir if args.out_dir.is_absolute() else ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    live = out_dir / "client.log"
    live.write_text("")
    srv_port, br_port = free_udp_ports(2)  # two different ports (e2_host.free_udp_ports)
    ctl = controller_cmd(live, out_dir, args.cell, srv_port, args.mtu, args.cookie, args.trials, args.timeout,
                         args.server, args.server_rto_ms or args.rto_ms, args.retrans_rn, args.seed, args.first_trial,
                         args.hold_session, args.e4, args.e4_corrupt_trial, args.e4_idle_s)
    pre = ["--wake-preamble-ms", f"{args.wake_preamble_ms:g}"] if args.wake_preamble_ms is not None else []
    emu = emulator_cmd(["--serial", args.serial, "--baud", str(args.baud), *pre] if args.serial else
                       ["--serial-listen", args.listen], args.profile, args.link_seed, f"127.0.0.1:{br_port}",
                       f"127.0.0.1:{srv_port}", out_dir / "link.csv", args.rto_ms, args.mtu,
                       args.allow_rto_collapse, args.trial_phase, args.flight, args.pass_gap_s)
    (out_dir / "ground.json").write_text(json.dumps(
        {"controller": ctl[1:], "emulator": emu[1:], "python": sys.executable, "server_port": srv_port,
         "bridge_port": br_port, "mcu": "serial" if args.serial else "tcp"}, indent=1) + "\n")
    srv = subprocess.Popen(ctl, cwd=ROOT, stdout=(out_dir / "servers.log").open("w"), stderr=subprocess.STDOUT)
    br = subprocess.Popen(emu, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    emu_log = (out_dir / "emulator.log").open("w")
    drain = threading.Thread(target=lambda: emu_log.writelines(br.stdout), daemon=True)  # type: ignore[arg-type]
    rc_fault = 0
    try:
        assert br.stdout is not None
        for line in br.stdout:  # up to the ready line; then a thread copies the rest
            emu_log.write(line)
            emu_log.flush()
            if (line.startswith("emulator: profile ") and "serial<->udp" in line if args.serial  # FTDI open
                    else line.startswith("emulator: listening on ")):
                drain.start()
                break
        else:
            print("e2_ground: the emulator exited before it was ready; see emulator.log", file=sys.stderr)
            return 2
        time.sleep(0.5)
        if srv.poll() is not None:
            print("e2_ground: the server controller exited early; see servers.log", file=sys.stderr)
            return 2
        # ready only once both are up: scripts/e2_run.sh and e2_host wait for this line
        print(f"e2_ground: ready serial {args.serial}" if args.serial else
              f"e2_ground: listening on {line.rsplit(':', 1)[1].strip()}", flush=True)

        def copy() -> None:
            with live.open("a") as fh:
                for line in sys.stdin:  # the client's lines, until the client side closes the pipe
                    fh.write(line)
                    fh.flush()

        reader = threading.Thread(target=copy, daemon=True)
        reader.start()
        while reader.is_alive():
            if br.poll() is not None:  # the emulator died with the client still running: the link is gone
                print("e2_ground: the emulator exited during the run (link fault); see emulator.log",
                      file=sys.stderr, flush=True)
                rc_fault = 5
                break
            reader.join(timeout=0.2)
    finally:
        emu_killed = stop(br, signal.SIGINT)  # the emulator prints its summary and writes its meta on SIGINT
        if drain.is_alive():
            drain.join(timeout=5)
        emu_log.close()
        if srv.poll() is None:
            srv.send_signal(signal.SIGTERM)  # the controller stops the trial's server and closes server.csv
        try:
            srv.wait(timeout=10)
        except subprocess.TimeoutExpired:
            srv.kill()
            srv.wait()
    if rc_fault:
        return rc_fault
    if emu_killed:
        print(f"e2_ground: the emulator did not stop within {EMULATOR_STOP_S:g} s of SIGINT and was killed: "
              "no link summary, no link.csv.meta.json; see emulator.log", file=sys.stderr, flush=True)
        return 6
    return srv.returncode if srv.returncode >= 0 else 1


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # ssh closing stdin ends the run, not a hangup
    sys.exit(main())
