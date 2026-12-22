"""Loopback demo traffic: a fake MCU sends numbered frames, a fake ground echoes them.

Used by ``python -m emulator --loop`` so the emulator can be exercised with
no hardware. The MCU stamps each frame with a sequence number and its send
time; when an echo comes back it records the round-trip time.
"""

from __future__ import annotations

import struct
import threading
import time
from dataclasses import dataclass, field

from .endpoints import LoopbackEndpoint

_HEADER = struct.Struct("!Id")  # sequence number, send time (monotonic seconds)


@dataclass
class DemoResult:
    """Round-trip statistics seen by the fake MCU."""

    sent: int = 0
    echoed: int = 0
    rtts_s: list[float] = field(default_factory=list)

    def format(self) -> str:
        """One-line human-readable result."""
        if not self.rtts_s:
            return f"demo: sent {self.sent}, echoed {self.echoed}"
        rtts = sorted(self.rtts_s)
        median = rtts[len(rtts) // 2]
        return (f"demo: sent {self.sent}, echoed {self.echoed} "
                f"({100.0 * self.echoed / max(self.sent, 1):.1f} %), RTT min {rtts[0] * 1e3:.1f} ms, "
                f"median {median * 1e3:.1f} ms, max {rtts[-1] * 1e3:.1f} ms")


class LoopbackDemo:
    """Drives the device side of two loopback pairs until :meth:`stop`."""

    def __init__(self, mcu: LoopbackEndpoint, ground: LoopbackEndpoint, *,
                 frame_bytes: int = 64, interval_s: float = 0.1) -> None:
        if frame_bytes < _HEADER.size:
            raise ValueError(f"frame_bytes must be at least {_HEADER.size}")
        self.mcu = mcu
        self.ground = ground
        self.frame_bytes = frame_bytes
        self.interval_s = interval_s
        self.result = DemoResult()
        self._stop = threading.Event()
        self._threads = [threading.Thread(target=f, daemon=True)
                         for f in (self._mcu_send, self._mcu_recv, self._ground_echo)]

    def start(self) -> None:
        """Start the traffic threads."""
        for t in self._threads:
            t.start()

    def stop(self) -> DemoResult:
        """Stop the traffic threads and return the statistics."""
        self._stop.set()
        for t in self._threads:
            t.join()
        return self.result

    def _mcu_send(self) -> None:
        pad = bytes(self.frame_bytes - _HEADER.size)
        seq = 0
        next_at = time.monotonic()
        while not self._stop.is_set():
            self.mcu.send(_HEADER.pack(seq, time.monotonic()) + pad)
            self.result.sent += 1
            seq += 1
            next_at += self.interval_s
            self._stop.wait(max(0.0, next_at - time.monotonic()))

    def _mcu_recv(self) -> None:
        while not self._stop.is_set():
            frame = self.mcu.recv(0.05)
            if frame is not None and len(frame) >= _HEADER.size:
                _, sent_at = _HEADER.unpack_from(frame)
                self.result.echoed += 1
                self.result.rtts_s.append(time.monotonic() - sent_at)

    def _ground_echo(self) -> None:
        while not self._stop.is_set():
            frame = self.ground.recv(0.05)
            if frame is not None:
                self.ground.send(frame)
