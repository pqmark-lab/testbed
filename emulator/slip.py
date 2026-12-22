"""SLIP framing (RFC 1055) with a CRC-16 per frame, for the serial side of the bridge.

The MCU harness sends each packet as ``END escape(payload || crc) END``:
the payload is followed by its CRC-16/CCITT-FALSE (poly 0x1021, init
0xFFFF, no reflection, no final xor; ``123456789`` -> ``0x29B1``), high byte
first, and both are escaped so the frame never contains a bare ``END``
byte. :func:`encode` builds such a frame and :class:`SlipDecoder` turns an
arbitrary byte stream back into payloads, however the stream is split
across reads. The C side is ``firmware/harness/slip.c``.

The CRC (stage 9) catches what SLIP alone cannot: bytes lost on the UART
used to merge two frames, or shorten one, without any framing error. A
frame whose CRC does not match, or that is shorter than the CRC, is
discarded and counted in :attr:`SlipDecoder.crc_errors`; the lengths of
such frames are kept in :attr:`SlipDecoder.crc_dropped` until taken.

One deliberate departure from RFC 1055: an ``ESC`` followed by anything other
than ``ESC_END`` / ``ESC_ESC`` is treated as a corrupt frame and the whole frame
is discarded (and counted in :attr:`SlipDecoder.errors`) instead of being passed
on with the stray byte. For a measurement tool, a silently altered frame is
worse than a missing one.
"""

from __future__ import annotations

import binascii

END = 0xC0
ESC = 0xDB
ESC_END = 0xDC
ESC_ESC = 0xDD

#: Bytes of CRC after the payload, inside the frame.
CRC_BYTES = 2

#: Frames longer than this (decoded, CRC included) are discarded as line noise.
DEFAULT_MAX_FRAME = 65535


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE of ``data``."""
    return binascii.crc_hqx(data, 0xFFFF)


def _escape(data: bytes) -> bytes:
    body = data.replace(bytes([ESC]), bytes([ESC, ESC_ESC]))
    return body.replace(bytes([END]), bytes([ESC, ESC_END]))


def encode(payload: bytes) -> bytes:
    """Return ``payload`` as one SLIP frame with its CRC, between a leading and a trailing END.

    The leading END flushes any line noise the receiver may have buffered.
    """
    return bytes([END]) + _escape(payload + crc16(payload).to_bytes(2, "big")) + bytes([END])


class SlipDecoder:
    """Incremental SLIP decoder that checks each frame's CRC.

    Feed it bytes as they arrive; it returns every good payload completed so
    far (CRC removed). Empty frames (back-to-back END bytes) are ignored.
    """

    def __init__(self, max_frame: int = DEFAULT_MAX_FRAME) -> None:
        self.max_frame = max_frame
        #: Number of frames discarded for a bad escape or for exceeding ``max_frame``.
        self.errors = 0
        #: Number of frames discarded for a CRC mismatch (or shorter than the CRC).
        self.crc_errors = 0
        #: Lengths (CRC included) of CRC-failed frames not yet taken; see :meth:`take_crc_dropped`.
        self.crc_dropped: list[int] = []
        self._buf = bytearray()
        self._escaped = False
        self._corrupt = False

    def feed(self, data: bytes) -> list[bytes]:
        """Consume ``data`` and return the list of good payloads it completed."""
        frames: list[bytes] = []
        for byte in data:
            if byte == END:
                if self._corrupt:
                    self.errors += 1
                elif self._buf:
                    body = bytes(self._buf)
                    if len(body) <= CRC_BYTES or crc16(body[:-CRC_BYTES]) != int.from_bytes(body[-CRC_BYTES:], "big"):
                        self.crc_errors += 1
                        self.crc_dropped.append(len(body))
                    else:
                        frames.append(body[:-CRC_BYTES])
                self._reset()
                continue
            if self._corrupt:
                continue
            if self._escaped:
                self._escaped = False
                if byte == ESC_END:
                    byte = END
                elif byte == ESC_ESC:
                    byte = ESC
                else:
                    self._corrupt = True
                    continue
            elif byte == ESC:
                self._escaped = True
                continue
            if len(self._buf) >= self.max_frame:
                self._corrupt = True
                continue
            self._buf.append(byte)
        return frames

    def take_crc_dropped(self) -> list[int]:
        """Return and forget the lengths of the frames that failed their CRC since the last call."""
        out, self.crc_dropped = self.crc_dropped, []
        return out

    def _reset(self) -> None:
        self._buf.clear()
        self._escaped = False
        self._corrupt = False
