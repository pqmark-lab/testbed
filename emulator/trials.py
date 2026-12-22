"""Trials on the link: in-band trial markers, the pass phase per trial, the per-trial log.

A client that runs trials back to back (the E2 client, firmware/e2_client)
sends a **trial marker** on the serial side just before each trial's first
datagram, and an **end marker** after its last trial. The bridge consumes
markers; they never reach the emulated link or the ground side. Wire
format, one SLIP frame (CRC as any frame), 14 bytes, big-endian::

    00 'E' '2' 'M'   magic (no DTLS record starts with 0x00)
    01               version
    'T' | 'E'        trial start | end of the run
    u32              trial index (for 'E': the number of trials run)
    u32              the client's rx_crc_dropped so far (frames it received
                     from the emulator that failed their CRC)

At a trial marker the bridge, unless the phase mode is ``continuous``:

* starts the pass over at the trial's **phase** (seconds into the pass
  schedule; without a pass section the profile is constant and only the
  rest applies);
* reseeds both directions' Gilbert-Elliott models from (seed, trial index),
  so trial k sees the same loss draws in every run with the same seed and
  frame sequence;
* empties both transmit queues and drops frames still in flight from the
  previous trial (logged ``flushed``).

Phase modes (``--trial-phase``, or ``pass.trial_phase`` in a profile; the
command line wins; default ``restart``):

* ``restart``: phase 0, the pass starts over at every trial;
* a number: that many seconds into the pass, for every trial;
* ``seeded``: phase drawn uniformly over the pass from (seed, trial index),
  the same for trial k in every run with that seed;
* ``continuous``: no reset; one pass from bridge start, as before stage 9.

Until the first marker arrives the link runs from bridge start, so a pass
profile without markers behaves as before. After the first marker (any
mode but ``continuous``) the bridge no longer exits when a trial's pass
expires: the link closes until the next marker.

The per-trial log ``<log stem>_trials.csv`` (``link_trials.csv`` next to
``link.csv``) has :data:`TRIAL_COLUMNS`. A trial's row is written when the
trial starts (counters empty, ``end`` = ``open``) and again, complete, when
it ends, so a run that is killed still records every trial's link; readers
take the last row of each trial.
"""

from __future__ import annotations

import csv
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAGIC = b"\x00E2M"
VERSION = 1
MARKER_LEN = 14
#: With ``--passes 2`` (E4 resume, 2026-11-03): each trial's second pass, opening ``pass_gap_s`` after the
#: first closes (``pass2_t_s``: on the run clock, as ``t_s``), with the loss seed ``seed:trial:2``. A frame of the
#: trial is in pass 2 if its link.csv timestamp is >= pass2_t_s.
PASS2_COLUMNS = ("passes", "pass_gap_s", "pass1_close_t_s", "pass2_t_s", "pass2_close_t_s", "pass2_loss_seed")

MODES = ("restart", "seeded", "continuous")

TRIAL_COLUMNS = (
    "trial", "t_s", "pass_phase_s", "rate_bps", "delay_ms", "p_loss_good", "p_loss_bad", "mode", "loss_seed",
    "up_frames", "up_forward", "up_drop", "up_crc_drop", "down_frames", "down_forward", "down_drop",
    "flushed", "crc_drop_down", "end",
)


@dataclass(frozen=True, slots=True)
class Marker:
    """A decoded trial marker."""

    kind: str          # "T" trial start, "E" end of run
    trial: int
    rx_crc_dropped: int


def encode_marker(kind: str, trial: int, rx_crc_dropped: int = 0) -> bytes:
    """The marker payload (before SLIP framing); for tests and host clients."""
    return MAGIC + struct.pack(">BcII", VERSION, kind.encode(), trial, rx_crc_dropped)


def parse_marker(frame: bytes) -> Marker | None:
    """The marker in ``frame``, or None if ``frame`` is not one."""
    if len(frame) != MARKER_LEN or not frame.startswith(MAGIC):
        return None
    version, kind, trial, crc = struct.unpack(">BcII", frame[4:])
    if version != VERSION or kind not in (b"T", b"E"):
        return None
    return Marker(kind.decode(), trial, crc)


def parse_mode(text: str | float | int | None) -> str | float | None:
    """``restart`` / ``seeded`` / ``continuous`` or a phase in seconds (>= 0); None passes through."""
    if text is None or isinstance(text, (int, float)) and not isinstance(text, bool):
        if text is not None and text < 0:
            raise ValueError(f"trial phase must be >= 0 s, got {text!r}")
        return None if text is None else float(text)
    if text in MODES:
        return text
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"trial phase must be one of {', '.join(MODES)} or seconds, got {text!r}") from None
    if value < 0:
        raise ValueError(f"trial phase must be >= 0 s, got {text!r}")
    return value


def phase_for(mode: str | float, seed: int, trial: int, duration_s: float | None) -> float:
    """Seconds into the pass at which ``trial`` starts (``mode`` not continuous)."""
    if mode == "restart":
        return 0.0
    if mode == "seeded":
        if duration_s is None:
            return 0.0
        return float(np.random.default_rng(np.random.SeedSequence([seed, trial, 1])).uniform(0.0, duration_s))
    return float(mode)


class TrialLog:
    """``<stem>_trials.csv`` writer; one row per trial, written when the trial ends."""

    def __init__(self, link_log: Path, extra_columns: tuple[str, ...] = ()) -> None:
        self.path = link_log.with_name(link_log.stem + "_trials.csv")
        self._fh = self.path.open("w", newline="", encoding="utf-8")
        # extra_columns: PASS2_COLUMNS with --passes 2 (after ``end``); none otherwise, the header unchanged
        self._csv = csv.DictWriter(self._fh, fieldnames=TRIAL_COLUMNS + tuple(extra_columns), lineterminator="\n")
        self._csv.writeheader()

    def write(self, row: dict[str, object]) -> None:
        self._csv.writerow(row)
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()
