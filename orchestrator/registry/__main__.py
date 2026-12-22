"""python -m orchestrator.registry: write scripts/windows/devices.json from the registry."""

import json
import sys

from orchestrator.registry import ROOT, windows_devices

path = ROOT / "scripts" / "windows" / "devices.json"
path.write_text(json.dumps(windows_devices(), indent=1) + "\n")
print(f"registry: {path.relative_to(ROOT)} ({len(windows_devices())} devices)", file=sys.stderr)
