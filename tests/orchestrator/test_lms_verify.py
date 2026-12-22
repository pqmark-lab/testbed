"""orchestrator.lms_verify, the independent RFC 8554 verifier, against RFC 8554 Appendix F (E4, 2026-11-02)."""

from __future__ import annotations

import json
from pathlib import Path

from orchestrator import lms_verify

V = json.loads((Path(__file__).resolve().parents[1] / "data" / "rfc8554_vectors.json").read_text())


def b(name: str) -> bytes:
    return bytes.fromhex(V[name])


def test_rfc8554_test_cases_verify():
    for tc in ("tc1", "tc2"):
        assert lms_verify.hss_verify(b(f"{tc}_public_key"), b(f"{tc}_message"), b(f"{tc}_signature")), tc


def test_a_changed_message_or_signature_is_rejected():
    pub, msg, sig = b("tc1_public_key"), b("tc1_message"), b("tc1_signature")
    assert not lms_verify.hss_verify(pub, msg[:-1] + bytes([msg[-1] ^ 1]), sig)
    for k in (10, len(sig) // 2, len(sig) - 1):  # in the C, the y values and the path
        bad = bytearray(sig)
        bad[k] ^= 0x01
        assert not lms_verify.hss_verify(pub, msg, bytes(bad)), k
    assert not lms_verify.hss_verify(pub, msg, sig[:-1])
