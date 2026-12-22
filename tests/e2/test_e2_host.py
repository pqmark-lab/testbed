"""Host build of the E2 DTLS 1.3 client (wolfSSL) against wolfSSL's example server.

The board's link (SLIP over USART2) is replaced by link_udp_host.c; everything
above link_iface.h is the board's code. Needs make, a C compiler and the
example server (`bash scripts/e2_server.sh build`, out of tree in
build/wolfssl-host/); skipped otherwise.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from tests.e2 import evidence
from tests.e2.ports import free_udp_port, wait_bound

ROOT = Path(__file__).resolve().parents[2]
CLIENT_DIR = ROOT / "firmware" / "e2_client"
CLIENT = ROOT / "build" / "e2_client" / "host-thr" / "e2_client_host"  # THROTTLE=on, the default
SERVER = ROOT / "build" / "wolfssl-host" / "examples" / "server" / "server"

pytestmark = [
    pytest.mark.skipif(shutil.which("make") is None or shutil.which("cc") is None,
                       reason="needs make and a C compiler"),
    pytest.mark.skipif(not SERVER.exists(), reason="example server not built (scripts/e2_server.sh build)"),
    pytest.mark.skipif(not (ROOT / "libs" / "wolfssl" / "wolfssl" / "ssl.h").exists(),
                       reason="libs/wolfssl submodule not checked out"),
]


@pytest.fixture(scope="module")
def client() -> Path:
    subprocess.run(["make", "-s", "-j8", "-C", str(CLIENT_DIR), "host"], check=True, capture_output=True)
    # the ground server (stage 9), the default of orchestrator.e2_host
    subprocess.run(["make", "-s", "-C", str(ROOT / "ground" / "e2_server")], check=True, capture_output=True)
    return CLIENT


# free_udp_port and wait_bound: tests/e2/ports.py (a port outside the ephemeral range; the server's own socket).

def run_cell(client: Path, cell: str, mtu: int = 1400, trials: int = 1, cookie: str = "on",
             server: str = "example") -> tuple[int, list[str]]:
    from orchestrator.e2_servers import server_cmd
    port = free_udp_port()
    # The server's output goes to a file and the client's is kept whole, for tests/e2/evidence.py: if the test
    # fails, both are written under build/pytest/e2_failures/ (pytest -q truncates `lines` in an assertion).
    run = {"cell": cell, "port": port, "mtu": mtu, "trials": trials, "cookie": cookie, "server_impl": server,
           "rc": "client not run"}
    evidence.CELL_RUNS.append(run)
    with tempfile.TemporaryFile() as srv_out:
        srv = subprocess.Popen(server_cmd(server, cell, port, mtu, cookie), stdout=srv_out, stderr=subprocess.STDOUT)
        try:
            wait_bound(port, srv)
            p = subprocess.run([str(client), "--cell", cell, "--port", str(port), "--mtu", str(mtu),
                                "--trials", str(trials), "--gap-ms", "100"],
                               capture_output=True, text=True, timeout=60)
            run.update(rc=p.returncode, stdout=p.stdout, stderr=p.stderr, server_alive_after_client=srv.poll() is None)
        finally:
            srv.kill()
            srv.wait()
            srv_out.seek(0)
            run["server"] = srv_out.read().decode(errors="replace")
    return p.returncode, p.stdout.splitlines()


def rows(lines: list[str]) -> list[dict[str, str]]:
    body = [ln for ln in lines if not ln.startswith("#")]
    return list(csv.DictReader(io.StringIO("\n".join(body))))


def flights(lines: list[str]) -> list[list[str]]:
    return [ln.split(",")[1:] for ln in lines if ln.startswith("#flight,")]


# Server certificate chain bytes grow with the signature: P-256 < ML-DSA-44 < ML-DSA-65.
@pytest.mark.parametrize("cell,kex,auth", [
    ("a", "X25519MLKEM768", "p256"), ("b", "X25519MLKEM768", "mldsa44"), ("c", "X25519MLKEM768", "mldsa65"),
    ("d", "ML-KEM-768", "p256"), ("e", "X25519MLKEM768", "psk"), ("f", "X25519", "p256"),
    ("g", "ML-KEM-768", "psk"), ("h", "ML-KEM-768", "mldsa44"),
])
def test_every_cell_completes_over_udp(client, cell, kex, auth):
    rc, lines = run_cell(client, cell)
    assert rc == 0, lines
    assert lines[0].startswith("#e2_client,board=host,") and lines[-1] == "#end,0"
    (r,) = rows(lines)
    assert (r["cell"], r["kex"], r["auth"], r["result"]) == (cell, kex, auth, "ok"), lines
    assert r["counter"] == "clock_monotonic_ns" and r["e2_raw_schema"] == "2"
    assert (r["hs_result"], r["app_result"], r["app_retries"], r["rx_crc_dropped"]) == ("ok", "ok", "0", "0"), lines
    hs = [f for f in flights(lines) if f[2] == "hs"]
    assert int(r["flights"]) == len(hs) >= 4
    assert int(r["bytes_up"]) == sum(int(f[5]) for f in hs if f[3] == "up")
    assert int(r["bytes_down"]) == sum(int(f[5]) for f in hs if f[3] == "down")
    assert int(r["datagrams_up"]) + int(r["datagrams_down"]) == sum(int(f[4]) for f in hs)
    assert int(r["records_down"]) >= int(r["datagrams_down"])
    # One unexplained failure of this test in 25 full runs under full CPU load (stage 10b, TASKS): the
    # client output goes with each assertion so the next one can be diagnosed.
    assert r["timeouts"] == "0" and r["retx_rounds"] == "0" and r["heap_failures"] == "0", lines
    assert int(r["peak_heap"]) > 0 and int(r["peak_stack"]) > 0
    # The 64-byte record and its echo: same size both ways.
    app = [f for f in flights(lines) if f[2] == "app"]
    assert app[0][3] == "up" and any(f[3] == "down" and f[5] == app[0][5] for f in app)
    if kex != "X25519":
        # The ML-KEM encapsulation key (1184 B) goes up in CH1 and again in CH2
        # after the cookie HRR; when CH1 would not fit one datagram, wolfSSL
        # sends CH1 with an empty key share and the key goes up once.
        assert int(r["bytes_up"]) > (1184 if int(hs[0][5]) < 1184 else 2 * 1184)


def test_mldsa_certificates_cost_bytes_down(client):
    down = {}
    for cell in "abc":
        rc, lines = run_cell(client, cell)
        assert rc == 0
        down[cell] = int(rows(lines)[0]["bytes_down"])
    assert down["a"] < down["b"] < down["c"]
    assert down["c"] - down["a"] > 2 * 1952 + 3309  # ML-DSA-65 pk + 2 signatures, roughly


def test_small_mtu_fragments_but_completes(client):
    rc, lines = run_cell(client, "a", mtu=256)
    assert rc == 0
    r = rows(lines)[0]
    assert int(r["datagrams_down"]) > 5 and int(r["records_up"]) >= int(r["datagrams_up"])
    assert all(int(f[5]) <= 256 * int(f[4]) for f in flights(lines))


def test_trials_are_seeded_and_independent(client):
    # Our own server, not wolfSSL's example server: the example server closes its UDP socket after each connection
    # and binds a new one, so under load trial 1's ClientHello could meet a closed port and end in -308 within
    # about 2 ms (2026-12-12 gate; the ruling (a), 2026-12-12 09:45 ET). Ours binds once per run.
    rc, lines = run_cell(client, "f", trials=2, server="own")
    assert rc == 0
    a, b = rows(lines)
    assert (a["trial"], a["seed"], b["trial"], b["seed"]) == ("0", "1", "1", "2")
    # the same handshake bytes, retransmissions apart: under load a DTLS resend at RTO 1 s adds a datagram to one
    # trial (473 against 690 B, 2026-11-04 in the ground's gate; 690 - 473 = 217 B, one of cell f's datagrams)
    assert int(a["bytes_up"]) - int(a["retx_bytes"]) == int(b["bytes_up"]) - int(b["retx_bytes"])


@pytest.mark.parametrize("server", ["own", "example"])
def test_a_lost_close_notify_does_not_cost_the_next_trial(client, tmp_path, server):
    """Stage 8c: one server per trial. With a single example server for the
    run, losing trial 0's close_notify (up frame 4: cell (f), cookie off)
    left the server in its pending-message loop and trial 1 failed with
    -308 (2026-10-21, leo_narrow on the board; reproduced on the host).
    Stage 9: the same with the ground server, and its view of the trial."""
    from orchestrator import e2_capture, e2_host
    prof = tmp_path / "dropclose.yaml"
    prof.write_text("name: dropclose\ndelay_ms: 0\nrate_bps: 1000000000\nmtu_bytes: 1500\n"
                    "gilbert_elliott: {p_good_to_bad: 0.0, p_bad_to_good: 1.0, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    "drop_frames: {mcu_to_ground: [4]}\n")
    out = tmp_path / "client.log"
    assert e2_host.run("f", str(prof), trials=2, mtu=1400, seed=1, link_seed=1, out=out, timeout=120,
                       cookie="off", server=server) == 0
    link = (tmp_path / "link.csv").read_text().splitlines()
    assert [l.split(",")[2] for l in link if l.endswith(",drop,0.000")] == ["24"]  # the close_notify
    with (tmp_path / "server.csv").open() as fh:
        ev = list(csv.DictReader(fh))
    assert [(e["trial"], e["event"]) for e in ev] == [("0", "start"), ("0", "ready"), ("0", "stop"),
                                                      ("1", "start"), ("1", "ready"), ("1", "stop")]
    assert e2_capture.main(["--log", str(out), "--run-dir", str(tmp_path), "--profile", "dropclose",
                            "--clock-hz", "1e9", "--trials", "2", "--cookie", "off",
                            "--server-log", str(tmp_path / "server.csv")]) == 0
    with (tmp_path / "e2.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    assert [r["result"] for r in rows] == ["ok", "ok"]
    assert {(r["server_mode"], r["rto_ms"], r["retrans_rn"]) for r in rows} == {("per_trial", "1000", "3")}
    assert all(r["server_start_utc"] < r["server_stop_utc"] for r in rows)
    if server == "example":
        assert {r["server_impl"] for r in rows} == {"example"}
    else:
        assert [r["server_impl"] for r in rows] == ["e2_server", "e2_server"]
        # trial 0 lost its close_notify: the server echoed, then was stopped (after the 2 s grace). Trial 1 closes
        # cleanly: the controller now waits for the server's session to end before stopping it
        # (orchestrator/e2_servers.py SESSION_END_GRACE_S; until 2026-11-05 it stopped the server as soon as the
        # client's row appeared, which under load came before the close_notify: 1 of 4 full runs, 2026-10-25).
        assert rows[0]["server_result"] == "stopped_after_echo"
        assert rows[1]["server_result"] == "ok"  # the controller waits for the session's end (SESSION_END_GRACE_S)
        assert all(float(r["server_hs_ms"]) > 0 and r["server_rto_ms"] == "1000" for r in rows)
        sf = (tmp_path / "e2_server_flights.csv").read_text().splitlines()
        assert sf[0].startswith("run_id,cell,profile,trial,session,idx") and len(sf) > 8


def test_slip_through_the_emulator_end_to_end(client, tmp_path):
    """The board's link code (SLIP) on a pty, the emulator (ideal), the server, then e2_capture."""
    from orchestrator import e2_capture, e2_host
    out = tmp_path / "client.log"
    assert e2_host.run("e", "ideal", trials=2, mtu=1400, seed=1, link_seed=1, out=out, timeout=120) == 0
    assert e2_capture.main(["--log", str(out), "--run-dir", str(tmp_path), "--profile", "ideal",
                            "--clock-hz", "1e9", "--trials", "2"]) == 0
    with (tmp_path / "e2.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    assert [r["result"] for r in rows] == ["ok", "ok"]
    assert all(r["rx_dropped"] == "0" and r["auth"] == "psk" for r in rows)
    meta = (tmp_path / "link.csv.meta.json").read_text()
    assert '"ideal"' in meta


@pytest.mark.parametrize("cell,rtt_on,rtt_off", [("a", 3, 2), ("e", 3, 3), ("g", 3, 2), ("h", 3, 2)])
def test_cookie_off_saves_the_hrr_round_trip_unless_ch1_has_no_key_share(client, cell, rtt_on, rtt_off):
    from orchestrator.e2_capture import round_trips
    for cookie, want in (("on", rtt_on), ("off", rtt_off)):
        rc, lines = run_cell(client, cell, cookie=cookie)
        assert rc == 0
        fl = [dict(zip(["trial", "idx", "phase", "dir"], f[:4])) for f in flights(lines)]
        assert round_trips(fl, "0") == want, (cell, cookie)


def test_primitives_verify_on_the_host(client):
    p = subprocess.run([str(client), "--prim", "1"], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout
    rows = [ln.split(",") for ln in p.stdout.splitlines() if ln.startswith("#prim,")]
    assert {r[2] for r in rows} == {"x25519_keygen", "x25519_shared", "p256_verify", "mlkem768_keygen",
                                    "mlkem768_encaps", "mlkem768_decaps", "mldsa44_verify", "mldsa65_verify"}
    assert all(r[-1] == "ok" and r[1] == "generic" for r in rows)


def drop_profile(tmp_path: Path, down: list[int]) -> Path:
    prof = tmp_path / "drop.yaml"
    prof.write_text("name: drop\ndelay_ms: 0\nrate_bps: 1000000000\nmtu_bytes: 1500\n"
                    "gilbert_elliott: {p_good_to_bad: 0.0, p_bad_to_good: 1.0, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    f"drop_frames: {{ground_to_mcu: {down}}}\n")
    return prof


def capture_rows(tmp_path: Path, out: Path) -> list[dict[str, str]]:
    from orchestrator import e2_capture
    e2_capture.main(["--log", str(out), "--run-dir", str(tmp_path), "--profile", "drop", "--clock-hz", "1e9",
                     "--trials", "1", "--cookie", "off", "--server-log", str(tmp_path / "server.csv")])
    with (tmp_path / "e2.csv").open() as fh:
        return list(csv.DictReader(fh))


def test_a_lost_echo_is_recovered_by_one_app_retry(client, tmp_path):
    """Stage 9: cell (f), cookie off, over a lossless link the echo is down
    frame 7; without it the client sends the record again after RTO (1 s)."""
    from orchestrator import e2_host
    out = tmp_path / "client.log"
    assert e2_host.run("f", str(drop_profile(tmp_path, [7])), trials=1, mtu=1400, seed=1, link_seed=1, out=out,
                       timeout=120, cookie="off") == 0
    (r,) = capture_rows(tmp_path, out)
    assert (r["result"], r["hs_result"], r["app_result"], r["app_retries"]) == ("ok", "ok", "ok", "1")
    assert 900 < float(r["app_ms"]) < 3000
    assert r["trial_phase"] == "restart" and r["crc_drop_up"] == "0" and r["crc_drop_down"] == "0"


def test_the_echo_deadline_holds_inside_the_read_loop(client, tmp_path):
    """Every echo lost: three retries, then app_timeout at the deadline (5 s
    here), not after wolfSSL's doubling timeouts (127-156 s in spike 3)."""
    from orchestrator import e2_host
    out = tmp_path / "client.log"
    assert e2_host.run("f", str(drop_profile(tmp_path, list(range(7, 20)))), trials=1, mtu=1400, seed=1,
                       link_seed=1, out=out, timeout=120, cookie="off", app_timeout_ms=5000) == 1
    (r,) = capture_rows(tmp_path, out)
    assert (r["result"], r["hs_result"], r["app_result"], r["app_retries"]) == ("app_timeout", "ok", "timeout", "3")
    assert 4900 < float(r["app_ms"]) < 6000


def test_a_resumed_run_starts_at_first_trial_with_the_same_seeds(client, tmp_path):
    """FIRST_TRIAL (orchestrator/run.py resume): trials 1..2 of 3 keep seed 1 + t, their
    trial markers (link_trials.csv) and per-trial servers, so they repeat what the full run does."""
    from orchestrator import e2_capture, e2_host
    out = tmp_path / "client.log"
    assert e2_host.run("f", "ideal", trials=3, mtu=1400, seed=1, link_seed=1, out=out, timeout=120,
                       first_trial=1) == 0
    assert e2_capture.main(["--log", str(out), "--run-dir", str(tmp_path), "--profile", "ideal", "--clock-hz", "1e9",
                            "--trials", "2", "--server-log", str(tmp_path / "server.csv")]) == 0
    with (tmp_path / "e2.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["trial"], r["seed"], r["loss_seed"], r["result"]) for r in rows] == [
        ("1", "2", "1:1", "ok"), ("2", "3", "1:2", "ok")]
    with (tmp_path / "server.csv").open() as fh:
        assert sorted({e["trial"] for e in csv.DictReader(fh)}) == ["1", "2"]


def test_ground_half_over_tcp_end_to_end(client, tmp_path):
    """e2_host --ground's path without ssh: the client's SLIP over TCP to orchestrator.e2_ground (emulator
    --serial-listen, the server controller fed the client's lines on stdin), files copied back, e2_capture."""
    from orchestrator import e2_capture, e2_host
    out = tmp_path / "gtcp" / "client.log"
    assert e2_host.run_remote("pi4b", "e", "ideal", trials=2, mtu=1400, seed=1, link_seed=1, out=out, timeout=120,
                              port=0, via_ssh=False) == 0
    assert (out.parent / "server.csv").exists() and (out.parent / "link.csv.meta.json").exists()
    assert '"tcp_udp"' in (out.parent / "link.csv.meta.json").read_text()
    assert e2_capture.main(["--log", str(out), "--run-dir", str(out.parent), "--profile", "ideal",
                            "--clock-hz", "1e9", "--trials", "2"]) == 0
    with (out.parent / "e2.csv").open() as fh:
        assert [r["result"] for r in csv.DictReader(fh)] == ["ok", "ok"]


def _start_ground_serial(tmp_path: Path, trials: int) -> tuple[subprocess.Popen, int, int, Path]:
    """orchestrator.e2_ground --serial on a pty (a board run's ground half, the FTDI replaced by the pty),
    run here as scripts/e2_run.sh runs it over ssh; returns it once it reports ready."""
    import os
    import sys
    root = Path(__file__).resolve().parents[2]
    master, slave = os.openpty()
    out_dir = tmp_path / "gser"
    gnd = subprocess.Popen([sys.executable, "-m", "orchestrator.e2_ground", "--serial", os.ttyname(slave),
                            "--baud", "921600", "--cell", "e", "--profile", "ideal", "--trials", str(trials),
                            "--mtu", "1400", "--out-dir", str(out_dir), "--timeout", "120"],
                           cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, bufsize=1)
    assert gnd.stdout is not None
    line = gnd.stdout.readline()
    assert line.startswith("e2_ground: ready serial "), line
    return gnd, master, slave, out_dir


def _tail(path, n: int = 1500) -> str:
    """The end of a log for an assertion message, or a note that it is missing."""
    try:
        return f"--- {path.name} (tail) ---\n{path.read_text(errors='replace')[-n:]}"
    except OSError as e:
        return f"--- {path.name}: unreadable ({e}) ---"


def test_ground_stop_reports_a_killed_emulator():
    """e2_ground.stop: True when the process ignored the signal and had to be killed (e2_ground then exits 6, so a
    run without its link record cannot read as a success), False when it stopped on the signal."""
    import signal
    import sys
    from orchestrator import e2_ground
    stubborn = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGINT, "
                                 "signal.SIG_IGN); print('ready', flush=True); time.sleep(60)"],
                                stdout=subprocess.PIPE, text=True)
    assert stubborn.stdout is not None and stubborn.stdout.readline().strip() == "ready"
    assert e2_ground.stop(stubborn, signal.SIGINT, timeout=0.5) is True and stubborn.returncode is not None
    polite = subprocess.Popen([sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(60)"],
                              stdout=subprocess.PIPE, text=True)
    assert polite.stdout is not None and polite.stdout.readline().strip() == "ready"
    assert e2_ground.stop(polite, signal.SIGINT, timeout=5) is False


def test_ground_exit_6_is_documented():
    from orchestrator import e2_ground
    assert e2_ground.EMULATOR_STOP_S == 10.0 and "6 if the emulator did not stop" in (e2_ground.__doc__ or "")


def test_ground_half_over_serial_end_to_end(client, tmp_path):
    """scripts/e2_run.sh board on a remote ground, without the board: orchestrator.e2_ground --serial (the
    emulator on the 'FTDI', the server controller fed the client's lines on stdin), the host client on the
    other end of the pty; then e2_capture, with the server-start margin (2026-10-30)."""
    import json
    import os
    from orchestrator import e2_capture, e2_host
    gnd, master, slave, out_dir = _start_ground_serial(tmp_path, trials=2)
    log = out_dir / "vcp.log"
    try:
        # the SLIP build (the fixture builds both)
        p = subprocess.Popen([str(e2_host.CLIENT), "--cell", "e", "--fd", str(master), "--mtu", "1400", "--trials", "2",
                              "--seed", "1", "--gap-ms", "1000"], pass_fds=(master,), stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert p.stdout is not None and gnd.stdin is not None
        with log.open("w") as fh:
            for ln in p.stdout:  # the VCP lines: to the run's log and to the ground's controller
                fh.write(ln)
                fh.flush()
                gnd.stdin.write(ln)
                gnd.stdin.flush()
        assert p.wait(timeout=120) == 0, log.read_text()[-1500:]
        gnd.stdin.close()
        rc = gnd.wait(timeout=30)
        # the ground's own stderr and the emulator's log, so a CI failure shows the cause (2026-11-16: exit 0 and
        # no link.csv.meta.json once on CI, not reproduced locally)
        assert rc == 0, f"e2_ground exit {rc}\n{_tail(out_dir / 'emulator.log')}\n{_tail(out_dir / 'servers.log')}"
    finally:
        os.close(master)
        os.close(slave)
        if gnd.poll() is None:
            gnd.kill()
    g = json.loads((out_dir / "ground.json").read_text())
    assert g["mcu"] == "serial" and "--serial" in g["emulator"] and g["server_port"] > 0
    meta = out_dir / "link.csv.meta.json"
    assert meta.exists(), f"no {meta.name}\n{_tail(out_dir / 'emulator.log')}"
    assert '"serial_udp"' in meta.read_text()
    assert e2_capture.main(["--log", str(log), "--run-dir", str(out_dir), "--profile", "ideal", "--clock-hz", "1e9",
                            "--trials", "2", "--server-log", str(out_dir / "server.csv")]) == 0
    m = json.loads((out_dir / "e2.json").read_text())["server_margin"]
    assert m["trials"] == 2 and m["min_ms"] > 100 and m["flagged_trials"] == []
    import csv
    with (out_dir / "e2.csv").open(newline="") as fh:
        got = list(csv.DictReader(fh))
    assert [r["server_late"] for r in got] == ["0", "0"] and all(float(r["server_margin_ms"]) > 100 for r in got)


def test_ground_half_reports_a_link_fault(tmp_path):
    """The emulator dies with the run still going (the FTDI was lost): e2_ground stops at once with status
    5, so e2_run.sh sees its ground process gone and stops the capture (the link-fault rule)."""
    import os
    gnd, master, slave, out_dir = _start_ground_serial(tmp_path, trials=2)
    try:
        subprocess.run(["pkill", "-INT", "-f", f"{out_dir}/link.csv"], check=True)  # the emulator only
        assert gnd.wait(timeout=20) == 5  # stdin is still open
        assert gnd.stderr is not None and "link fault" in gnd.stderr.read()
    finally:
        os.close(master)
        os.close(slave)
        if gnd.poll() is None:
            gnd.kill()


def test_an_e3_session_holds_echoes_and_a_key_update_without_idle_traffic(client, tmp_path):
    """E3 (stage 16): a 4 s session after the handshake, an echo every 1.5 s and a DTLS 1.3 key update at 2 s,
    against the ground server with --hold-session. Every event completes on time; nothing crosses the link in the
    idle stretches (no DTLS timeout fires on either side: the server reports none); the key update returns as soon
    as its ACK is in (2026-11-01: it first waited for the read deadline)."""
    from orchestrator import e2_capture
    from orchestrator.e2_servers import own_server_bin
    port = free_udp_port()
    srv = subprocess.Popen([str(own_server_bin()), "--cell", "a", "--port", str(port), "--cookie", "off", "--rto-s", "1",
                            "--certs", str(ROOT / "data" / "certs" / "test"), "--hold-session"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        wait_bound(port, srv)
        out = subprocess.run([str(client), "--cell", "a", "--port", str(port), "--trials", "1", "--session-ms", "4000",
                              "--echo-ms", "1500", "--ku-ms", "2000"], capture_output=True, text=True, timeout=60)
    finally:
        time.sleep(0.3)
        srv.terminate()
        srv_out = srv.communicate(timeout=10)[0]
    assert out.returncode == 0, out.stderr
    p = e2_capture.parse_log(out.stdout)
    assert not p["errors"]
    ev = [(s["kind"], s["seq"], s["result"]) for s in p["smarks"]]
    assert ev == [("echo", "1", "ok"), ("key_update", "0", "ok"), ("echo", "2", "ok"), ("end", "0", "ok")]
    at = {(s["kind"], s["seq"]): (int(s["start"]) / 1e9, int(s["end"]) / 1e9) for s in p["smarks"]}
    hs_end = int(p["marks"][0]["hs_end"]) / 1e9
    for key, due in ((("echo", "1"), 1.5), (("key_update", "0"), 2.0), (("echo", "2"), 3.0), (("end", "0"), 4.0)):
        start, end = at[key]
        # events are due on the client's millisecond clock from the handshake's end (truncated): up to 1 ms early
        assert due - 0.002 <= start - hs_end < due + 0.3, (key, start - hs_end)
        assert end - start < 0.5, (key, end - start)
    # the client's flights: nothing between an event's end and the next event's start
    flights = [f for f in p["flights"] if f["trial"] == "0" and f["phase"] == "app"]
    windows = [(at[a][1], at[b][0]) for a, b in ((("echo", "1"), ("key_update", "0")),
                                                   (("key_update", "0"), ("echo", "2")), (("echo", "2"), ("end", "0")))]
    for lo, hi in windows:
        assert not [f for f in flights if lo + 0.05 < int(f["t_first"]) / 1e9 < hi - 0.05], (lo, hi)
    srow = [l for l in srv_out.splitlines() if l.startswith("#srow,")]
    assert len(srow) == 1 and srow[0].split(",")[3] == "ok"
    assert srow[0].split(",")[8] == "0"  # server timeouts
    assert srow[0].split(",")[6] == "3"  # the first echo and two in the session


@pytest.mark.parametrize("scheme", ["lms", "mldsa44_extmu"])
def test_e4_delivery_completes_through_lost_chunks_and_acks(scheme, tmp_path):
    """E4 (stage 17): the image and signature delivered in acked chunks through the emulator (SLIP on a pty), with
    one chunk towards the client and one ack towards the ground dropped: the ground resends, the client re-acks a
    repeated chunk, and the signature verifies; the run's last trial carries the corrupted signature and is rejected."""
    from orchestrator import e2_capture, e2_host
    subprocess.run(["make", "-s", "-j8", "-C", str(CLIENT_DIR), "host", f"E4={scheme}"], check=True, capture_output=True)
    client = ROOT / "build" / "e2_client" / f"host-thr-e4{scheme}" / "e2_client_host_slip"
    prof = tmp_path / "e4drop.yaml"
    prof.write_text("name: e4drop\ndelay_ms: 0\nrate_bps: 1000000000\nmtu_bytes: 1500\n"
                    "gilbert_elliott: {p_good_to_bad: 0.0, p_bad_to_good: 1.0, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    "drop_frames: {mcu_to_ground: [12], ground_to_mcu: [20]}\n")
    out = tmp_path / "client.log"
    assert e2_host.run("g", str(prof), trials=2, mtu=1400, seed=1, link_seed=1, out=out, timeout=180, cookie="off",
                       client=client, e4=scheme, e4_corrupt_trial=1) == 0
    p = e2_capture.parse_log(out.read_text(errors="replace"))
    assert [m["result"] for m in p["e4marks"]] == ["valid", "invalid"]
    assert int(p["e4marks"][0]["image_bytes"]) == 65536
    link = (tmp_path / "link.csv").read_text().splitlines()
    assert sum(1 for l in link if ",drop," in l) == 2


def test_e4_delivery_survives_a_long_run_of_losses(tmp_path):
    """E4: eight frames towards the client lost in a row (RTO 1 s): each bounded wait for an ack or a chunk must not
    count as a DTLS timeout, or wolfSSL's doubling timer fails the session after a few (e4_main_g2's first attempt
    on leo_narrow: the server ended with e4_fail_read after 7 timeouts)."""
    from orchestrator import e2_capture, e2_host
    subprocess.run(["make", "-s", "-j8", "-C", str(CLIENT_DIR), "host", "E4=ecdsa"], check=True, capture_output=True)
    client = ROOT / "build" / "e2_client" / "host-thr-e4ecdsa" / "e2_client_host_slip"
    prof = tmp_path / "e4burst.yaml"
    prof.write_text("name: e4burst\ndelay_ms: 0\nrate_bps: 1000000000\nmtu_bytes: 1500\n"
                    "gilbert_elliott: {p_good_to_bad: 0.0, p_bad_to_good: 1.0, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    "drop_frames: {ground_to_mcu: [20, 21, 22, 23, 24, 25, 26, 27]}\n")
    out = tmp_path / "client.log"
    assert e2_host.run("g", str(prof), trials=1, mtu=1400, seed=1, link_seed=1, out=out, timeout=240, cookie="off",
                       client=client, e4="ecdsa") == 0
    p = e2_capture.parse_log(out.read_text(errors="replace"))
    assert [m["result"] for m in p["e4marks"]] == ["valid"]


def test_e4_resume_completes_a_delivery_in_the_second_pass(tmp_path):
    """E4 resume (2026-11-03, e4_resume): a 7 s pass at 60 kbit/s is too short for the image; the emulator opens a
    second pass 1 s after it (--passes 2); the client, after the app timeout without progress, opens a new session
    and asks for the first chunk it lacks (E4R with `from`); the server, idle-limited, has ended the old session and
    accepts the new one. The image verifies, and the sessions' chunks add up to the delivery's."""
    from orchestrator import e2_capture, e2_host
    subprocess.run(["make", "-s", "-j8", "-C", str(CLIENT_DIR), "host", "E4=ecdsa", "E4_RESUME=1"], check=True,
                   capture_output=True)
    client = ROOT / "build" / "e2_client" / "host-thr-e4ecdsa-resume" / "e2_client_host_slip"
    prof = tmp_path / "e4short.yaml"
    prof.write_text("name: e4short\ndelay_ms: 0\nrate_bps: 60000\nmtu_bytes: 1500\n"
                    "gilbert_elliott: {p_good_to_bad: 0.0, p_bad_to_good: 1.0, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    "pass:\n  duration_s: 7\n  breakpoints:\n"
                    "    - {t_s: 0, rate_bps: 60000, p_loss_good: 0.0, p_loss_bad: 0.0}\n"
                    "    - {t_s: 7, rate_bps: 60000, p_loss_good: 0.0, p_loss_bad: 0.0}\n")
    out = tmp_path / "client.log"
    assert e2_host.run("g", str(prof), trials=1, mtu=1400, seed=1, link_seed=1, out=out, timeout=240, cookie="off",
                       client=client, e4="ecdsa", app_timeout_ms=3000, e4_idle_s=2, pass_gap_s=1.0) == 0
    p = e2_capture.parse_log(out.read_text(errors="replace"))
    assert [m["result"] for m in p["e4marks"]] == ["valid"]
    s = p["e4passes"]
    assert len(s) == 2 and s[0]["result"] == "timeout" and s[1]["result"] == "valid"
    first, second = (int(x["to_chunk"]) - int(x["from_chunk"]) for x in s)
    assert first > 0 and second > 0 and s[1]["from_chunk"] == s[0]["to_chunk"]
    assert first + second == int(p["e4marks"][0]["chunks"])
    srv = (tmp_path / "server_t00.log").read_text()
    assert "#se4resume,0,0," in srv and f"#se4resume,1,{s[1]['from_chunk']}," in srv


def test_e4_resume_build_without_a_lost_link_is_one_session(tmp_path):
    """E4_RESUME on an ideal link: one session, the 5-byte request, the same result as the plain build."""
    from orchestrator import e2_capture, e2_host
    subprocess.run(["make", "-s", "-j8", "-C", str(CLIENT_DIR), "host", "E4=ecdsa", "E4_RESUME=1"], check=True,
                   capture_output=True)
    client = ROOT / "build" / "e2_client" / "host-thr-e4ecdsa-resume" / "e2_client_host_slip"
    out = tmp_path / "client.log"
    assert e2_host.run("g", str(ROOT / "emulator" / "profiles" / "ideal.yaml"), trials=1, mtu=1400, seed=1, link_seed=1, out=out,
                       timeout=240, cookie="off", client=client, e4="ecdsa", e4_idle_s=25) == 0
    p = e2_capture.parse_log(out.read_text(errors="replace"))
    assert [m["result"] for m in p["e4marks"]] == ["valid"]
    assert [(x["session"], x["from_chunk"], x["result"]) for x in p["e4passes"]] == [("0", "0", "valid")]
