"""SLIP encoder/decoder with a CRC-16 per frame."""

from __future__ import annotations

from emulator.slip import END, ESC, ESC_END, ESC_ESC, SlipDecoder, crc16, encode

AWKWARD = bytes([0x00, END, 0x41, ESC, END, ESC, 0xFF])


def test_crc_check_value() -> None:
    assert crc16(b"123456789") == 0x29B1
    assert crc16(b"") == 0xFFFF


def test_round_trip_with_special_bytes() -> None:
    frame = encode(AWKWARD)
    assert frame[0] == END and frame[-1] == END
    assert END not in frame[1:-1]
    assert SlipDecoder().feed(frame) == [AWKWARD]


def test_stream_split_at_every_byte() -> None:
    dec = SlipDecoder()
    stream = encode(b"one") + encode(AWKWARD) + encode(b"three")
    out = []
    for b in stream:
        out.extend(dec.feed(bytes([b])))
    assert out == [b"one", AWKWARD, b"three"]
    assert dec.errors == 0 and dec.crc_errors == 0


def test_empty_frames_ignored() -> None:
    assert SlipDecoder().feed(bytes([END, END, END]) + encode(b"x")) == [b"x"]


def test_bad_escape_discards_frame_and_counts_error() -> None:
    dec = SlipDecoder()
    out = dec.feed(bytes([END, 0x41, ESC, 0x42, 0x43, END]) + encode(b"ok"))
    assert out == [b"ok"]
    assert dec.errors == 1 and dec.crc_errors == 0


def test_overlong_frame_discarded() -> None:
    dec = SlipDecoder(max_frame=6)  # payload + 2 CRC bytes
    assert dec.feed(encode(b"12345") + encode(b"1234")) == [b"1234"]
    assert dec.errors == 1


def test_escape_sequences_exact() -> None:
    crc_end = crc16(bytes([END])).to_bytes(2, "big")
    assert encode(bytes([END])) == bytes([END, ESC, ESC_END]) + crc_end + bytes([END])
    assert encode(b"") == bytes([END, 0xFF, 0xFF, END])


def test_crc_mismatch_discards_frame_and_keeps_its_length() -> None:
    bad = bytearray(encode(b"abc"))
    bad[1] ^= 0x01
    dec = SlipDecoder()
    assert dec.feed(bytes(bad) + encode(b"ok")) == [b"ok"]
    assert dec.crc_errors == 1 and dec.errors == 0
    assert dec.take_crc_dropped() == [5] and dec.take_crc_dropped() == []


def test_lost_end_bytes_merge_frames_and_fail_the_crc() -> None:
    """E2 spike 3: UART byte loss merged CH2 fragments into 257 B and 483 B frames."""
    a, b = encode(b"A" * 40), encode(b"B" * 40)
    merged = a[:-1] + b[1:]  # the END between them lost
    dec = SlipDecoder()
    assert dec.feed(merged) == []
    assert dec.crc_errors == 1 and dec.take_crc_dropped() == [84]


def test_frame_shorter_than_the_crc() -> None:
    dec = SlipDecoder()
    assert dec.feed(bytes([END, 0x41, END, 0x41, 0x42, END])) == []
    assert dec.crc_errors == 2


def test_tcp_endpoint_carries_slip_frames() -> None:
    import socket
    import threading

    from emulator.endpoints import TcpSlipEndpoint

    ep = TcpSlipEndpoint(("127.0.0.1", 0))
    peer = socket.create_connection(ep.local_address)
    t = threading.Thread(target=ep.accept, kwargs={"timeout": 5})
    t.start()
    t.join()
    try:
        peer.sendall(encode(AWKWARD)[:3])  # a frame split across segments
        peer.sendall(encode(AWKWARD)[3:] + encode(b"two"))
        assert ep.recv(2.0) == AWKWARD and ep.recv(2.0) == b"two"
        ep.send(b"down")
        assert SlipDecoder().feed(peer.recv(64)) == [b"down"]
        peer.close()
        assert ep.recv(0.2) is None and ep.recv(0.2) is None  # a closed client reads as silence
    finally:
        ep.close()
