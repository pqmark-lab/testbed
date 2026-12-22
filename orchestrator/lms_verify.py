"""An independent LMS / HSS verifier (RFC 8554), Python and hashlib only (E4, stage 17, 2026-11-02).

It exists to check wolfCrypt's LMS against something that is not wolfCrypt: RFC 8554 Appendix F's test cases, and
the E4 vector signed on the host by wolfCrypt (docs/qualification/e4_verifiers.md, item 3). It implements the
SHA-256 parameter sets with n = m = 32: LM-OTS types 1-4 (W1, W2, W4, W8) and LMS types 5-9 (H5 ... H25), as
Algorithms 4b (LM-OTS candidate public key), 6a (LMS candidate root) and the HSS verification of Section 6.3.

    from orchestrator import lms_verify
    lms_verify.hss_verify(public_key, message, signature) -> bool
"""

from __future__ import annotations

import hashlib
import struct

D_PBLC, D_MESG, D_LEAF, D_INTR = b"\x80\x80", b"\x81\x81", b"\x82\x82", b"\x83\x83"

# LM-OTS (Table 1): type -> (n, w, p, ls)
LMOTS = {1: (32, 1, 265, 7), 2: (32, 2, 133, 6), 3: (32, 4, 67, 4), 4: (32, 8, 34, 0)}
# LMS (Table 2): type -> (m, h)
LMS = {5: (32, 5), 6: (32, 10), 7: (32, 15), 8: (32, 20), 9: (32, 25)}


def _h(*parts: bytes) -> bytes:
    return hashlib.sha256(b"".join(parts)).digest()


def _u32(x: int) -> bytes:
    return struct.pack(">I", x)


def _coef(s: bytes, i: int, w: int) -> int:
    return (s[(i * w) // 8] >> (8 - (w * (i % (8 // w)) + w))) & ((1 << w) - 1)


def _checksum(q: bytes, n: int, w: int, ls: int) -> int:
    total = sum((1 << w) - 1 - _coef(q, i, w) for i in range(n * 8 // w))
    return (total << ls) & 0xFFFF


def lmots_candidate(msg: bytes, sig: bytes, I: bytes, q: int, otstype: int) -> bytes:  # noqa: E741
    """Algorithm 4b: the candidate LM-OTS public key Kc."""
    n, w, p, ls = LMOTS[otstype]
    if len(sig) != 4 + n * (p + 1) or struct.unpack(">I", sig[:4])[0] != otstype:
        raise ValueError("LM-OTS signature: wrong length or type")
    c, y = sig[4:4 + n], sig[4 + n:]
    Q = _h(I, _u32(q), D_MESG, c, msg)
    Qc = Q + struct.pack(">H", _checksum(Q, n, w, ls))
    z = []
    for i in range(p):
        a = _coef(Qc, i, w)
        tmp = y[i * n:(i + 1) * n]
        for j in range(a, (1 << w) - 1):
            tmp = _h(I, _u32(q), struct.pack(">H", i), bytes([j]), tmp)
        z.append(tmp)
    return _h(I, _u32(q), D_PBLC, *z)


def lms_verify(public_key: bytes, msg: bytes, sig: bytes) -> bool:
    """Algorithm 6 (with 6a): one LMS signature against one LMS public key."""
    if len(public_key) < 8:
        return False
    lmstype, otstype = struct.unpack(">II", public_key[:8])
    if lmstype not in LMS or otstype not in LMOTS:
        return False
    m, h = LMS[lmstype]
    n, _, p, _ = LMOTS[otstype]
    I, T1 = public_key[8:24], public_key[24:]  # noqa: E741
    if len(T1) != m or len(sig) < 8:
        return False
    q = struct.unpack(">I", sig[:4])[0]
    ots_len = 4 + n * (p + 1)
    if len(sig) != 4 + ots_len + 4 + h * m or q >= (1 << h):
        return False
    ots = sig[4:4 + ots_len]
    if struct.unpack(">I", ots[:4])[0] != otstype or struct.unpack(">I", sig[4 + ots_len:8 + ots_len])[0] != lmstype:
        return False
    path = sig[8 + ots_len:]
    try:
        Kc = lmots_candidate(msg, ots, I, q, otstype)
    except ValueError:
        return False
    node = (1 << h) + q
    tmp = _h(I, _u32(node), D_LEAF, Kc)
    for i in range(h):
        sib = path[i * m:(i + 1) * m]
        tmp = _h(I, _u32(node // 2), D_INTR, sib, tmp) if node % 2 else _h(I, _u32(node // 2), D_INTR, tmp, sib)
        node //= 2
    return tmp == T1


def _lms_sig_len(sig: bytes) -> int:
    """The length of the LMS signature at the start of `sig` (from its q, LM-OTS type and LMS type)."""
    otstype = struct.unpack(">I", sig[4:8])[0]
    n, _, p, _ = LMOTS[otstype]
    ots_len = 4 + n * (p + 1)
    lmstype = struct.unpack(">I", sig[4 + ots_len:8 + ots_len])[0]
    m, h = LMS[lmstype]
    return 4 + ots_len + 4 + h * m


def _lms_pub_len(pub: bytes) -> int:
    return 8 + 16 + LMS[struct.unpack(">I", pub[:4])[0]][0]


def hss_verify(public_key: bytes, msg: bytes, sig: bytes) -> bool:
    """Section 6.3: HSS verification; L = 1 is a single LMS signature with Nspk = 0."""
    try:
        levels = struct.unpack(">I", public_key[:4])[0]
        nspk = struct.unpack(">I", sig[:4])[0]
        if nspk + 1 != levels:
            return False
        key, rest = public_key[4:], sig[4:]
        for _ in range(nspk):
            n_sig = _lms_sig_len(rest)
            s, rest = rest[:n_sig], rest[n_sig:]
            n_pub = _lms_pub_len(rest)
            pub, rest = rest[:n_pub], rest[n_pub:]
            if not lms_verify(key, pub, s):
                return False
            key = pub
        return lms_verify(key, msg, rest)
    except (KeyError, struct.error, IndexError):
        return False
