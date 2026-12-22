"""tests/e2/ports.py: the host tests' port comes from outside the ephemeral range, and the wait for the server ends
only on the server's own socket (the decision of 2026-12-06, fixes 1 and 2)."""
import random
import socket
import subprocess
import sys

import pytest

from tests.e2 import ports


def test_ephemeral_range_is_read_and_falls_back(tmp_path):
    f = tmp_path / "range"
    f.write_text("44620\t48715\n")
    assert ports.ephemeral_range(f) == (44620, 48715)
    assert ports.ephemeral_range(tmp_path / "missing") == ports.DEFAULT_EPHEMERAL


def test_free_port_is_outside_the_ephemeral_range():
    lo, hi = ports.ephemeral_range()
    rng = random.Random(1)
    for _ in range(50):
        p = ports.free_udp_port(rng)
        assert ports.PORT_FLOOR <= p <= 65535 and not lo <= p <= hi


def _child_binding(port: int) -> subprocess.Popen:
    """A child process that binds UDP `port` on 127.0.0.1, prints "bound" and waits."""
    code = ("import socket,sys,time;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);"
            f"s.bind(('127.0.0.1',{port}));print('bound',flush=True);time.sleep(30)")
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "bound"
    return p


def _idle_child() -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"])


def test_the_servers_own_socket_counts():
    port = ports.free_udp_port()
    srv = _child_binding(port)
    try:
        assert ports.server_holds_port(port, srv.pid)
        ports.wait_bound(port, srv, timeout=5)
    finally:
        srv.kill()
        srv.wait()


def test_another_process_on_the_port_does_not_count():
    """The 2026-12-05 case: the port number is in use, but not by the server. The old check passed here."""
    port = ports.free_udp_port()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.bind(("127.0.0.1", port))
        srv = _idle_child()
        try:
            assert ports.udp_inodes(port), "the other socket is listed"
            assert not ports.server_holds_port(port, srv.pid)
            with pytest.raises(AssertionError, match="did not bind"):
                ports.wait_bound(port, srv, timeout=0.3)
        finally:
            srv.kill()
            srv.wait()


def test_a_descendant_of_the_server_counts():
    """A wrapper that forks the server (scripts/e2_server.sh execs it today, but the check does not rely on that)."""
    port = ports.free_udp_port()
    code = ("import socket,subprocess,sys,time;"
            "c=subprocess.Popen([sys.executable,'-c',"
            f"\"import socket,time;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind(('127.0.0.1',{port}));"
            "print('bound',flush=True);time.sleep(30)\"],stdout=subprocess.PIPE,text=True);"
            "print(c.stdout.readline().strip(),flush=True);c.wait()")
    wrapper = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        assert wrapper.stdout.readline().strip() == "bound"
        assert ports.server_holds_port(port, wrapper.pid)
    finally:
        for p in ports.process_tree(wrapper.pid):
            if p != wrapper.pid:
                subprocess.run(["kill", str(p)], check=False)
        wrapper.kill()
        wrapper.wait()
