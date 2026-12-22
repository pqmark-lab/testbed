"""e2_host.wait_ready: the host runs start the client only once the emulator and trial 0's server are up (it
replaced a fixed 1.5 s pause, the cause of the flaky host tests, 2026-11-13)."""

from __future__ import annotations

from pathlib import Path

from orchestrator import e2_host

HEAD = "trial,event,utc,t_s,pid,rc,note\n"


class P:
    def __init__(self, rc: int | None = None) -> None:
        self.rc = rc

    def poll(self) -> int | None:
        return self.rc


def _w(tmp: Path, emu: str | None, csv: str | None) -> None:
    if emu is not None:
        (tmp / "emulator.log").write_text(emu)
    if csv is not None:
        (tmp / "server.csv").write_text(HEAD + csv)


def test_ready_when_both_markers_are_present(tmp_path: Path) -> None:
    _w(tmp_path, "emulator: profile ideal (continuous), seed 1, trial phase 0.0, serial<->udp\n",
       "0,start,u,0.0,1,,x\n0,ready,u,0.1,1,,udp 5 bound after 0.010 s\n")
    assert e2_host.wait_ready(P(), P(), tmp_path, 0, timeout=1) == ""


def test_waits_for_the_first_trial_of_a_resume(tmp_path: Path) -> None:
    _w(tmp_path, "emulator: profile ideal\n", "3,start,u,0.0,1,,x\n3,ready,u,0.1,1,,udp 5 bound after 0.010 s\n")
    assert e2_host.wait_ready(P(), P(), tmp_path, 3, timeout=1) == ""
    assert "not ready" in e2_host.wait_ready(P(), P(), tmp_path, 0, timeout=0.1)


def test_not_ready_without_the_emulator_line(tmp_path: Path) -> None:
    _w(tmp_path, "", "0,ready,u,0.1,1,,udp 5 bound after 0.010 s\n")
    assert e2_host.wait_ready(P(), P(), tmp_path, 0, timeout=0.1) == \
        "not ready after 0.1 s (emulator not up, server ready)"


def test_unbound_port_and_early_exits_are_reported(tmp_path: Path) -> None:
    _w(tmp_path, "emulator: profile ideal\n", "0,ready,u,5.0,1,,udp 5 NOT bound after 5 s\n")
    assert "did not bind" in e2_host.wait_ready(P(), P(), tmp_path, 0, timeout=1)
    _w(tmp_path, None, "0,stop,u,0.1,1,1,exited before binding its port\n")
    assert "exited before binding" in e2_host.wait_ready(P(), P(), tmp_path, 0, timeout=1)
    assert e2_host.wait_ready(P(1), P(), tmp_path, 0, timeout=1) == "the server controller exited early"
    assert e2_host.wait_ready(P(), P(0), tmp_path, 0, timeout=1) == "the emulator exited early"
