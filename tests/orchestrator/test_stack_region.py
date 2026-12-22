"""Stack placement (stage 15): the manifest's stack_region and the campaign's stack_region key."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from orchestrator import campaign, manifest
from tests import needs

ROOT = Path(__file__).resolve().parents[2]


def test_regions_of_maps_a_range_onto_the_boards_sram():
    assert manifest.regions_of("l552zeq", 0x20000000, 0x20024000) == ["sram1"]
    assert manifest.regions_of("l552zeq", 0x2001C000, 0x20040000) == ["sram1", "sram2"]
    assert manifest.regions_of("l552zeq", 0x20030000, 0x20040000) == ["sram2"]
    assert manifest.regions_of("l4r5zi", 0x2007C000, 0x200A0000) == ["sram3"]
    assert manifest.regions_of("l4r5zi", 0x2003E000, 0x200A0000) == ["sram2", "sram3"]
    assert manifest.regions_of("host", 0, 1) == []


@pytest.mark.skipif(not Path(manifest.ARM_NM).exists() or shutil.which("make") is None, reason="no arm toolchain")
@pytest.mark.parametrize("region,expect", [("sram1", "sram1"), ("top", "mixed")])
def test_the_l552_layouts_put_the_stack_where_the_manifest_says(region, expect):
    env_path = f"{Path(manifest.ARM_GCC).parent}:{__import__('os').environ['PATH']}"
    args = ["make", "-s", "-C", str(ROOT / "firmware" / "harness"), "BOARD=l552zeq", "LIB=mlkem_native",
            "ALGS=ML-KEM-768", "UART=ftdi", f"STACK_REGION={region}"]
    subprocess.run(args + ["board"], check=True, capture_output=True, env={"PATH": env_path, "HOME": str(Path.home())})
    elf = Path(subprocess.run(args + ["elf-path"], check=True, capture_output=True, text=True,
                              env={"PATH": env_path, "HOME": str(Path.home())}).stdout.strip())
    r = manifest.stack_region("l552zeq", elf)
    assert r["region"] == expect
    if region == "sram1":
        assert r["stack_reserve"][0] == "0x20000000"  # the reserve starts SRAM1; .data/.bss follow it
        assert int(r["data_bss"][0], 16) == int(r["stack_reserve"][1], 16)


def test_campaign_stack_region_is_checked_per_board(tmp_path):
    needs.inputs("campaigns/smoke.yaml")
    d = yaml.safe_load((ROOT / "campaigns" / "smoke.yaml").read_text())
    d["defaults"]["e1"]["stack_region"] = "top"
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump({**d, "name": "t"}))
    runs = [r for r in campaign.load(p).runs if r["experiment"] == "e1"]
    assert runs and all(r["stack_region"] == "top" for r in runs)
    d["defaults"]["e1"]["stack_region"] = "sram2"
    p.write_text(yaml.safe_dump({**d, "name": "t"}))
    with pytest.raises(campaign.CampaignError, match="stack_region"):
        campaign.load(p)


@pytest.mark.skipif(not Path(manifest.ARM_NM).exists() or shutil.which("make") is None, reason="no arm toolchain")
@pytest.mark.parametrize("region,expect", [("sram1", "sram1"), ("top", "mixed")])
def test_the_e2_client_layouts_put_the_stack_where_the_manifest_says(region, expect):
    env = {"PATH": f"{Path(manifest.ARM_GCC).parent}:{__import__('os').environ['PATH']}", "HOME": str(Path.home())}
    args = ["make", "-s", "-C", str(ROOT / "firmware" / "e2_client"), "BOARD=l552zeq", "CELL=a", "CRYPTO=asm",
            f"STACK_REGION={region}"]
    subprocess.run(args + ["board"], check=True, capture_output=True, env=env)
    elf = Path(subprocess.run(args + ["elf-path"], check=True, capture_output=True, text=True, env=env).stdout.strip())
    assert manifest.stack_region("l552zeq", elf)["region"] == expect


def test_a_library_not_measured_on_a_board_is_refused(tmp_path):
    d = {"name": "t", "valid_from_commit": "1e8570c", "seed_base": 1, "link_seed": 1, "summarise": False,
         "defaults": {"e1": {"lib": "libcrux", "impl": "libcrux", "clock": "ref", "iterations": 5, "msg_bytes": 59,
                             "energy": False, "idle_ms": 0, "algs": ["ML-DSA-65"]}},
         "blocks": [{"experiment": "e1", "board": "l552zeq"}]}
    p = tmp_path / "t.yaml"
    p.write_text(yaml.safe_dump(d))
    with pytest.raises(campaign.CampaignError, match="SRAM1"):
        campaign.load(p)
    d["blocks"][0]["board"] = "l4r5zi"  # its SRAM1 is 192 KiB too (policy region from 2026-10-30)
    p.write_text(yaml.safe_dump(d))
    with pytest.raises(campaign.CampaignError, match="SRAM1"):
        campaign.load(p)
    d["blocks"][0]["board"] = "l552zeq"  # the rule is per set: libcrux ML-KEM stays on the L552
    d["defaults"]["e1"].update(impl="libcrux_os", algs=["ML-KEM-768"])
    p.write_text(yaml.safe_dump(d))
    assert campaign.load(p).runs
