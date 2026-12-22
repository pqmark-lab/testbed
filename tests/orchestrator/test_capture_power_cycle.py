"""orchestrator.capture.power_cycle: the first boot's bytes are dropped while the MCU is off, nothing after
power-on (2026-11-02: clearing after power-on lost the banner's start in 7 of 13 E3 runs)."""

from __future__ import annotations

import os
import signal
import threading
import time

from orchestrator import capture


class FakePort:
    def __init__(self) -> None:
        self.buf = bytearray()
        self.lock = threading.Lock()

    def feed(self, b: bytes) -> None:
        with self.lock:
            self.buf += b

    def reset_input_buffer(self) -> None:
        with self.lock:
            self.buf.clear()


def test_the_banner_printed_right_after_power_on_is_kept(tmp_path, monkeypatch):
    port = FakePort()
    port.feed(b"first boot, before the power cycle\n")
    mark = tmp_path / "power_on.json"

    def recorder() -> None:  # as orchestrator.energy record: off mark, off time, on mark; the MCU prints at once
        time.sleep(0.05)
        (tmp_path / "power_off.json").write_text("{}")
        time.sleep(0.3)
        port.feed(b"#e2_client,board=l552zeq,idle=wfi,vdd_mv=3332\n")  # printed as VOUT comes on
        mark.write_text("{}")

    sent = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: (sent.append((pid, sig)), threading.Thread(target=recorder).start()))
    assert capture.power_cycle(port, 4242, mark, timeout=5) is None
    assert sent == [(4242, signal.SIGUSR1)]
    assert bytes(port.buf) == b"#e2_client,board=l552zeq,idle=wfi,vdd_mv=3332\n"


def test_a_recorder_that_never_switches_off_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "kill", lambda pid, sig: None)
    assert "switch the MCU off" in capture.power_cycle(FakePort(), 1, tmp_path / "power_on.json", timeout=0.2)
