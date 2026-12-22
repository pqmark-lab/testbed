#!/usr/bin/env python3
"""A slow, lossy UDP link between a DTLS client and server, standard library only.

    python3 slowlink.py --listen 11112 --server 11111 --rate 9600 --delay-ms 8 \
        --queue-bytes 65536 --drop-down 9 --log link.csv

The client connects to 127.0.0.1:<listen>; datagrams go to 127.0.0.1:<server>.
Each direction is a FIFO serialised at --rate bit/s, plus --delay-ms one way.
A datagram that would push the bytes waiting in a direction over
--queue-bytes is dropped on arrival. --drop-down N (repeatable) drops the
N-th server-to-client datagram (counting from 1) after it has used its slot
on the link, as a loss on the air would; likewise --drop-up. Nothing else is
lost. Every datagram is logged: time (s from start), direction (up = client
to server), length, action (forward | drop | queue_full). --payload-log PATH
(optional) also writes each datagram's bytes, in hex, with the same four
columns (decode_dtls.py beside this script reads it).

Stops after --duration seconds, or on SIGTERM / SIGINT.
"""

from __future__ import annotations

import argparse
import heapq
import selectors
import signal
import socket
import sys
import time


class Direction:
    def __init__(self, name: str, rate_bps: float, delay_s: float, queue_bytes: int, drops: set[int]):
        self.name, self.rate, self.delay, self.limit, self.drops = name, rate_bps / 8.0, delay_s, queue_bytes, drops
        self.free_at = 0.0
        self.waiting: list[tuple[float, int]] = []  # (tx_end, length) of datagrams not yet sent
        self.count = 0

    def admit(self, now: float, length: int) -> tuple[str, float]:
        self.waiting = [(t, n) for t, n in self.waiting if t > now]
        if sum(n for _, n in self.waiting) + length > self.limit:
            return "queue_full", 0.0
        self.count += 1
        start = max(now, self.free_at)
        tx_end = start + length / self.rate
        self.free_at = tx_end
        self.waiting.append((tx_end, length))
        if self.count in self.drops:
            return "drop", 0.0
        return "forward", tx_end + self.delay


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--listen", type=int, required=True)
    ap.add_argument("--server", type=int, required=True)
    ap.add_argument("--rate", type=float, default=9600.0)
    ap.add_argument("--delay-ms", type=float, default=8.0)
    ap.add_argument("--queue-bytes", type=int, default=65536)
    ap.add_argument("--drop-down", type=int, action="append", default=[])
    ap.add_argument("--drop-up", type=int, action="append", default=[])
    ap.add_argument("--duration", type=float, default=600.0)
    ap.add_argument("--log", required=True)
    ap.add_argument("--payload-log", help="also log every datagram's bytes (hex) to this CSV")
    a = ap.parse_args(argv)

    near = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    near.bind(("127.0.0.1", a.listen))
    far = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    far.bind(("127.0.0.1", 0))
    server = ("127.0.0.1", a.server)
    up = Direction("up", a.rate, a.delay_ms / 1e3, a.queue_bytes, set(a.drop_up))
    down = Direction("down", a.rate, a.delay_ms / 1e3, a.queue_bytes, set(a.drop_down))
    sel = selectors.DefaultSelector()
    sel.register(near, selectors.EVENT_READ, up)
    sel.register(far, selectors.EVENT_READ, down)
    pending: list[tuple[float, int, bytes, str]] = []  # (deliver_at, seq, data, direction)
    client: tuple[str, int] | None = None
    stop = False

    def on_signal(*_: object) -> None:
        nonlocal stop
        stop = True
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    t0 = time.monotonic()
    seq = 0
    plog = open(a.payload_log, "w") if a.payload_log else None
    if plog:
        plog.write("t_s,direction,length,action,hex\n")
    with open(a.log, "w") as log:
        log.write("t_s,direction,length,action\n")
        while not stop and time.monotonic() - t0 < a.duration:
            now = time.monotonic()
            timeout = max(0.0, pending[0][0] - now) if pending else 0.05
            for key, _ in sel.select(min(timeout, 0.05)):
                data, addr = key.fileobj.recvfrom(65535)
                d: Direction = key.data
                if d is up:
                    client = addr
                now = time.monotonic()
                action, at = d.admit(now - t0, len(data))
                log.write(f"{now - t0:.6f},{d.name},{len(data)},{action}\n")
                if plog:
                    plog.write(f"{now - t0:.6f},{d.name},{len(data)},{action},{data.hex()}\n")
                    plog.flush()
                if action == "forward":
                    seq += 1
                    heapq.heappush(pending, (t0 + at, seq, data, d.name))
            now = time.monotonic()
            while pending and pending[0][0] <= now:
                _, _, data, name = heapq.heappop(pending)
                if name == "up":
                    far.sendto(data, server)
                elif client is not None:
                    near.sendto(data, client)
    if plog:
        plog.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
