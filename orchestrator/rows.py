"""Harness rows' integrity check.

From schema 5 every harness row ends with ",0x<crc>": the CRC-16/CCITT-FALSE (firmware/harness/slip.c slip_crc16, the
R1 stream lines' CRC) of the row's text before that last comma. A row whose CRC does not match was changed in transit
(a lost, inserted or substituted character) and is refused: never repaired, counted where the run is recorded (the
manifest, `rows_refused`) and in the summaries. Rows of schema 4 and earlier carry no check: they are accepted as
before, and the record says so (no row check before schema 5; the measured hole, 2026-11-19 11:4xZ).

    from orchestrator import rows
    good, refused = rows.check_lines(lines)      # header and '#' lines pass through; refused counts rows
"""

from __future__ import annotations

CRC_SCHEMA = 5  # the first schema whose rows carry the CRC


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final XOR): firmware/harness/slip.c
    slip_crc16, which the harness appends to every row (and the stream image to every #trng_s line)."""
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def row_ok(line: str) -> bool:
    """True if `line` (one harness row, no newline) passes its integrity check, or carries none (schema < 5)."""
    line = line.rstrip("\r\n")
    schema = line.split(",", 1)[0]
    if not schema.isdigit() or int(schema) < CRC_SCHEMA:
        return True
    body, sep, got = line.rpartition(",")
    if not sep or not got.startswith("0x") or len(got) != 6:
        return False
    try:
        return crc16(body.encode("utf-8", errors="replace")) == int(got, 16)
    except ValueError:
        return False


def is_row(line: str) -> bool:
    """A data row: not a '#' line, not the header, not empty."""
    s = line.strip()
    return bool(s) and not s.startswith("#") and not s.startswith("schema,")


def check_lines(lines: list[str]) -> tuple[list[str], int]:
    """(the lines without the rows that fail their check, the number of rows refused)."""
    good, refused = [], 0
    for line in lines:
        if is_row(line) and not row_ok(line):
            refused += 1
            continue
        good.append(line)
    return good, refused
