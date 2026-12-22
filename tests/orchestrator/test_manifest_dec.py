"""Item 1 of the December extension (the decision of 2026-12-02): every new manifest records the image's loadable
bytes, the board's serial and the ambient temperature; the runner refuses a board run without the temperature."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from orchestrator import manifest, run
from tests import needs

ROOT = Path(__file__).resolve().parents[2]


def test_a_board_run_without_an_ambient_temperature_is_refused() -> None:
    env: dict[str, str] = {}
    assert "no ambient temperature" in run.set_ambient(None, None, env)
    assert run.set_ambient(21.5, None, env) is None
    assert env == {"AMBIENT_C": "21.5", "AMBIENT_SOURCE": "typed"}
    env = {"AMBIENT_C": "19"}
    assert run.set_ambient(None, "sensor", env) is None and env["AMBIENT_SOURCE"] == "sensor"
    assert "not a number" in run.set_ambient(None, None, {"AMBIENT_C": "warm"})
    assert "typing error" in run.set_ambient(215.0, None, {})
    assert "not one of" in run.set_ambient(20.0, None, {"AMBIENT_SOURCE": "guess"})


def test_the_manifest_records_the_ambient_temperature(monkeypatch) -> None:
    monkeypatch.delenv("AMBIENT_C", raising=False)
    assert manifest.ambient() is None
    monkeypatch.setenv("AMBIENT_C", "22.5")
    monkeypatch.setenv("AMBIENT_SOURCE", "typed")
    assert manifest.ambient() == {"c": 22.5, "source": "typed"}


def test_the_board_serial_names_what_it_is_the_serial_of() -> None:
    l4r5 = manifest.board_serial("l4r5zi")
    assert l4r5["serial_of"] == "ST-LINK on the board" and l4r5["serial"] not in ("", "unknown")
    if needs.development_repo():  # the public tree carries the registry with each serial replaced by a role name
        assert len(l4r5["serial"]) == 24
    pico = manifest.board_serial("pico2")
    assert pico["serial_of"].startswith("the debug probe") and pico["serial"] not in ("", "unknown")
    assert manifest.board_serial("l552zeq", "X123")["serial"] == "X123"


def test_the_loadable_hash_ignores_debug_sections(tmp_path: Path) -> None:
    oc = manifest.objcopy_for("l4r5zi")
    elfs = sorted((ROOT / "build" / "harness").glob("l4r5zi-*/harness_l4r5zi.elf"))
    if not Path(oc).exists() or not elfs:
        pytest.skip("allowed-skip: no ARM toolchain or no built L4R5 image in this checkout")
    elf = elfs[0]
    a = manifest.loadable_sha256("l4r5zi", elf)
    stripped = tmp_path / "s.elf"
    shutil.copy(elf, stripped)
    import subprocess
    subprocess.run([str(Path(oc).with_name("arm-none-eabi-strip")), "--strip-debug", str(stripped)], check=True)
    assert manifest.sha256(stripped) != manifest.sha256(elf)
    assert manifest.loadable_sha256("l4r5zi", stripped) == a and len(a) == 64
