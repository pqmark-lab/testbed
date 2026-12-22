"""Flash a firmware image with OpenOCD and record the board's serial output.

The serial port is opened *before* flashing, so nothing printed right after
reset is lost. Bytes are written to the output file exactly as received
(raw log for data/raw/); a decoded copy is never produced here.

    python -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l4x.cfg \\
        --image build/harness/l4r5zi-pqclean/harness_l4r5zi.elf \\
        --tty /dev/ttyACM0 --baud 115200 --until '#end,' --timeout 600 --out run.log

Exit status: 0 if the terminator was seen, 2 on timeout, 3 if flashing failed,
4 if the serial port disappeared mid-run (nothing is written).
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import BinaryIO

import serial


# Boards OpenOCD cannot program (the nRF54L15 DK, 2026-11-13: the system OpenOCD 0.12.0 has no nRF54L target) name
# Nordic's nrfutil as their only "--cfg": nrfutil:<family> (manifest.BOARDS flasher), so every caller of flash()
# (capture, clockcheck, energy, scripts/e1_harness.sh) passes it unchanged.
NRFUTIL_PREFIX = "nrfutil:"
# Every option set explicitly (nrfutil device program, "Programming options"): erase the core's internal memory and
# UICR first (ERASE_ALL, the default), read back and verify (the default is VERIFY_NONE), and reset to start the image
# (the default is RESET_NONE: no reset after programming).
NRFUTIL_OPTIONS = "chip_erase_mode=ERASE_ALL,verify=VERIFY_READ,reset=RESET_SYSTEM"


def nrfutil_command(family: str, hex_image: Path, serial: str = "") -> list[str]:
    """nrfutil device program over the board's J-Link OB ($NRFUTIL, else nrfutil on PATH)."""
    cmd = [os.environ.get("NRFUTIL") or "nrfutil", "device", "program", "--firmware", str(hex_image),
           "--family", family, "--traits", "jlink", "--options", NRFUTIL_OPTIONS]
    if serial:
        cmd += ["--serial-number", serial]
    return cmd


def flash_nrfutil(family: str, image: Path, serial: str = "") -> subprocess.CompletedProcess[str]:
    """nrfutil programs Intel HEX: the .hex the harness build writes beside the ELF (objcopy, the same link). Refused
    (returncode 98, nrfutil not called) when that file is missing or older than the ELF, so the image programmed is the
    one whose ELF the run directory keeps and hashes."""
    hex_image = image.with_suffix(".hex") if image.suffix == ".elf" else image
    if hex_image.suffix != ".hex" or not hex_image.is_file():
        return subprocess.CompletedProcess(["nrfutil"], 98, "", f"capture.flash: no Intel HEX beside {image}\n")
    if image != hex_image and hex_image.stat().st_mtime < image.stat().st_mtime:
        return subprocess.CompletedProcess(["nrfutil"], 98, "", f"capture.flash: {hex_image} is older than {image}\n")
    return subprocess.run(nrfutil_command(family, hex_image, serial), capture_output=True, text=True, timeout=120)


def flash(cfgs: list[str], image: Path, search_dir: Path | None,
          adapter_serial: str = "") -> subprocess.CompletedProcess[str]:
    """Program `image`. With `adapter_serial`, OpenOCD picks that adapter (an ST-LINK, or the Pico 2's
    Debug Probe) when several are attached; it goes right after the first (interface) cfg. The OpenOCD binary is
    $OPENOCD when set (the Pico 2: Raspberry Pi's build, registry toolchains openocd_rpi, with $OPENOCD_SCRIPTS
    its scripts; scripts/e1_harness.sh sets both), else `openocd` on PATH.
    Refused, without calling OpenOCD, when the image was not built at this checkout's commit
    (orchestrator/provenance.py): the result then has returncode 97 and the reason in stderr."""
    from orchestrator import provenance
    why = provenance.check(Path(image))
    if why:
        return subprocess.CompletedProcess(["provenance"], 97, "", f"provenance: refused to flash: {why}\n")
    if cfgs and cfgs[0].startswith(NRFUTIL_PREFIX):
        return flash_nrfutil(cfgs[0][len(NRFUTIL_PREFIX):], Path(image), adapter_serial)
    def attempt(cfg_list: list[str]) -> subprocess.CompletedProcess[str]:
        cmd = [os.environ.get("OPENOCD") or "openocd"]
        if search_dir is not None:
            cmd += ["-s", str(search_dir)]
        for i, cfg in enumerate(cfg_list):
            cmd += ["-f", cfg]
            if i == 0 and adapter_serial:
                cmd += ["-c", f"adapter serial {adapter_serial}"]
        cmd += ["-c", f"program {image} verify reset exit"]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    result = attempt(cfgs)
    # RP2350 (2026-11-05): OpenOCD programs the flash through the cores of the architecture the chip is running, i.e.
    # the previous image's (the boot ROM picks Arm or RISC-V from the image's IMAGE_DEF at reset); the other
    # architecture's cores are "unavailable" and programming fails. Retry once with the other target config; both
    # attempts' output stays in the result.
    other = {"target/rp2350.cfg": "target/rp2350-riscv.cfg", "target/rp2350-riscv.cfg": "target/rp2350.cfg"}
    swap = [c for c in cfgs if c in other]
    if result.returncode != 0 and swap and ("unavailable" in result.stderr + result.stdout
                                             or "Examination failed" in result.stderr + result.stdout):
        retry = attempt([other.get(c, c) for c in cfgs])
        note = (f"capture.flash: {swap[0]} failed (the chip runs the other architecture); retried with "
                f"{other[swap[0]]}\n")
        result = subprocess.CompletedProcess(retry.args, retry.returncode, result.stdout + note + retry.stdout,
                                             result.stderr + note + retry.stderr)
    return result


OFF_DRAIN_S = 0.1  # after the recorder's power_off.json: bytes of the first boot still in flight


def reset_only(cfgs: list[str], image: Path, search_dir: Path | None,
               adapter_serial: str = "") -> subprocess.CompletedProcess[str]:
    """Reset the board and let it run, without programming (R1's reset group, 2026-11-18: the image is programmed once
    by flash(), then booted N times). The same provenance check as flash() for `image`, the image the board runs
    (refused with returncode 97); boards programmed by nrfutil are refused (returncode 96: not wired yet)."""
    from orchestrator import provenance
    why = provenance.check(Path(image))
    if why:
        return subprocess.CompletedProcess(["provenance"], 97, "", f"provenance: refused to reset: {why}\n")
    if cfgs and cfgs[0].startswith(NRFUTIL_PREFIX):
        return subprocess.CompletedProcess(["nrfutil"], 96, "", "capture.reset_only: not wired for nrfutil boards\n")
    cmd = [os.environ.get("OPENOCD") or "openocd"]
    if search_dir is not None:
        cmd += ["-s", str(search_dir)]
    for i, cfg in enumerate(cfgs):
        cmd += ["-f", cfg]
        if i == 0 and adapter_serial:
            cmd += ["-c", f"adapter serial {adapter_serial}"]
    cmd += ["-c", "init", "-c", "reset run", "-c", "shutdown"]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60)


def power_cycle(port, pid: int, power_mark: Path, timeout: float = 10.0) -> str | None:
    """Have the energy recorder (pid) power-cycle the MCU; None when it is back on, else what went wrong.

    The first boot's bytes are dropped while the MCU is off (the recorder's power_off.json, written as it switches
    VOUT off; then OFF_DRAIN_S for bytes still in flight, well inside its 500 ms off time). Nothing after power-on
    is dropped: clearing the buffer once power_on.json appeared lost the start of the banner in 7 of 13 E3 runs
    (2026-11-02), and with it the run's crypto and VREFINT supply."""
    off_mark = power_mark.with_name("power_off.json")
    os.kill(pid, signal.SIGUSR1)
    deadline = time.monotonic() + timeout
    while not off_mark.exists() and time.monotonic() < deadline:
        time.sleep(0.005)
    if not off_mark.exists():
        return f"the energy recorder did not switch the MCU off in {timeout:g} s"
    time.sleep(OFF_DRAIN_S)
    port.reset_input_buffer()  # the first boot's bytes, with the MCU off
    while not power_mark.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    if not power_mark.exists():
        return f"the energy recorder did not power the MCU on in {timeout:g} s"
    return None


def capture(port: serial.Serial, until: bytes, timeout: float, after: bytes = b"",
            live: BinaryIO | None = None, acker=None) -> tuple[bytes, bool]:
    """Read until `until` appears after the first occurrence of `after` (if given).
    With `live`, each chunk is also written there and flushed (for a process
    that follows the run, e.g. orchestrator.e2_servers). With `acker`
    (orchestrator.rng_ack.Acker), its acknowledgements for each chunk are
    written back to the board at once (R1's acknowledged block transport)."""
    buf = bytearray()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        chunk = port.read(4096)
        if chunk:
            if acker is not None:
                acks = acker.feed(chunk)
                if acks:
                    port.write(acks)
                    port.flush()
            buf += chunk
            if live is not None:
                live.write(chunk)
                live.flush()
            start = buf.find(after) + len(after) if after else 0
            if after and buf.find(after) < 0:
                continue
            if buf.find(until, start) >= 0:
                return bytes(buf), True
    return bytes(buf), False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cfg", required=True, action="append",
                    help="OpenOCD config file (passed to -f); repeat for several")
    ap.add_argument("--search-dir", type=Path, help="OpenOCD -s search directory for --cfg")
    ap.add_argument("--image", type=Path, required=True, help="image to program (.hex or .elf)")
    ap.add_argument("--tty", default="/dev/ttyACM0")
    ap.add_argument("--baud", type=int, default=38400)
    ap.add_argument("--until", default="#", help="terminator to stop at (default '#', pqm4)")
    ap.add_argument("--after", default="", help="only look for the terminator after this marker")
    ap.add_argument("--timeout", type=float, default=600.0, help="seconds to wait after flashing")
    ap.add_argument("--out", type=Path, required=True, help="raw output file")
    ap.add_argument("--flash-log", type=Path, help="where to store OpenOCD's output")
    ap.add_argument("--adapter-serial", default="", help="ST-LINK serial number, when several are attached")
    ap.add_argument("--live", type=Path, help="also append the bytes to this file as they arrive (flushed)")
    ap.add_argument("--power-cycle-pid", type=int,
                    help="after flashing, SIGUSR1 this `orchestrator.energy record` process (it power-cycles the "
                         "MCU) and wait for its --power-mark; bytes from before the power-on are discarded")
    ap.add_argument("--power-mark", type=Path, help="the recorder's power_on.json (with --power-cycle-pid)")
    ap.add_argument("--ack", action="store_true",
                    help="R1's acknowledged block transport: acknowledge the image's #trng_b frames as they arrive "
                         "(orchestrator/rng_ack.py); the host's log goes to --ack-log")
    ap.add_argument("--ack-drop-every", type=int, default=0,
                    help="with --ack, a qualification test hook: withhold the first acknowledgement of every Nth block "
                         "so the board must resend it (refused by the runner outside r1_qual_* files)")
    ap.add_argument("--ack-log", type=Path, help="with --ack: where to write the host's transport log (JSON)")
    ap.add_argument("--no-program", action="store_true",
                    help="reset the board and capture without programming it (the image already on it is --image)")
    args = ap.parse_args(argv)

    acker = None
    if args.ack:
        from orchestrator.optional import NOT_IN_RELEASE, optional
        rng_ack = optional("rng_ack")
        if rng_ack is None:
            ap.error(f"--ack: R1's acknowledged transport {NOT_IN_RELEASE}")
        acker = rng_ack.Acker(drop_every=max(0, args.ack_drop_every))
    # with --ack, a short read timeout: an acknowledgement waits for no more than the next read (the image's timeout
    # is 3 frame times plus 50 ms)
    with serial.Serial(args.tty, args.baud, timeout=0.01 if args.ack else 0.2) as port:
        port.reset_input_buffer()
        result = (reset_only if args.no_program else flash)(args.cfg, args.image, args.search_dir, args.adapter_serial)
        if args.flash_log is not None:
            args.flash_log.write_text(result.stdout + result.stderr)
        if result.returncode != 0:
            sys.stderr.write(result.stdout + result.stderr)
            return 3
        if args.power_cycle_pid:
            err = power_cycle(port, args.power_cycle_pid, args.power_mark)
            if err:
                sys.stderr.write(f"capture: {err}\n")
                return 3
        try:
            live = args.live.open("ab") if args.live is not None else None
            try:
                data, ok = capture(port, args.until.encode(), args.timeout, args.after.encode(), live, acker)
            finally:
                if live is not None:
                    live.close()
        except serial.SerialException as e:
            # The port vanished (e.g. the usbipd attachment dropped). Nothing
            # more can be read; nothing received is kept either, because a
            # partial capture is not a run.
            sys.stderr.write(f"capture: serial port lost: {e}\n")
            return 4
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    if acker is not None and args.ack_log is not None:
        import json
        args.ack_log.write_text(json.dumps(acker.log(), indent=1) + "\n")
    print(f"capture: {len(data)} bytes -> {args.out} ({'complete' if ok else 'TIMEOUT'})")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
