"""The Pico 2 scaffold builds (2026-11-05, compile-only: firmware/pico2, docs/pico2_bringup.md): both cores, the
SRAM and XIP layouts, an IMAGE_DEF block where the boot ROM looks, the stack reserve in one region (SRAM4-7 by
default since B1, 2026-11-05)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from orchestrator import manifest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "firmware" / "harness"
RISCV = Path.home() / "toolchains" / "xpack-riscv-none-elf-gcc-15.2.0-1" / "bin"
SDK = ROOT / "libs" / "pico-sdk" / "src" / "common" / "boot_picobin_headers" / "include" / "boot" / "picobin.h"


def _build(board: str, *extra: str) -> Path:
    out = subprocess.run(["make", "-s", "-C", str(HARNESS), f"BOARD={board}", "LIB=mlkem_native", *extra],
                         capture_output=True, text=True, check=True).stdout
    elf = subprocess.run(["make", "-s", "-C", str(HARNESS), f"BOARD={board}", "LIB=mlkem_native", *extra, "elf-path"],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert "built" in out or Path(elf).exists()
    return Path(elf)


def _symbols(nm: str, elf: Path) -> dict[str, int]:
    out = subprocess.run([nm, str(elf)], capture_output=True, text=True, check=True).stdout
    return {f[2]: int(f[0], 16) for f in (l.split() for l in out.splitlines()) if len(f) == 3}


@pytest.mark.skipif(not Path(manifest.ARM_GCC).exists() or not SDK.exists(),
                    reason="allowed-skip: no Arm toolchain or no libs/pico-sdk checkout")
def test_the_m33_image_has_its_boot_block_first_and_its_stack_in_sram4_7():
    nm = str(Path(manifest.ARM_GCC).with_name("arm-none-eabi-nm"))
    s = _symbols(nm, _build("pico2"))
    assert s["vectors"] == 0x10000000 and 0x10000000 < s["embedded_block"] < 0x10001000  # first 4 kB of flash
    assert 0x20040000 < s["_estack"] <= 0x20080000      # the reserve in SRAM4-7 (the default since B1, 2026-11-05)
    assert 0x20000000 <= s["main"] < 0x20040000                     # code runs from SRAM, in SRAM0-3
    x = _symbols(nm, _build("pico2", "XIP=1"))
    assert 0x10000000 < x["main"] < 0x10400000                                           # XIP: code in flash
    if shutil.which("picotool"):
        uf2 = _build("pico2").with_suffix(".uf2")
        info = subprocess.run(["picotool", "info", "-a", str(uf2)], capture_output=True, text=True).stdout
        assert "image def" in info and "ARM Secure" in info and "vector table:        0x10000000" in info


@pytest.mark.skipif(not (RISCV / "riscv-none-elf-gcc").exists() or not SDK.exists(),
                    reason="allowed-skip: no RISC-V toolchain (~/toolchains, the laptop's) or no libs/pico-sdk checkout")
def test_the_hazard3_image_has_its_entry_point_block_and_reads_mcycle():
    elf = _build("pico2_rv")
    s = _symbols(str(RISCV / "riscv-none-elf-nm"), elf)
    assert s["embedded_block"] < 0x10001000 and 0x10000000 <= s["reset_handler"] < 0x10001000
    assert 0x20040000 < s["_estack"] <= 0x20080000 and 0x20000000 <= s["main"] < 0x20040000  # B1 default
    dis = subprocess.run([str(RISCV / "riscv-none-elf-objdump"), "-d", str(elf)], capture_output=True, text=True).stdout
    assert "csrw\tmcountinhibit,zero" in dis.replace(" ", "") or "mcountinhibit" in dis
    assert "mcycle" in dis


def test_every_openocd_board_has_a_probe_entry_and_a_harness_case():
    """2026-11-05: the Pico 2 flashes through the Debug Probe (registry flash.method openocd): manifest.BOARDS holds
    its OpenOCD configs and probe readout, and scripts/e1_harness.sh has its board case."""
    from orchestrator import manifest, registry
    reg = registry.load()
    harness = (Path(__file__).resolve().parents[2] / "scripts" / "e1_harness.sh").read_text()
    for name, b in reg.boards.items():
        if b["flash"].get("method") != "openocd":
            continue
        assert name in manifest.BOARDS, name
        cfgs = manifest.BOARDS[name]["openocd"]
        assert b["flash"]["interface"] in cfgs and b["flash"]["target"] in cfgs, name
        assert name in harness.split("case \"$BOARD\" in", 1)[1].split("esac", 1)[0], name
    assert manifest.BOARDS["pico2"]["probe"] == "cmsis-dap"
    for name, b in reg.boards.items():  # run.py build_image reads e1_uart for every E1 board (2026-11-05: KeyError)
        if "e1" in b.get("experiments", []):
            assert b.get("e1_uart") in ("vcp", "ftdi"), name
    assert reg.toolchains["openocd_rpi"]["path"]


@pytest.mark.parametrize("board", ["pico2", "pico2_rv"])
def test_stack_region_sram4_7_moves_only_the_stack(board):
    """B1 (2026-11-05): STACK_REGION=sram4_7 puts the whole reserve in SRAM4-7 and keeps code, data and .bss in
    SRAM0-3 (the heap limited to them); the manifest records one region for each layout, on both architectures."""
    if not Path(manifest.ARM_GCC).exists() or not SDK.exists() or (board == "pico2_rv" and not (RISCV / "riscv-none-elf-gcc").exists()):
        pytest.skip("allowed-skip: no toolchain for this core or no libs/pico-sdk checkout")
    low_elf = _build(board, "STACK_REGION=sram0_3")
    low = manifest.stack_region(board, low_elf)
    moved_elf = _build(board)  # the default since B1: sram4_7
    moved = manifest.stack_region(board, moved_elf)
    assert low["region"] == "sram0_3" and moved["region"] == "sram4_7"
    assert moved["data_bss_regions"] == ["sram0_3"] and "-stksram0_3" in str(low_elf) and "-stk" not in str(moved_elf)
    s = _symbols(manifest.nm_for(board), moved_elf)
    assert s["_heap_limit"] == 0x20040000 and s["_stext"] == 0x20000000


@pytest.mark.parametrize("code,stack", [("sram0_3", "sram0_3"), ("sram0_3", "sram4_7"),
                                        ("sram4_7", "sram0_3"), ("sram4_7", "sram4_7")])
def test_code_and_stack_regions_cross(code, stack):
    """B1's extra arm (2026-11-05): CODE_REGION and STACK_REGION are independent, each layout puts code and stack
    where it says, and the manifest records both (code_regions from _stext/_etext)."""
    if not Path(manifest.ARM_GCC).exists() or not SDK.exists():
        pytest.skip("allowed-skip: no Arm toolchain or no libs/pico-sdk checkout")
    r = manifest.stack_region("pico2", _build("pico2", f"STACK_REGION={stack}", f"CODE_REGION={code}"))
    assert r["region"] == stack and r["code_regions"] == [code] and r["data_bss_regions"] == [code]
