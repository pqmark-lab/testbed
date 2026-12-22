"""Per-frame CSV log plus a JSON sidecar with everything needed to reproduce the run.

CSV columns: ``timestamp`` (seconds since the bridge started, arrival of the
frame at the emulator), ``direction``, ``length`` (decoded frame bytes),
``action`` (forward / drop / oversize / drop_queue_full / crc_drop) and
``queue_delay_ms`` (empty for oversize, drop_queue_full and crc_drop frames,
which are never queued). A ``crc_drop`` row is a frame from the serial side
that failed its SLIP CRC-16; its ``length`` includes the two CRC bytes and
its ``timestamp`` is when the bridge took the count (within 20 ms).

The sidecar ``<log>.meta.json`` records the seed, the profile (name, path,
SHA-256), the mode, the start time, interpreter and package versions, and
the final summary.
"""

from __future__ import annotations

import csv
import json
import platform
from pathlib import Path
from typing import Any

from .link import Action, Direction

CSV_COLUMNS = ("timestamp", "direction", "length", "action", "queue_delay_ms")


class FrameLog:
    """Append-only CSV writer. Not thread-safe; the bridge calls it under its lock."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("w", newline="", encoding="utf-8")
        self._csv = csv.writer(self._fh, lineterminator="\n")
        self._csv.writerow(CSV_COLUMNS)

    def write(self, timestamp: float, direction: Direction, length: int,
              action: Action, queue_delay_s: float | None) -> None:
        """Append one row."""
        qd = "" if queue_delay_s is None else f"{queue_delay_s * 1000.0:.3f}"
        self._csv.writerow((f"{timestamp:.6f}", direction.value, length, action.value, qd))
        self._fh.flush()  # a killed run keeps every frame up to the last one

    def close(self) -> None:
        """Flush and close the file."""
        self._fh.close()

    @property
    def meta_path(self) -> Path:
        """Path of the JSON sidecar."""
        return self.path.with_name(self.path.name + ".meta.json")

    def write_meta(self, meta: dict[str, Any]) -> None:
        """Write the sidecar, adding interpreter and library versions."""
        import numpy

        from . import __version__

        full = {
            "emulator_version": __version__,
            "python": platform.python_version(),
            "numpy": numpy.__version__,
            **meta,
        }
        self.meta_path.write_text(json.dumps(full, indent=2, sort_keys=True) + "\n", encoding="utf-8")
