"""The build id of every image is the commit as 12 hex (2026-11-07): `git describe` returned the annotated tag
final-2026-11-07 instead, which orchestrator/provenance.py cannot match against HEAD, so every flash was refused."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_makefiles_take_the_commit_from_rev_parse_not_describe():
    for mk in ("firmware/harness/Makefile", "firmware/e2_client/Makefile", "ground/e2_server/Makefile"):
        line = next(l for l in (ROOT / mk).read_text().splitlines() if l.startswith("FW_COMMIT"))
        assert "rev-parse --short=12 HEAD" in line and "describe" not in line, mk
