#!/usr/bin/env python3
"""Decode the DTLS records in slowlink.py's --payload-log, standard library only.

    python3 decode_dtls.py payloads.csv

One line per record: time, direction, the relay's action, and the record header.
- DTLSPlaintext (RFC 9147 §4): content type, version, epoch, sequence number, length.
- The unified header of encrypted records (first byte 001xxxxx): only its flags; the content is encrypted.
- Handshake records: the message type (1 ClientHello, 2 ServerHello / HelloRetryRequest) and message_seq.
- ACK records (content type 26, §7): every record number they acknowledge, as (epoch, sequence).
"""

from __future__ import annotations

import csv
import sys

TYPES = {20: "change_cipher_spec", 21: "alert", 22: "handshake", 23: "application_data", 25: "heartbeat", 26: "ack"}
HS = {1: "client_hello", 2: "server_hello/hello_retry_request", 4: "new_session_ticket", 8: "encrypted_extensions",
      11: "certificate", 13: "certificate_request", 15: "certificate_verify", 20: "finished"}


def records(b: bytes):
    i = 0
    while i < len(b):
        if b[i] & 0xE0 == 0x20:  # unified header: encrypted, the rest of the datagram unless a length is present
            yield {"kind": "encrypted (unified header)", "flags": f"0x{b[i]:02x}"}
            return
        if len(b) - i < 13:
            yield {"kind": f"truncated ({len(b) - i} B left)"}
            return
        ctype, ver, epoch = b[i], b[i + 1:i + 3].hex(), int.from_bytes(b[i + 3:i + 5], "big")
        seq, n = int.from_bytes(b[i + 5:i + 11], "big"), int.from_bytes(b[i + 11:i + 13], "big")
        body = b[i + 13:i + 13 + n]
        r = {"kind": TYPES.get(ctype, f"type {ctype}"), "version": ver, "epoch": epoch, "seq": seq, "length": n}
        if ctype == 22 and len(body) >= 12:
            r["handshake"] = HS.get(body[0], f"type {body[0]}")
            r["message_seq"] = int.from_bytes(body[4:6], "big")
            r["fragment"] = f"offset {int.from_bytes(body[6:9], 'big')} length {int.from_bytes(body[9:12], 'big')} " \
                            f"of {int.from_bytes(body[1:4], 'big')}"
        if ctype == 26 and len(body) >= 2:
            m = int.from_bytes(body[:2], "big")
            r["acked"] = [(int.from_bytes(body[2 + k:10 + k], "big"), int.from_bytes(body[10 + k:18 + k], "big"))
                          for k in range(0, m, 16)]
            r["hex"] = b[i:i + 13 + n].hex()
        yield r
        i += 13 + n


def main(path: str) -> int:
    with open(path) as f:
        for row in csv.DictReader(f):
            for r in records(bytes.fromhex(row["hex"])):
                rest = " ".join(f"{k}={v}" for k, v in r.items() if k != "kind")
                print(f"{float(row['t_s']):9.3f} {row['direction']:4} {row['length']:>4} B {row['action']:10} {r['kind']}  {rest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
