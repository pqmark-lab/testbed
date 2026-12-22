"""orchestrator/registry: loads, validates, and matches the repository."""

from __future__ import annotations

import pytest

from emulator import bundled_profiles
from orchestrator import registry
from tests import needs


def test_registry_loads_and_names_what_exists():
    r = registry.load()
    assert sorted(r.profiles) == bundled_profiles()  # every emulator profile is listed, none invented
    assert r.boards["l552zeq"]["energy_capable"] and not r.boards["l4r5zi"]["energy_capable"]
    assert r.protocol_for("e2")[0] == "e2_client"
    for lib in r.libraries.values():
        assert set(lib["algs"]) or lib.get("note")


def test_a_bad_entry_is_refused():
    with pytest.raises(registry.RegistryError, match="missing"):
        registry.validate("boards", {"x": {"name": "X"}})
    with pytest.raises(registry.RegistryError, match="does not exist"):
        registry.validate("profiles", {"p": {"file": "emulator/profiles/nope.yaml", "pass": False}})


def test_windows_device_list_is_the_registrys():
    needs.inputs("scripts/windows/devices.json")
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    got = json.loads((root / "scripts" / "windows" / "devices.json").read_text())
    assert got == registry.windows_devices(), "regenerate: python -m orchestrator.registry"


def test_ground_platforms():
    r = registry.load()
    assert r.grounds["laptop"]["qualified"]
    # 2026-11-01 (the maintainer ok): the Pi is qualified, measured and the reference; the laptop a secondary ground
    assert r.grounds["pi4b"]["qualified"] and r.grounds["pi4b"]["network"]["measurement_ok"]
    assert registry.reference_ground(r) == "pi4b"
    with pytest.raises(registry.RegistryError, match="qualified must be"):
        registry.validate("grounds", {"g": {"name": "G", "host": "h", "repo": "r", "platform": {}, "network": {}}})
    two = {g: {**r.grounds[g], "reference": True} for g in ("laptop", "pi4b")}
    with pytest.raises(registry.RegistryError, match="exactly one qualified ground"):
        registry.validate("grounds", two)
