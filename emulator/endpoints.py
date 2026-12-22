"""Frame endpoints the bridge connects: serial (MCU side), UDP (ground side), loopback.

Every endpoint moves whole frames and implements :class:`Endpoint`:
``recv(timeout)`` returns one frame or ``None`` on timeout, ``send(frame)``
transmits one, ``close()`` releases the resource. ``recv`` is called from one
reader thread and ``send`` from the bridge's scheduler thread, so an endpoint
must tolerate one concurrent reader and one concurrent writer.
"""

from __future__ import annotations

import queue
import socket
import time
from typing import Protocol, runtime_checkable

from .slip import END, SlipDecoder, encode


@runtime_checkable
class Endpoint(Protocol):
    """A source and sink of whole frames."""

    def recv(self, timeout: float) -> bytes | None:
        """Return the next frame, or None if none arrived within ``timeout`` seconds."""
        ...

    def send(self, frame: bytes) -> None:
        """Transmit one frame."""
        ...

    def close(self) -> None:
        """Release the underlying resource. Further calls are no-ops."""
        ...


class SerialEndpoint:
    """SLIP-framed serial port (pyserial), e.g. the FTDI link to the MCU; every frame carries a CRC-16."""

    WAKE_GAP_S = 0.001  # idle line after the preamble: the client's UART re-syncs before the frame (2026-11-02)

    def __init__(self, port: str, baudrate: int = 115200, wake_preamble_ms: float | None = None) -> None:
        """``wake_preamble_ms`` (E3b stop1lp, 2026-11-02): before a frame that follows at least this long without a
        write towards the MCU, send one SLIP END byte first. A client asleep in Stop with its UART clock off loses or
        damages the first byte while that clock starts; an END, whole or damaged, never reaches the decoder (the
        frame's own leading END flushes it). The END is flushed and the line left idle for WAKE_GAP_S before the frame:
        sent back to back (e3b_lp, c079ceed), the client's receiver, sampling late while HSI16 started, lost byte
        sync and never regained it inside the frame, so every such frame failed its CRC (about 7 per trial, every
        handshake timed out). None (default): no preamble, as every run before."""
        import serial  # imported here so loopback use does not need a serial stack

        self._serial = serial.Serial(port, baudrate=baudrate, timeout=0)
        self._decoder = SlipDecoder()
        self._ready: list[bytes] = []
        self._preamble_s = None if wake_preamble_ms is None else wake_preamble_ms / 1000.0
        self._last_write = float("-inf")
        self.wake_preambles = 0

    @property
    def framing_errors(self) -> int:
        """Frames discarded by the SLIP decoder for bad escapes or length."""
        return self._decoder.errors

    def take_crc_dropped(self) -> list[int]:
        """Lengths of the frames that failed their CRC since the last call (the bridge logs them)."""
        return self._decoder.take_crc_dropped()

    def recv(self, timeout: float) -> bytes | None:
        deadline = time.monotonic() + timeout
        while not self._ready:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self._serial.timeout = remaining
            data = self._serial.read(max(1, self._serial.in_waiting))
            if data:
                self._ready.extend(self._decoder.feed(data))
        return self._ready.pop(0)

    def send(self, frame: bytes) -> None:
        now = time.monotonic()
        if self._preamble_s is not None and now - self._last_write >= self._preamble_s:
            self._serial.write(bytes([END]))
            self._serial.flush()
            time.sleep(self.WAKE_GAP_S)
            self.wake_preambles += 1
        self._serial.write(encode(frame))
        self._last_write = time.monotonic()

    def close(self) -> None:
        self._serial.close()


class TcpSlipEndpoint:
    """The MCU side as SLIP over one TCP connection: the serial line of :class:`SerialEndpoint` carried
    across the network, for a host client on another machine than the emulator (docs/ground_station.md).

    Listens on ``listen`` and accepts one connection, which waits until the client connects
    (:meth:`accept`). The byte stream is the one a UART would carry, so framing, CRC and the
    decoder's counters are the serial endpoint's. A closed connection reads as silence.
    """

    def __init__(self, listen: tuple[str, int]) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(listen)
        self._server.listen(1)
        self._conn: socket.socket | None = None
        self._decoder = SlipDecoder()
        self._ready: list[bytes] = []

    @property
    def local_address(self) -> tuple[str, int]:
        """The listening (host, port), useful when binding port 0."""
        return self._server.getsockname()

    def accept(self, timeout: float | None = None) -> tuple[str, int]:
        """Wait for the client's connection; returns its address."""
        self._server.settimeout(timeout)
        conn, peer = self._server.accept()
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # a frame goes out when written
        self._conn = conn
        return peer

    @property
    def framing_errors(self) -> int:
        return self._decoder.errors

    def take_crc_dropped(self) -> list[int]:
        return self._decoder.take_crc_dropped()

    def recv(self, timeout: float) -> bytes | None:
        deadline = time.monotonic() + timeout
        while not self._ready:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            if self._conn is None:  # silence, as on a serial line with nothing attached
                time.sleep(remaining)
                return None
            self._conn.settimeout(remaining)
            try:
                data = self._conn.recv(4096)
            except socket.timeout:
                return None
            except OSError:
                data = b""
            if not data:  # the client closed: nothing more will arrive
                self._conn.close()
                self._conn = None
                return None
            self._ready.extend(self._decoder.feed(data))
        return self._ready.pop(0)

    def send(self, frame: bytes) -> None:
        if self._conn is not None:
            try:
                self._conn.sendall(encode(frame))
            except OSError:
                pass

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        self._server.close()


class UdpEndpoint:
    """UDP socket: binds ``local`` and sends every frame to ``peer``.

    Datagrams are accepted from any source; one datagram is one frame.
    """

    def __init__(self, local: tuple[str, int], peer: tuple[str, int]) -> None:
        self.peer = peer
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(local)

    @property
    def local_address(self) -> tuple[str, int]:
        """The bound (host, port), useful when binding port 0."""
        return self._sock.getsockname()

    def recv(self, timeout: float) -> bytes | None:
        self._sock.settimeout(timeout)
        try:
            data, _ = self._sock.recvfrom(65535)
        except (socket.timeout, OSError):
            return None
        return data

    def send(self, frame: bytes) -> None:
        self._sock.sendto(frame, self.peer)

    def close(self) -> None:
        self._sock.close()


class LoopbackEndpoint:
    """In-process endpoint backed by two queues; see :func:`loopback_pair`."""

    def __init__(self, inbox: queue.Queue[bytes], outbox: queue.Queue[bytes]) -> None:
        self._inbox = inbox
        self._outbox = outbox

    def recv(self, timeout: float) -> bytes | None:
        try:
            return self._inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def send(self, frame: bytes) -> None:
        self._outbox.put(bytes(frame))

    def close(self) -> None:
        pass


def loopback_pair() -> tuple[LoopbackEndpoint, LoopbackEndpoint]:
    """Two connected endpoints: what one sends, the other receives.

    Give one to the bridge and keep the other as the test-side device::

        bridge_mcu, mcu = loopback_pair()
        mcu.send(b"hello")             # the bridge receives it on bridge_mcu
    """
    a_to_b: queue.Queue[bytes] = queue.Queue()
    b_to_a: queue.Queue[bytes] = queue.Queue()
    return LoopbackEndpoint(b_to_a, a_to_b), LoopbackEndpoint(a_to_b, b_to_a)
