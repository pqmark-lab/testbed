"""E2 without hardware: the host build of the client over SLIP through the link emulator.

Runs the same chain as a board run with the board replaced by
build/e2_client/host-thr/e2_client_host_slip (THROTTLE=on; host/ is the off build) on a pty:

    e2_client_host_slip --(SLIP on a pty)--> python -m emulator --profile P
        --(UDP)--> the ground server (ground/e2_server, or --server example:
                   scripts/e2_server.sh run <cell>), a fresh process per
                   trial (orchestrator.e2_servers)

and writes the client's lines to --out, exactly what a board prints on its
VCP. Then `orchestrator.e2_capture` turns them into E2 rows. Used to check
the pipeline (and the client above the UART driver) before the rig is
available; the numbers are host numbers, never E2 data.

    python -m orchestrator.e2_host --cell a --profile ideal --trials 5 --out runs/e2/a_ideal/client.log

With --ground <id> (registry grounds.yaml, not the laptop), the emulator and
the server run on that ground platform (orchestrator.e2_ground, started over
ssh in its mirror, docs/ground_station.md) and the pty becomes a TCP
connection to the emulator:

    e2_client_host_slip --(SLIP over TCP, the network)--> ground: emulator --(UDP, loopback)--> server

The client's lines go to --out and, over ssh, to the ground's server
controller; the ground's files (servers.log, server.csv, link.csv,
emulator.log) are copied back into --out's directory after the run.

    python -m orchestrator.e2_host --ground pi4b --cell a --profile ideal --trials 5 --out runs/e2_pi/client.log

Exit status: the client's (0 all trials ok, 1 some not), 2 on setup errors,
3 if the client was still running at --timeout (killed).
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from orchestrator.e2_ground import controller_cmd, emulator_cmd
from orchestrator.registry import load as load_registry

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "build" / "e2_client" / "host-thr" / "e2_client_host_slip"  # THROTTLE=on, the default since 2026-10-25


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def free_udp_ports(n: int) -> list[int]:
    """`n` different free UDP ports: every probe socket stays bound until all the numbers are read. Two
    free_udp_port() calls in a row can return the same number, since the first port is released before the second
    is chosen: 10 of 40,000 pairs on the laptop, whose ephemeral range under WSL's mirrored networking is 4,096
    ports (1/4096 predicts 9.8). The server and the emulator were then told to bind the same port and the second
    one died with EADDRINUSE (2026-11-20, the soak's run 53; the decision, 16:05Z)."""
    socks = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(n)]
    try:
        for s in socks:
            s.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in socks]
    finally:
        for s in socks:
            s.close()


READY_TIMEOUT_S = 30.0


def wait_ready(srv: subprocess.Popen, br: subprocess.Popen, run_dir: Path, first_trial: int,
               timeout: float = READY_TIMEOUT_S, poll_s: float = 0.02) -> str:
    """Wait until both sides are up instead of a fixed pause (the flaky host tests, 2026-11-13): the emulator has
    printed its "emulator: profile" line (the pty and the UDP socket are open; it forwards from then on) and the
    controller has logged trial `first_trial`'s server `ready` with its UDP port bound in server.csv. Returns "" when
    ready, else why not (a process exited, the port was not bound, or `timeout` passed)."""
    deadline = time.monotonic() + timeout
    emu_log, csv_path = run_dir / "emulator.log", run_dir / "server.csv"
    while True:
        if srv.poll() is not None:
            return "the server controller exited early"
        if br.poll() is not None:
            return "the emulator exited early"
        emu = emu_log.exists() and any(l.startswith("emulator: profile ")
                                       for l in emu_log.read_text(errors="replace").splitlines())
        srv_ready = False
        if csv_path.exists():
            for r in csv.DictReader(io.StringIO(csv_path.read_text(errors="replace"))):
                if r.get("event") == "ready" and r.get("trial") == str(first_trial):
                    if "NOT bound" in (r.get("note") or ""):
                        return f"trial {first_trial}'s server did not bind its UDP port"
                    srv_ready = True
                elif r.get("event") == "stop" and r.get("trial") == str(first_trial):
                    return f"trial {first_trial}'s server exited before binding its port"
        if emu and srv_ready:
            return ""
        if time.monotonic() > deadline:
            return (f"not ready after {timeout:g} s (emulator {'up' if emu else 'not up'}, "
                    f"server {'ready' if srv_ready else 'not ready'})")
        time.sleep(poll_s)


def run(cell: str, profile: str, trials: int, mtu: int, seed: int, link_seed: int, out: Path,
        timeout: float = 900.0, cookie: str = "on", client: Path = CLIENT, rto_ms: int = 1000,
        allow_rto_collapse: bool = False, app_timeout_ms: int = 30000, server: str = "own",
        retrans_rn: int = 3, trial_phase: str | None = None, server_rto_ms: int | None = None,
        first_trial: int = 0, e4: str | None = None, e4_corrupt_trial: int | None = None,
        e4_idle_s: int | None = None, pass_gap_s: float | None = None) -> int:
    """`retrans_rn` is the server's window (the host client is the RN 3 build);
    `server_rto_ms` defaults to `rto_ms`; `e4_idle_s` and `pass_gap_s`: E4 resume (two passes per trial)."""
    server_rto_ms = rto_ms if server_rto_ms is None else server_rto_ms
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("")
    srv_port, br_port = free_udp_ports(2)
    # for a failed test's evidence (tests/e2/evidence.py copies this directory): which ports this run was given
    (out.parent / "ports.txt").write_text(f"server_port={srv_port}\nbridge_port={br_port}\n")
    master, slave = os.openpty()
    srv = subprocess.Popen(controller_cmd(out, out.parent, cell, srv_port, mtu, cookie, trials, timeout, server,
                                          server_rto_ms, retrans_rn, seed, first_trial, e4=e4,
                                          e4_corrupt_trial=e4_corrupt_trial, e4_idle_s=e4_idle_s),
                           cwd=ROOT, stdout=(out.parent / "servers.log").open("w"), stderr=subprocess.STDOUT)
    br = subprocess.Popen(emulator_cmd(["--serial", os.ttyname(slave)], profile, link_seed, f"127.0.0.1:{br_port}",
                                       f"127.0.0.1:{srv_port}", out.parent / "link.csv", rto_ms, mtu,
                                       allow_rto_collapse, trial_phase, pass_gap_s=pass_gap_s),
                          cwd=ROOT, stdout=(out.parent / "emulator.log").open("w"), stderr=subprocess.STDOUT)
    try:
        why = wait_ready(srv, br, out.parent, first_trial)
        if why:
            print(f"e2_host: {why}; see servers.log / emulator.log / server.csv", file=sys.stderr)
            return 2
        with out.open("a") as fh:
            p = subprocess.run([str(client), "--cell", cell, "--fd", str(master), "--mtu", str(mtu),
                                "--trials", str(trials), "--seed", str(seed), "--gap-ms", "1000",
                                "--app-timeout-ms", str(app_timeout_ms), "--rto-ms", str(rto_ms),
                                "--first-trial", str(first_trial)],
                               pass_fds=(master,), stdout=fh, stderr=subprocess.STDOUT, timeout=timeout)
        return p.returncode
    finally:
        br.send_signal(signal.SIGINT)  # the emulator prints its summary on SIGINT
        try:
            br.wait(timeout=10)
        except subprocess.TimeoutExpired:
            br.kill()
        srv.send_signal(signal.SIGTERM)  # the controller stops the trial's server and closes server.csv
        try:
            srv.wait(timeout=10)
        except subprocess.TimeoutExpired:
            srv.kill()
        os.close(master)
        os.close(slave)


def ssh_hostname(host: str) -> str:
    """The address ssh connects to for `host` (an ssh alias resolves through ~/.ssh/config, not DNS)."""
    cfg = subprocess.run(["ssh", "-G", host], capture_output=True, text=True, check=True).stdout
    return next((ln.split(None, 1)[1] for ln in cfg.splitlines() if ln.startswith("hostname ")), host)


def run_remote(ground: str, cell: str, profile: str, trials: int, mtu: int, seed: int, link_seed: int, out: Path,
               timeout: float = 900.0, cookie: str = "on", client: Path = CLIENT, rto_ms: int = 1000,
               allow_rto_collapse: bool = False, app_timeout_ms: int = 30000, server: str = "own",
               retrans_rn: int = 3, trial_phase: str | None = None, server_rto_ms: int | None = None,
               first_trial: int = 0, port: int = 7000, via_ssh: bool = True) -> int:
    """As run(), with the emulator and the server on the ground platform `ground` (registry grounds.yaml).
    via_ssh=False starts the same ground command on this machine, in ROOT, and connects to 127.0.0.1
    (the tests: everything but ssh)."""
    import shlex
    import threading

    g = load_registry().grounds[ground]
    host, repo = g["host"], g["repo"]
    repo = repo[2:] if repo.startswith("~/") else repo  # ssh starts in the ground's home
    if not via_ssh:
        repo = str(ROOT)
    remote_dir = f"runs/e2_ground/{out.parent.name}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("")
    gcmd = (["python", "-m", "orchestrator.e2_ground", "--cell", cell, "--profile", profile, "--trials", str(trials),
             "--mtu", str(mtu), "--out-dir", remote_dir, "--listen", f"0.0.0.0:{port}", "--seed", str(seed),
             "--link-seed", str(link_seed), "--cookie", cookie, "--timeout", str(timeout), "--rto-ms", str(rto_ms),
             "--server", server, "--retrans-rn", str(retrans_rn), "--first-trial", str(first_trial)]
            + (["--server-rto-ms", str(server_rto_ms)] if server_rto_ms is not None else [])
            + (["--allow-rto-collapse"] if allow_rto_collapse else [])
            + (["--trial-phase", trial_phase] if trial_phase else []))
    gcmd[0] = ".venv/bin/python"
    remote = f"cd {shlex.quote(repo)} && rm -rf {shlex.quote(remote_dir)} && exec {shlex.join(gcmd)}"
    gnd = subprocess.Popen(["ssh", "-o", "BatchMode=yes", host, remote] if via_ssh else ["bash", "-c", remote],
                           stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, stderr=(out.parent / "ground.log").open("w"), text=True, bufsize=1)
    sock = None
    try:
        assert gnd.stdout is not None and gnd.stdin is not None
        line = gnd.stdout.readline()
        if not line.startswith("e2_ground: listening on "):
            print(f"e2_host: ground {ground} did not start ({line.strip() or 'no output'}); see ground.log",
                  file=sys.stderr)
            return 2
        addr = ssh_hostname(host) if via_ssh else "127.0.0.1"
        sock = socket.create_connection((addr, int(line.rsplit(" ", 1)[1])), timeout=10)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(None)
        threading.Thread(target=lambda: [None for _ in gnd.stdout], daemon=True).start()  # keep ssh's stdout drained
        p = subprocess.Popen([str(client), "--cell", cell, "--fd", str(sock.fileno()), "--mtu", str(mtu),
                              "--trials", str(trials), "--seed", str(seed), "--gap-ms", "1000",
                              "--app-timeout-ms", str(app_timeout_ms), "--rto-ms", str(rto_ms),
                              "--first-trial", str(first_trial)],
                             pass_fds=(sock.fileno(),), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             bufsize=1)
        assert p.stdout is not None
        deadline = time.monotonic() + timeout
        timer = threading.Timer(timeout, p.kill)
        timer.start()
        with out.open("a") as fh:
            for ln in p.stdout:  # each line to the local log and to the ground's server controller
                fh.write(ln)
                fh.flush()
                try:
                    gnd.stdin.write(ln)
                    gnd.stdin.flush()
                except BrokenPipeError:
                    pass
        timer.cancel()
        rc = p.wait()
        if time.monotonic() >= deadline:
            raise subprocess.TimeoutExpired(str(client), timeout)
        return rc
    finally:
        if sock is not None:
            sock.close()
        if gnd.stdin is not None:
            try:
                gnd.stdin.close()  # e2_ground stops the emulator and the controller
            except BrokenPipeError:
                pass
        try:
            gnd.wait(timeout=30)
        except subprocess.TimeoutExpired:
            gnd.kill()
        subprocess.run(["rsync", "-a", f"{host}:{repo}/{remote_dir}/" if via_ssh else f"{repo}/{remote_dir}/",
                        f"{out.parent}/",
                        "--exclude=client.log"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cell", required=True, choices=list("abcdefgh"))
    ap.add_argument("--profile", default="ideal")
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--mtu", type=int, default=0, help="default: min(1400, the profile's MTU)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--link-seed", type=int, default=1)
    ap.add_argument("--cookie", default="on", choices=["on", "off"])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--client", type=Path, default=CLIENT, help="e2_client_host_slip binary (default: the host build)")
    ap.add_argument("--timeout", type=float, default=900.0, help="seconds before the client is killed (exit 3)")
    ap.add_argument("--rto-ms", type=int, default=1000, help="client DTLS initial retransmission timeout")
    ap.add_argument("--allow-rto-collapse", action="store_true", help="see emulator --allow-rto-collapse")
    ap.add_argument("--app-timeout-ms", type=int, default=30000, help="echo deadline (the board's APP_TIMEOUT_MS)")
    ap.add_argument("--server", default="own", choices=["own", "example"])
    ap.add_argument("--retrans-rn", type=int, default=3, choices=[3, 16, 255], help="the ground server's build")
    ap.add_argument("--trial-phase", help="emulator --trial-phase (default: restart, or the profile's)")
    ap.add_argument("--server-rto-ms", type=int, help="the server's initial timeout (default --rto-ms)")
    ap.add_argument("--first-trial", type=int, default=0, help="start at this trial (resume)")
    ap.add_argument("--ground", help="ground platform (registry grounds.yaml) for the emulator and the server "
                                     "(default: this machine)")
    ap.add_argument("--ground-port", type=int, default=7000, help="the ground emulator's TCP port (--ground)")
    args = ap.parse_args(argv)
    if not args.client.exists():
        print(f"e2_host: {args.client} missing; make -C firmware/e2_client host", file=sys.stderr)
        return 2
    mtu = args.mtu
    if mtu == 0:
        from emulator import load_profile
        mtu = min(1400, load_profile(args.profile).mtu_bytes)
    common = dict(timeout=args.timeout, cookie=args.cookie, client=args.client, rto_ms=args.rto_ms,
                  allow_rto_collapse=args.allow_rto_collapse, app_timeout_ms=args.app_timeout_ms,
                  server=args.server, retrans_rn=args.retrans_rn, trial_phase=args.trial_phase,
                  server_rto_ms=args.server_rto_ms, first_trial=args.first_trial)
    try:
        if args.ground is not None and load_registry().grounds[args.ground]["host"] != "localhost":
            return run_remote(args.ground, args.cell, args.profile, args.trials, mtu, args.seed, args.link_seed,
                              args.out, port=args.ground_port, **common)
        return run(args.cell, args.profile, args.trials, mtu, args.seed, args.link_seed, args.out, **common)
    except subprocess.TimeoutExpired:
        print(f"e2_host: client still running after {args.timeout:g} s; killed", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
