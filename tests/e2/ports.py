"""UDP ports for the host E2 tests: a free port outside the kernel's ephemeral range, and a wait that ends only when
the server's own socket holds it (the decision of 2026-12-06, fixes 1 and 2).

The failure these prevent (2026-12-05T05:38:48Z, test_every_cell_completes_over_udp[e-X25519MLKEM768-psk]): the
client sent one ClientHello, received nothing and ended with wolfSSL's SOCKET_ERROR_E (-308) after 2.96 s, with the
server's output empty. A hypothesis, not reproduced: the old wait returned as soon as *any* socket on the host used
the port number, including another process's ephemeral source port, so the client could send before the server had
bound, and the kernel answered port-unreachable. Under WSL's mirrored networking the ephemeral range is 4,096 ports,
so such a collision is not rare. The board path (orchestrator/e2_servers.py) keeps its own check until the Pi ground's
re-qualification, as ruled.
"""

from __future__ import annotations

import os
import random
import socket
import subprocess
import time
from pathlib import Path

PROC = Path("/proc")
DEFAULT_EPHEMERAL = (32768, 60999)
PORT_FLOOR = 10000


def ephemeral_range(path: Path = PROC / "sys/net/ipv4/ip_local_port_range") -> tuple[int, int]:
    """The kernel's ephemeral port range (inclusive); Linux's default if it cannot be read."""
    try:
        lo, hi = (int(x) for x in path.read_text().split())
        return lo, hi
    except (OSError, ValueError):
        return DEFAULT_EPHEMERAL


def free_udp_port(rng: random.Random | None = None, tries: int = 500) -> int:
    """A UDP port free on 127.0.0.1 now and outside the ephemeral range, so no process's outgoing source port can
    take the same number between this probe and the server's bind (fix 2)."""
    rng = rng or random.Random()
    lo, hi = ephemeral_range()
    for _ in range(tries):
        port = rng.randrange(PORT_FLOOR, 65536)
        if lo <= port <= hi:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no free UDP port outside {lo}-{hi} in {tries} tries")


def udp_inodes(port: int, proc: Path = PROC) -> set[str]:
    """Socket inodes of every UDP socket bound to `port` (IPv4 or IPv6), from /proc/net/udp{,6}: the local address is
    field 1, the inode field 9."""
    want = f":{port:04X}"
    inodes: set[str] = set()
    for name in ("net/udp", "net/udp6"):
        try:
            lines = (proc / name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            f = line.split()
            if len(f) > 9 and f[1].endswith(want):
                inodes.add(f[9])
    return inodes


def process_tree(pid: int, proc: Path = PROC) -> set[int]:
    """`pid` and its descendants (scripts/e2_server.sh execs the server, but a wrapper may fork)."""
    children: dict[int, list[int]] = {}
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            stat = (d / "stat").read_text()
        except OSError:
            continue
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
        children.setdefault(ppid, []).append(int(d.name))
    tree, todo = set(), [pid]
    while todo:
        p = todo.pop()
        if p not in tree:
            tree.add(p)
            todo.extend(children.get(p, []))
    return tree


def socket_inodes(pid: int, proc: Path = PROC) -> set[str]:
    """Inodes of the sockets process `pid` holds open."""
    out: set[str] = set()
    try:
        fds = list((proc / str(pid) / "fd").iterdir())
    except OSError:
        return out
    for fd in fds:
        try:
            link = os.readlink(fd)
        except OSError:
            continue
        if link.startswith("socket:["):
            out.add(link[len("socket:["):-1])
    return out


def server_holds_port(port: int, pid: int, proc: Path = PROC) -> bool:
    """True only if a UDP socket bound to `port` belongs to `pid` or one of its descendants (fix 1)."""
    bound = udp_inodes(port, proc)
    if not bound:
        return False
    return any(socket_inodes(p, proc) & bound for p in process_tree(pid, proc))


def wait_bound(port: int, srv: subprocess.Popen, timeout: float = 20.0) -> None:
    """Until the server's own socket holds `port`. A fixed 0.5 s sleep was not enough on a loaded host (stage 10b);
    a check on the port number alone could be satisfied by another process (2026-12-05)."""
    t0 = time.monotonic()
    while not server_holds_port(port, srv.pid):
        assert srv.poll() is None, f"server exited ({srv.returncode}) before binding port {port}"
        assert time.monotonic() - t0 < timeout, f"server did not bind port {port} in {timeout} s"
        time.sleep(0.02)
