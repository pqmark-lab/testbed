"""The committed E4 vectors (ground/e4_vectors, made by ground/e4_sign): sizes, hashes as listed, and the LMS
signature checked by the independent RFC 8554 verifier (orchestrator/lms_verify.py), not by wolfCrypt."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from orchestrator import lms_verify

D = Path(__file__).resolve().parents[2] / "ground" / "e4_vectors"
SIZES = {"image": 65536, "mldsa44_pk": 1312, "mldsa44_sig": 2420, "mldsa44_mu": 64, "slhdsa128s_pk": 32,
         "slhdsa128s_sig": 7856, "lms_pk": 60, "lms_sig": 1456, "ecdsa_pk": 64, "ecdsa_sig": 64}


def h(name: str) -> bytes:
    return bytes.fromhex((D / f"{name}.hex").read_text().replace("\n", ""))


def test_sizes_and_hashes_match_vectors_txt():
    listed = dict(re.findall(r"^(\S+)\s+\d+ bytes\s+sha256 ([0-9a-f]{64})$", (D / "vectors.txt").read_text(), re.M))
    for name, size in SIZES.items():
        b = h(name)
        assert len(b) == size, name
        assert hashlib.sha256(b).hexdigest() == listed[name], name


def test_the_image_is_the_seeded_shake256():
    assert h("image") == hashlib.shake_256(b"pqc-testbed e4 image 1").digest(65536)


def test_the_lms_signature_verifies_independently_and_a_flipped_bit_does_not():
    img, pk, sig = h("image"), h("lms_pk"), h("lms_sig")
    assert lms_verify.hss_verify(pk, img, sig)
    bad = bytearray(sig)
    bad[100] ^= 1
    assert not lms_verify.hss_verify(pk, img, bytes(bad))
    assert not lms_verify.hss_verify(pk, img[:-1] + bytes([img[-1] ^ 1]), sig)
