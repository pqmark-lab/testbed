"""Provenance guard before flashing (2026-11-01, the project, the maintainer "ok"): an image is flashed only
if it was built at the checkout's commit. The build id is the image's sidecar, `fw_commit.h` in its build
directory (`#define BENCH_FW_COMMIT "<12 hex>"`), which the harness and E2 client Makefiles write for every
build. The firmware string itself is not reliably in the ELF (--gc-sections drops it from the clock-check
image). The guard exists because, from 2026-10-29 to 2026-10-30, 22 clock checks flashed a stale clock-check
image built at an earlier commit (LAB_NOTEBOOK.md, 2026-11-01).

    python -m orchestrator.provenance --image build/harness/.../harness_l552zeq.elf   # exit 1 on a mismatch
    python -m orchestrator.provenance --image ... --built   # also: the image the runner built ($CAMPAIGN_JSON)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIDECAR = "fw_commit.h"
_FW = re.compile(r'BENCH_FW_COMMIT\s+"([0-9a-f]{12}(?:-dirty)?)"')


def image_fw(image: Path) -> str | None:
    """The build id of `image` from its sidecar, or None when there is none."""
    side = image.parent / SIDECAR
    if not side.exists():
        return None
    m = _FW.search(side.read_text())
    return m.group(1) if m else None


def checkout_fw(root: Path = ROOT) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "--short=12", "HEAD"], capture_output=True,
                          text=True, check=True).stdout.strip()


def check(image: Path, fw: str | None = None) -> str | None:
    """None if `image` was built at `fw` (default: this checkout's HEAD); otherwise why it must not be flashed."""
    want = fw or checkout_fw()
    got = image_fw(image)
    if got is None:
        return f"{image}: no build id ({image.parent / SIDECAR} missing or unreadable); rebuild it with make"
    if got == f"{want}-dirty":
        return f"{image}: built from a dirty tree at {want}; commit, then rebuild with make"
    if got != want:
        return (f"{image}: built at fw {got}, not at this checkout's {want} (a stale image); rebuild it with make, "
                f"and take the path from `make ... elf-path`")
    return None


def check_built(image: Path, campaign_json: str | None) -> str | None:
    """None if `image` is the image the campaign runner built and hashed for this segment (its CAMPAIGN_JSON's
    image_sha256), or when there is no runner (a run by hand); otherwise why it must not be flashed. the project,
    2026-11-18 12:00Z item 1: the runner refuses an image that differs from the one it built, where it used to warn
    after the flash ("flashed image differs from the cached one": r1_qual's images took IDLE_MS from the
    environment)."""
    if not campaign_json:
        return None
    import hashlib
    import json
    want = json.loads(campaign_json).get("image_sha256")
    if not want:
        return None
    got = hashlib.sha256(Path(image).read_bytes()).hexdigest()
    if got != want:
        return (f"{image}: sha256 {got[:16]} is not the image the runner built ({want[:16]}); the script's build "
                f"differs from the runner's (make arguments or environment)")
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--fw", help="the run's fw id (default: this checkout's HEAD, 12 hex)")
    ap.add_argument("--built", action="store_true",
                    help="also refuse unless the image is the one the runner built ($CAMPAIGN_JSON image_sha256)")
    a = ap.parse_args(argv)
    import os
    why = check(a.image, a.fw) or (check_built(a.image, os.environ.get("CAMPAIGN_JSON")) if a.built else None)
    if why:
        print(f"provenance: refused: {why}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
