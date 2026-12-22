"""Write a run manifest (manifest.json) next to raw E1 data.

Everything needed to reproduce or audit a run: date, board and debug probe
(probed live through OpenOCD), toolchain versions, clock, repository and
library commits, build flags, the exact command, and SHA-256 of the image
and of every raw file in the run directory.

    python -m orchestrator.manifest --run-dir data/raw/e1/l4r5zi/pqclean/<commit>/<run> \\
        --board l4r5zi --clock-hz 20000000 --image build/.../harness_l4r5zi.elf \\
        --lib pqclean=libs/PQClean --flags "-O3 ..." --command "make ..." --note "..."
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from orchestrator.optional import NOT_IN_RELEASE, optional
from orchestrator.optional import optional as _optional

vendor = optional("vendor")  # vendor integration is private (docs/RELEASE_PROCESS.md section 2); needed only for --vendor

ROOT = Path(__file__).resolve().parents[1]
# The pinned Arm toolchain: the laptop's /opt install, else the same release on PATH (CI installs it under $HOME;
# the hard-coded /opt path made CI skip test_stack_region without an allowed reason, a red gate since 2026-10-30).
_ARM_OPT = "/opt/arm-gnu-toolchain-13.3.rel1/bin/arm-none-eabi-gcc"
ARM_GCC = _ARM_OPT if Path(_ARM_OPT).exists() else (shutil.which("arm-none-eabi-gcc") or _ARM_OPT)
# The Hazard3 build's compiler (registry toolchains riscv_gcc; firmware/harness/Makefile RISCV_GCC_DIR).
RISCV_GCC = str(Path.home() / "toolchains" / "xpack-riscv-none-elf-gcc-15.2.0-1" / "bin" / "riscv-none-elf-gcc")

# The board facts we cannot probe (from the user / board documentation).
BOARDS = {
    "l4r5zi": {
        "name": "NUCLEO-L4R5ZI-P",
        "mcu": "STM32L4R5ZIT6P (Cortex-M4F)",
        "openocd": ["-f", "interface/stlink.cfg", "-f", "target/stm32l4x.cfg"],
        "dbgmcu_idcode_addr": "0xE0042000",
    },
    "l552zeq": {
        "name": "NUCLEO-L552ZE-Q",
        "mcu": "STM32L552ZET6Q (Cortex-M33F, TrustZone disabled)",
        "openocd": ["-f", "interface/stlink.cfg", "-f", "target/stm32l5x.cfg"],
        "dbgmcu_idcode_addr": "0xE0044000",
    },
    # the second NUCLEO-L552ZE-Q (2026-11-06): the same image and probe as l552zeq, a unit of it (registry unit_of)
    "l552zeq_b": {
        "name": "NUCLEO-L552ZE-Q (second unit)",
        "mcu": "STM32L552ZET6Q (Cortex-M33F, TrustZone disabled)",
        "openocd": ["-f", "interface/stlink.cfg", "-f", "target/stm32l5x.cfg"],
        "dbgmcu_idcode_addr": "0xE0044000",
        "unit_of": "l552zeq",
    },
    # Raspberry Pi Pico 2 through the Raspberry Pi Debug Probe (CMSIS-DAP) and Raspberry Pi's OpenOCD ($OPENOCD,
    # registry toolchains openocd_rpi; the system OpenOCD 0.12.0 has no RP2350 target). SYSINFO CHIP_ID at
    # 0x40000000 (RP2350 datasheet, SYSINFO). The same chip and probe for both cores.
    "pico2": {
        "name": "Raspberry Pi Pico 2 (Cortex-M33 core)",
        "mcu": "RP2350A (two Cortex-M33F and two Hazard3 RISC-V cores; core 0 used)",
        "openocd": ["-f", "interface/cmsis-dap.cfg", "-c", "adapter speed 5000", "-f", "target/rp2350.cfg"],
        "dbgmcu_idcode_addr": "0x40000000",
        "probe": "cmsis-dap",
    },
    "pico2_rv": {
        "name": "Raspberry Pi Pico 2 (Hazard3 RISC-V core)",
        "mcu": "RP2350A (two Cortex-M33F and two Hazard3 RISC-V cores; a Hazard3 core used)",
        "openocd": ["-f", "interface/cmsis-dap.cfg", "-c", "adapter speed 5000", "-f", "target/rp2350-riscv.cfg"],
        "dbgmcu_idcode_addr": "0x40000000",
        "probe": "cmsis-dap",
    },
    # nRF54L15 DK (2026-11-13, Phase 2 prepared without the board): the J-Link OB through Nordic's nrfutil
    # (capture.flash, flasher nrfutil:<family>); OpenOCD has no nRF54L target. No chip-id readout yet.
    "nrf54l15": {
        "name": "nRF54L15 DK",
        "mcu": "nRF54L15 (Cortex-M33F application core, bare-metal; FLPR not started)",
        "flasher": "nrfutil:nrf54l",
        "probe": "jlink",
    },
}

# Which Keccak (FIPS202) each harness build links: it decides much of the
# cost of PQClean-derived code (see LAB_NOTEBOOK 2026-10-18).
KECCAK = {
    "pqclean_c": "PQClean common/fips202.c: portable C KeccakF1600 (Van Keer 'simple', 2 rounds unrolled, "
                 "64-bit lanes), contexts malloc'd",
    "pqclean_m4keccak": "pqm4 mupq/common/fips202.c + common/keccakf1600.S (Armv7-M assembly, bit-interleaved)",
    "mlkem_native_c": "mlkem-native src/fips202/keccakf1600.c: portable C KeccakF1600 (same Van Keer 'simple' "
                      "permutation as PQClean), stack contexts, x4 API as 4 sequential permutations",
    "mldsa_native_c": "mldsa-native src/fips202/keccakf1600.c: portable C KeccakF1600 (same Van Keer 'simple' "
                      "permutation as PQClean), stack contexts, x4 API as 4 sequential permutations",
    "wolfssl_c": "wolfSSL wolfcrypt/src/sha3.c: wolfCrypt's portable C Keccak-f[1600] (BlockSha3); "
                 "Thumb-2 assembly (WOLFSSL_ARMASM_THUMB2) not enabled (E2 client, CRYPTO=generic)",
    "wolfssl_thumb2": "wolfSSL wolfcrypt/src/port/arm/thumb2-sha3-asm.S: Thumb-2 assembly Keccak-f[1600] "
                      "(BlockSha3; WOLFSSL_ARMASM + WOLFSSL_ARMASM_THUMB2; E2 client, CRYPTO=asm)",
    "wolfcrypt_asm": "wolfSSL wolfcrypt/src/port/arm/thumb2-sha3-asm.S: Thumb-2 assembly Keccak-f[1600] "
                     "(BlockSha3; WOLFSSL_ARMASM + WOLFSSL_ARMASM_THUMB2), the E2 client's CRYPTO=asm configuration",
    "wolfcrypt_generic": "wolfSSL wolfcrypt/src/sha3.c: wolfCrypt's portable C Keccak-f[1600] (BlockSha3), the "
                         "E2 client's CRYPTO=generic configuration",
    "libcrux": "libcrux libcrux_sha3 (generated C, generic_keccak keccakf1600, portable instance), the copy each "
               "extraction carries (ML-KEM: libcrux_sha3_portable.c; ML-DSA: libcrux_sha3_internal.h); -O3",
    "libcrux_os": "libcrux libcrux_sha3 (generated C, generic_keccak keccakf1600, portable instance), the copy each "
                  "extraction carries (ML-KEM: libcrux_sha3_portable.c; ML-DSA: libcrux_sha3_internal.h); -Os",
    "frodokem_fast_generic": "FrodoKEM reference implementation common/sha3/fips202.c: portable C KeccakF1600 "
                             "(public domain, after Van Keer's 'simple' and TweetFips202), stack state; SHAKE128 "
                             "generates A row by row (frodo_macrify.c, _FAST_GENERIC_)",
}
KECCAK.update(getattr(_optional("vendor"), "MANIFEST_KECCAK", {}))  # the vendor builds' (ruling 2(a), 2026-12-12)


def run(cmd: list[str], cwd: Path | None = None) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=cwd)
        return (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"unavailable: {e}"


def first_line(s: str) -> str:
    return s.splitlines()[0] if s else s


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git_commit(path: Path) -> dict[str, str | bool]:
    commit = run(["git", "-C", str(path), "rev-parse", "HEAD"])
    # Derived data and ledgers (data/processed, the data/*.csv ledgers) do not make the code dirty.
    dirty = run(["git", "-C", str(path), "status", "--porcelain", "--untracked-files=no", "--", ".",
                 ":(exclude)data/processed", ":(exclude)data/run_validity.csv", ":(exclude)data/archive_index.csv"])
    return {"commit": commit, "dirty": bool(dirty)}


def openocd_bin() -> str:
    """The OpenOCD in use: $OPENOCD (the Pico 2's, set by scripts/e1_harness.sh), else the one on PATH."""
    return os.environ.get("OPENOCD") or "openocd"


def probe_board(board: str, adapter_serial: str = "") -> dict[str, str]:
    """The probe's firmware and the chip id (ST-LINK and DBGMCU_IDCODE; or CMSIS-DAP and the RP2350's
    SYSINFO CHIP_ID), read through OpenOCD."""
    b = BOARDS[board]
    if "flasher" in b:  # nrfutil boards (nRF54L15): the probe readout is not implemented yet, and says so
        return {"probe": b["probe"], "probe_serial": adapter_serial or "unknown",
                "chip_id": "not read (no readout for this flasher yet)"}
    cfg = list(b["openocd"])
    if adapter_serial:
        cfg[2:2] = ["-c", f"adapter serial {adapter_serial}"]
    if b.get("probe") == "cmsis-dap":
        out = run([openocd_bin(), *cfg, "-c", "init",
                   "-c", f'echo "IDCODE [format 0x%08x [lindex [read_memory {b["dbgmcu_idcode_addr"]} 32 1] 0]]"',
                   "-c", "shutdown"])
        fw = re.search(r"CMSIS-DAP: FW Version = (\S+)", out)
        dp = re.search(r"Debugprobe firmware detected \(([^)]+)\)", out)
        vp = re.search(r"VID:PID=0x([0-9a-f]{4}):0x([0-9a-f]{4}), serial=(\S+)", out)
        idcode = re.search(r"IDCODE (0x[0-9a-f]{8})", out)
        res = {"probe": "cmsis-dap", "probe_firmware": fw.group(1) if fw else "unknown",
               "debugprobe_firmware": dp.group(1) if dp else "current or unknown",
               "probe_vid_pid": f"{vp.group(1)}:{vp.group(2)}" if vp else "unknown",
               "probe_serial": vp.group(3) if vp else "unknown",
               "chip_id": idcode.group(1) if idcode else "unknown"}
        if idcode:  # RP2350 SYSINFO CHIP_ID: REVISION [31:28], PART [27:12], MANUFACTURER [11:0]
            v = int(idcode.group(1), 16)
            res.update(manufacturer=f"0x{v & 0xFFF:03x}", part=f"0x{(v >> 12) & 0xFFFF:04x}", revision=str(v >> 28))
        return res
    out = run(["openocd", *cfg, "-c", "init",
               "-c", f'echo "IDCODE [format 0x%08x [lindex [read_memory {b["dbgmcu_idcode_addr"]} 32 1] 0]]"',
               "-c", "shutdown"])
    probe = re.search(r"STLINK (\S+) \(API v(\d)\) VID:PID ([0-9A-F:]+)", out)
    volts = re.search(r"Target voltage: ([0-9.]+)", out)
    idcode = re.search(r"IDCODE (0x[0-9a-f]{8})", out)
    res = {
        "stlink_firmware": probe.group(1) if probe else "unknown",
        "stlink_vid_pid": probe.group(3) if probe else "unknown",
        "target_voltage_v": volts.group(1) if volts else "unknown",
        "dbgmcu_idcode": idcode.group(1) if idcode else "unknown",
    }
    if idcode:
        v = int(idcode.group(1), 16)
        res["dev_id"] = f"0x{v & 0xFFF:03x}"
        res["rev_id"] = f"0x{v >> 16:04x}"
    return res


def clock_check(path: Path | None) -> dict[str, object]:
    """measured_hz and its source, from an orchestrator.clockcheck result."""
    if path is None:
        return {}
    res = json.loads(path.read_text())
    out = {"measured_hz": round(res["measured_hz"]), "measured_deviation": res["deviation"],
           "clock_check": {"path": str(path), "sha256": sha256(path)}}
    if "attempts" in res:  # checks before stage 10b made one attempt and had no limit
        out["clock_check"].update(accepted=res["accepted"], max_residual_limit_s=res["max_residual_limit_s"],
                                  attempts=[{k: a[k] for k in ("attempt", "measured_hz", "max_residual_s",
                                                               "span_s", "accepted")} for a in res["attempts"]])
    return out


ENERGY_KEYS = ("idle_ma", "idle_sd_ma", "idle_window_samples", "idle_note", "v_supply", "vdd_mv", "sample_hz",
               "off_ms", "trigger_edges", "trigger_pulses", "samples", "lost_samples", "lost_samples_in_pulses",
               "join", "aborted", "ppk2_port", "ppk2_raw_sha256", "decoder")


def energy(path: Path | None) -> dict[str, object]:
    """The PPK2 capture's summary (orchestrator.energy's ppk2.json), with
    idle_ma, the board's idle current before the first operation."""
    if path is None:
        return {}
    res = json.loads(path.read_text())
    out = {k: res[k] for k in ENERGY_KEYS if k in res}
    out["ppk2_hw"] = res.get("modifiers", {}).get("HW")
    out["ppk2_json"] = {"path": str(path), "sha256": sha256(path)}
    return out


# SRAM regions of each board's contiguous RAM block (reference manuals; firmware/<board>/<board>.ld).
SRAM_REGIONS = {
    "l552zeq": (("sram1", 0x20000000, 0x20030000), ("sram2", 0x20030000, 0x20040000)),
    "l4r5zi": (("sram1", 0x20000000, 0x20030000), ("sram2", 0x20030000, 0x20040000),
               ("sram3", 0x20040000, 0x200A0000)),
    # RP2350 Datasheet §2.2.3: two 256 kB regions, each word-striped over four 64 kB banks, and two 4 kB banks
    "pico2": (("sram0_3", 0x20000000, 0x20040000), ("sram4_7", 0x20040000, 0x20080000),
              ("sram8", 0x20080000, 0x20081000), ("sram9", 0x20081000, 0x20082000)),
    # nRF54L15 application core (nrf54l15_xxaa_application_memory.h, NCS v3.3.5): two 128 KiB regions (2026-11-12)
    "nrf54l15": (("ram", 0x20000000, 0x20020000), ("ram2", 0x20020000, 0x20040000)),
}
SRAM_REGIONS["pico2_rv"] = SRAM_REGIONS["pico2"]  # the same chip, the Hazard3 core (2026-11-05)
SRAM_REGIONS["l552zeq_b"] = SRAM_REGIONS["l552zeq"]  # the second L552 (2026-11-06)
ARM_NM = str(Path(ARM_GCC).with_name("arm-none-eabi-nm"))
RISCV_NM = str(Path(RISCV_GCC).with_name("riscv-none-elf-nm"))


def nm_for(board: str) -> str:
    """The nm that reads the board's ELF (the Hazard3 image is a RISC-V ELF)."""
    return RISCV_NM if board == "pico2_rv" else ARM_NM


def regions_of(board: str, lo: int, hi: int) -> list[str]:
    """The SRAM regions [lo, hi) overlaps."""
    return [name for name, a, b in SRAM_REGIONS.get(board, ()) if lo < b and hi > a]


def stack_region(board: str, image: Path) -> dict[str, object] | None:
    """Where the image's stack reserve lies (stage 15): [_estack - _min_stack, _estack) and the SRAM
    region(s) it covers, read from the ELF's own symbols; also .data/.bss ([_sdata, _ebss)). "region" is
    the one region the reserve lies in, or "mixed" when it spans several (every L552 image before the
    policy). None for an image without those symbols (not a harness board ELF)."""
    if board not in SRAM_REGIONS or image.suffix != ".elf":
        return None
    try:
        out = subprocess.run([nm_for(board), str(image)], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    sym = {f[2]: int(f[0], 16) for f in (l.split() for l in out.splitlines()) if len(f) == 3}
    if not {"_estack", "_min_stack", "_sdata", "_ebss"} <= sym.keys():
        return None
    top, size = sym["_estack"], sym["_min_stack"]
    regs = regions_of(board, top - size, top)
    out = {"region": regs[0] if len(regs) == 1 else "mixed", "regions": regs,
           "stack_reserve": [f"0x{top - size:08x}", f"0x{top:08x}"],
           "data_bss": [f"0x{sym['_sdata']:08x}", f"0x{sym['_ebss']:08x}"],
           "data_bss_regions": regions_of(board, sym["_sdata"], max(sym["_ebss"], sym["_sdata"] + 1))}
    if {"_stext", "_etext"} <= sym.keys() and sym["_stext"] >= 0x20000000:  # code run from SRAM (Pico 2, 2026-11-05)
        out["code"] = [f"0x{sym['_stext']:08x}", f"0x{sym['_etext']:08x}"]
        out["code_regions"] = regions_of(board, sym["_stext"], max(sym["_etext"], sym["_stext"] + 1))
    return out


def objcopy_for(board: str) -> str:
    """The objcopy of the board's toolchain (the Hazard3 build's for pico2_rv)."""
    if board == "pico2_rv":
        return str(Path(RISCV_GCC).with_name("riscv-none-elf-objcopy"))
    return str(Path(ARM_GCC).with_name("arm-none-eabi-objcopy"))


def loadable_sha256(board: str, image: Path) -> str:
    """SHA-256 of the image's loadable bytes (objcopy -O binary): the identity that a rebuild elsewhere, or one whose
    debug sections differ, must reproduce (ARCHITECTURE.md, reproducibility; the decision of 2026-12-02, item 1).
    "unknown: <why>" if it cannot be computed."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "load.bin"
        r = subprocess.run([objcopy_for(board), "-O", "binary", str(image), str(out)], capture_output=True, text=True)
        if r.returncode or not out.exists():
            return f"unknown: objcopy exit {r.returncode}: {(r.stderr or '').strip()[:120]}"
        return sha256(out)


def board_serial(board: str, adapter_serial: str = "") -> dict[str, str]:
    """The unit's serial and what it is the serial of: the ST-LINK on the NUCLEO board (part of the board), or the
    Debug Probe wired to the Pico 2 (a probe, not the chip). From --adapter-serial, else the registry's usb entry."""
    from orchestrator.registry import load as load_registry
    b = load_registry().boards.get(board, {})
    usb = b.get("usb") or {}
    for key, what in (("stlink", "ST-LINK on the board"), ("probe", "the debug probe wired to it, not the chip"),
                      ("jlink", "the J-Link on the board")):
        if key in usb:
            return {"serial": adapter_serial or usb[key].get("serial") or "unknown", "serial_of": what}
    return {"serial": adapter_serial or "unknown", "serial_of": "unknown"}


def ambient() -> dict[str, object] | None:
    """The bench's ambient temperature from the runner (AMBIENT_C, AMBIENT_SOURCE), when it was given."""
    v = os.environ.get("AMBIENT_C")
    if not v:
        return None
    try:
        c: object = float(v)
    except ValueError:
        c = v
    return {"c": c, "source": os.environ.get("AMBIENT_SOURCE") or "typed"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--board", required=True, choices=sorted(BOARDS))
    ap.add_argument("--clock-hz", type=int, required=True)
    ap.add_argument("--clock-note", default="")
    ap.add_argument("--image", type=Path, action="append", default=[], help="flashed image(s)")
    ap.add_argument("--lib", action="append", default=[], metavar="NAME=PATH",
                    help="library checkout whose commit to record (repeatable)")
    ap.add_argument("--vendor", action="append", default=[], metavar="NAME=IMPL:ALG",
                    help="vendor binary linked (registry vendor_bin): checked against its hash list, recorded "
                         "with version, hashes and options (repeatable)")
    ap.add_argument("--vendor-source", action="append", default=[], metavar="NAME",
                    help="vendor source compiled into the image (registry boards.yaml <board>.vendor_source): "
                    "re-hashed and recorded with its Kconfig as the manifest's vendor_source")
    ap.add_argument("--vendor-membuf-bytes", type=int, default=0, help="the vendor work buffer the image declares")
    ap.add_argument("--crypto", default="", help="E2: the client's CRYPTO= (asm | generic); orchestrator/release.py "
                    "strips the image of a crypto whose registry impl names a vendor binary")
    ap.add_argument("--flags", default="", help="compiler flags of the measured code")
    ap.add_argument("--command", action="append", default=[], help="command(s) that produced the data")
    ap.add_argument("--seed", default="", help="RNG seed, or a note why there is none")
    ap.add_argument("--iterations", default="")
    ap.add_argument("--note", action="append", default=[])
    ap.add_argument("--clock-check", type=Path, help="clockcheck.json of this session (measured clock)")
    ap.add_argument("--impl", action="append", default=[], metavar="LIB_IMPL",
                    help="harness build label(s), e.g. pqclean_c; records its Keccak (repeatable)")
    ap.add_argument("--adapter-serial", default="", help="ST-LINK serial, when several are attached")
    ap.add_argument("--algs", default="", help="algorithms the image runs (Makefile ALGS), space-separated")
    ap.add_argument("--energy", type=Path, help="ppk2.json of an orchestrator.energy capture (idle_ma, edges, ...)")
    ap.add_argument("--unsupported", action="append", default=[], metavar="ALG=REASON",
                    help="an algorithm this board cannot run, and why (nothing is shrunk to make it fit)")
    ap.add_argument("--archive-sha256", default="",
                    help="SHA-256 of the run's archive of git-ignored files (scripts/archive_raw.sh)")
    ap.add_argument("--archive-location", action="append", default=[],
                    help="a verified copy of that archive (repeat); 'pending' when none was writable yet ('staging', build/archive, before 2026-11-01)")
    ap.add_argument("--campaign-json", help="campaign, run_id, segment, ... of a run made by orchestrator/run.py (JSON)")
    ap.add_argument("--build-id", default="",
                    help="the image's build id (firmware/harness Makefile build_id.h; its first line #start,<id>)")
    ap.add_argument("--valid", choices=["true", "false"], help="whether the run's data may be summarised")
    ap.add_argument("--ground", help="E2: the ground platform (registry grounds.yaml) that ran the emulator and server")
    ap.add_argument("--ground-json", type=Path,
                    help="E2 on a remote ground: orchestrator.ground_check's snapshot (before and after the run)")
    ap.add_argument("--valid-reason", default="", help="why not (or a note why it is)")
    args = ap.parse_args(argv)
    if (args.vendor or args.vendor_source) and vendor is None:
        ap.error(f"--vendor / --vendor-source: vendor integration {NOT_IN_RELEASE}")

    run_dir: Path = args.run_dir
    files = sorted(p for p in run_dir.rglob("*") if p.is_file() and p.name != "manifest.json")
    manifest = {
        "manifest_version": 1,
        "written": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "board": {**{k: v for k, v in BOARDS[args.board].items() if k in ("name", "mcu", "unit_of")},
                  "id": args.board, **probe_board(args.board, args.adapter_serial),
                  **{f"board_{k}": v for k, v in board_serial(args.board, args.adapter_serial).items()}},
        "clock": {"sysclk_hz": args.clock_hz, "note": args.clock_note, **clock_check(args.clock_check)},
        "keccak": {k: KECCAK[k] for k in args.impl},
        "toolchain": {
            "arm-none-eabi-gcc": first_line(run([ARM_GCC, "--version"])),
            "openocd": first_line(run([openocd_bin(), "--version"])),
            **({"riscv-none-elf-gcc": first_line(run([RISCV_GCC, "--version"]))} if args.board == "pico2_rv" else {}),
            "python": sys.version.split()[0],
            "pyserial": run([sys.executable, "-c", "import serial; print(serial.__version__)"]),
            **({"ppk2-api": run([sys.executable, "-c", "import importlib.metadata as m; print(m.version('ppk2-api'))"])}
               if args.energy else {}),
            "host": f"{platform.system()} {platform.release()}",
        },
        "repo": {"path": str(ROOT), **git_commit(ROOT)},
        "libs": {**{name: {"path": path, **git_commit(ROOT / path)}
                    for name, path in (s.split("=", 1) for s in args.lib)},
                 **{name: vendor.record(name, *spec.split(":", 1), args.board, args.vendor_membuf_bytes)
                    for name, spec in (s.split("=", 1) for s in args.vendor)}},
        "flags": args.flags,
        "seed": args.seed,
        "iterations": args.iterations,
        "commands": args.command,
        "images": {str(p): sha256(p) for p in args.image},
        "images_loadable": {str(p): loadable_sha256(args.board, p) for p in args.image},
        "files": {str(p.relative_to(run_dir)): sha256(p) for p in files},
        "notes": args.note,
    }
    if args.vendor_source:
        manifest["vendor_source"] = {n: vendor.record_source(args.board, n) for n in args.vendor_source}
    if args.crypto:
        manifest["crypto"] = args.crypto
    if args.campaign_json:
        manifest["campaign"] = json.loads(args.campaign_json)
    if args.build_id:
        manifest["build_id"] = args.build_id
    amb = ambient()
    if amb is not None:
        manifest["ambient"] = amb
    ser = run_dir / "serial.csv"
    if ser.exists():  # schema 5+: rows refused by their CRC, recorded with the run (rows.py)
        from orchestrator import rows as rows_check
        lines = ser.read_bytes().decode("utf-8", errors="replace").splitlines()
        manifest["rows_checked"] = sum(1 for l in lines if rows_check.is_row(l) and l.split(",", 1)[0].isdigit()
                                       and int(l.split(",", 1)[0]) >= rows_check.CRC_SCHEMA)
        manifest["rows_refused"] = rows_check.check_lines(lines)[1]
    if args.valid is not None:
        manifest["valid"] = args.valid == "true"
        manifest["valid_reason"] = args.valid_reason
    if args.ground_json:
        manifest["ground"] = json.loads(args.ground_json.read_text())
    elif args.ground:
        manifest["ground"] = {"id": args.ground}
    if args.archive_sha256:
        manifest["archive_sha256"] = args.archive_sha256
        manifest["archive_location"] = args.archive_location
    if args.energy:
        manifest["energy"] = energy(args.energy)
    if args.algs:
        manifest["algs"] = args.algs.split()
    if args.unsupported:
        manifest["unsupported"] = dict(u.split("=", 1) for u in args.unsupported)
    regions = [r for r in (stack_region(args.board, ROOT / i if not i.is_absolute() else i) for i in args.image) if r]
    if regions:
        manifest["stack_region"] = regions[0]
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"manifest: {run_dir / 'manifest.json'} ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
