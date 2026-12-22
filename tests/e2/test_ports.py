"""Two probed UDP ports are always different (orchestrator/e2_host.free_udp_ports; the project, 2026-11-20)."""
import socket

from orchestrator import e2_ground, e2_host


def test_every_probe_socket_is_bound_before_any_is_closed(monkeypatch):
    """Deterministic: the kernel cannot hand out a port twice while the first socket still holds it, so the order
    of calls is what makes the ports differ. Recorded through a wrapper around socket.socket."""
    events = []

    class Recording(socket.socket):
        def bind(self, addr):
            super().bind(addr)
            events.append(("bind", self.getsockname()[1]))

        def close(self):
            if self.fileno() != -1:
                events.append(("close", None))
            super().close()

    monkeypatch.setattr(e2_host.socket, "socket", Recording)
    ports = e2_host.free_udp_ports(3)
    kinds = [k for k, _ in events]
    assert kinds == ["bind", "bind", "bind", "close", "close", "close"]
    assert ports == [p for k, p in events if k == "bind"] and len(set(ports)) == 3


def test_pairs_of_probed_ports_differ():
    """500 real pairs (about 12 s under WSL's mirrored networking, where a bind costs about 12 ms). With the old two
    separate probes, 10,000 pairs gave about 2.4 equal pairs on the laptop's 4,096-port range; 10,000 held pairs
    were run once by hand with none equal (LAB_NOTEBOOK 2026-11-20). The test above is the one that cannot miss."""
    for _ in range(500):
        a, b = e2_host.free_udp_ports(2)
        assert a != b


def test_the_runners_use_the_held_probe():
    for mod in (e2_host, e2_ground):
        src = open(mod.__file__).read()
        assert "free_udp_ports(2)" in src and "free_udp_port(), free_udp_port()" not in src
