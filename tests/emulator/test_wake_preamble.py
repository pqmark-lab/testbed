"""emulator.endpoints.SerialEndpoint's wake preamble (E3b stop1lp, 2026-11-02): one SLIP END before a frame that
follows a silence of at least wake_preamble_ms towards the MCU; none by default."""

from __future__ import annotations

import time

from emulator import endpoints
from emulator.slip import END, encode


class FakeSerial:
    def __init__(self, *a, **k) -> None:
        self.written = bytearray()

    def write(self, b: bytes) -> None:
        self.written += b

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass


def make(monkeypatch, **kw):
    import serial
    monkeypatch.setattr(serial, "Serial", FakeSerial)
    return endpoints.SerialEndpoint("/dev/null", 921600, **kw)


def test_no_preamble_by_default(monkeypatch):
    ep = make(monkeypatch)
    ep.send(b"abc")
    assert bytes(ep._serial.written) == encode(b"abc") and ep.wake_preambles == 0


def test_a_preamble_only_after_silence(monkeypatch):
    ep = make(monkeypatch, wake_preamble_ms=20)
    ep.send(b"a")            # first frame: the line has been silent
    ep.send(b"b")            # right after: no preamble
    time.sleep(0.03)
    ep.send(b"c")            # after 30 ms of silence: a preamble
    assert bytes(ep._serial.written) == bytes([END]) + encode(b"a") + encode(b"b") + bytes([END]) + encode(b"c")
    assert ep.wake_preambles == 2
