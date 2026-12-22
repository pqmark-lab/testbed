"""E1 of a review of 2026-12-07 (the decision of 2026-12-07 01:30 ET): the L552's receive path changes only RNG_ACK=1
images. platform.c is the only translation unit 581d0c45 touched; this compiles it from HEAD and from 581d0c45^ with the
same compiler command (taken from `make -n`) and compares the objects' loadable sections (.text, .rodata, .data), for
non-acknowledged images on both UARTs and a clock-check image; an acknowledged image's platform.c object is compared with
the one at 581d0c45, the commit its qualification runs used. A symbol's absence is not a test of "unchanged"."""

import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from tests import needs

ROOT = Path(__file__).resolve().parents[2]
GCC = shutil.which("arm-none-eabi-gcc")
OBJCOPY = shutil.which("arm-none-eabi-objcopy")
OBJDUMP = shutil.which("arm-none-eabi-objdump")
pytestmark = pytest.mark.skipif(GCC is None or OBJCOPY is None or OBJDUMP is None or not (ROOT / ".git").exists(),
                                reason="allowed-skip: no arm-none-eabi toolchain or no git checkout")
PARENT, QUALIFIED = "581d0c45^", "581d0c45"
BASE = ("BOARD=l552zeq", "LIB=mlkem_native")
CONFIGS = {  # name: (make arguments, the commit HEAD's object must equal)
    "vcp": (BASE + ("UART=vcp",), PARENT),
    "ftdi": (BASE + ("UART=ftdi",), PARENT),
    "rng-vcp": (BASE + ("UART=vcp", "RNG=1", "TRNG_CONFIG=C", "RNG_STREAM_BYTES=1000000", "BAUD=57600"), PARENT),
    "clock-check": (("BOARD=l552zeq", "LIB=pqclean", "UART=vcp", "CLOCK_CHECK=1"), PARENT),
    "ack-vcp": (BASE + ("UART=vcp", "RNG=1", "RNG_ACK=1", "TRNG_CONFIG=B", "RNG_STREAM_BYTES=1000000", "BAUD=57600"),
                QUALIFIED),
}


def _compile_cmd(args: tuple[str, ...]) -> list[str]:
    """The compiler command make uses for firmware/l552zeq/platform.c in this configuration (the configuration is built
    first, for its generated headers)."""
    subprocess.run(["make", "-s", "-C", str(ROOT / "firmware/harness"), *args, "board"], capture_output=True, check=True)
    out = subprocess.run(["make", "-n", "-B", "-C", str(ROOT / "firmware/harness"), *args, "board"],
                         capture_output=True, text=True).stdout
    line = next(l for l in out.splitlines() if "l552zeq/platform.c" in l and " -c " in l)
    return shlex.split(line.strip())


def _sections(cmd: list[str], src: Path, tmp: Path, tag: str) -> dict[str, bytes]:
    """{section name: bytes} of every loadable section (.text*, .rodata*, .data*) of platform.c's object, each dumped
    on its own (an object's sections all sit at address 0, so one binary image of them would overlap)."""
    cmd = list(cmd)
    i = next(k for k, a in enumerate(cmd) if a.endswith("l552zeq/platform.c"))
    o = cmd.index("-o")
    obj = tmp / f"{tag}.o"
    cmd[i], cmd[o + 1] = str(src), str(obj)
    cmd = [a for a in cmd if not a.startswith("-MF") and a not in ("-MMD", "-MP", "-MD")]
    subprocess.run(cmd, check=True, cwd=ROOT / "firmware/harness")
    hdr = subprocess.run([OBJDUMP, "-h", str(obj)], capture_output=True, text=True, check=True).stdout
    names = [m.group(1) for m in re.finditer(r"^\s*\d+\s+(\.(?:text|rodata|data)\S*)\s", hdr, re.M)]
    out = {}
    for n in names:
        f = tmp / f"{tag}{n}.bin"
        subprocess.run([OBJCOPY, "--dump-section", f"{n}={f}", str(obj), str(tmp / f"{tag}.junk")], check=True)
        out[n] = f.read_bytes()
    return out


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_the_receive_path_leaves_every_other_l552_object_as_it_was(name, tmp_path):
    args, ref = CONFIGS[name]
    needs.history(ref)
    cmd = _compile_cmd(args)
    old = tmp_path / "platform.c"
    old.write_text(subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:firmware/l552zeq/platform.c"],
                                  capture_output=True, text=True, check=True).stdout)
    head = _sections(cmd, ROOT / "firmware/l552zeq/platform.c", tmp_path, "head")
    then = _sections(cmd, old, tmp_path, "ref")
    assert ".text.bench_platform_init" in head and head.keys() == then.keys(), (name, sorted(head), sorted(then))
    differ = sorted(k for k in head if head[k] != then[k])
    assert not differ, f"{name}: platform.c's sections differ from {ref}: {differ}"
