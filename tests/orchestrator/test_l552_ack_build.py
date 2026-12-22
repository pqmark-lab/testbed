"""The L552's receive path for R1's acknowledged block transport (the project's ruling (A), 2026-12-02: the L552 streams go
through the acknowledged transport over the ST-LINK VCP): an RNG_ACK=1 image links bench_platform_read and turns on the
UART's FIFO mode; an image without RNG_ACK has neither, so every earlier L552 image is unchanged."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NM = shutil.which("arm-none-eabi-nm")
pytestmark = pytest.mark.skipif(NM is None, reason="allowed-skip: no arm-none-eabi toolchain on PATH")
ARGS = ("BOARD=l552zeq", "LIB=mlkem_native", "UART=vcp", "RNG=1", "TRNG_CONFIG=C", "RNG_STREAM_BYTES=1000000",
        "BAUD=57600")


def _make(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["make", "-s", "-C", str(ROOT / "firmware/harness"), *args], capture_output=True, text=True)


@pytest.mark.parametrize("uart", ["vcp", "ftdi"])
def test_the_ack_image_has_a_receive_path_and_other_images_do_not(uart):
    args = tuple(a if not a.startswith("UART=") else f"UART={uart}" for a in ARGS)
    for extra, want in ((("RNG_ACK=1",), True), ((), False)):
        r = _make(*args, *extra, "board")
        assert r.returncode == 0, r.stderr
        elf = Path(_make(*args, *extra, "elf-path").stdout.strip())
        assert elf.parent.name.endswith("-ack") == want
        syms = subprocess.run([NM, str(elf)], capture_output=True, text=True, check=True).stdout
        assert (" T bench_platform_read\n" in syms) == want


def test_the_receive_path_reads_the_fifo_and_clears_the_error_flags():
    src = (ROOT / "firmware/l552zeq/platform.c").read_text()
    body = src[src.index("size_t bench_platform_read("):]
    body = body[:body.index("\n}\n")]
    assert "UART_ISR_RXFNE" in body and "UART_RDR" in body and "UART_ICR = UART_ISR_ERR" in body
    # FIFOEN is written while UE is 0, before TE/RE/UE (RM0438: FIFOEN is writable only when the UART is disabled), and
    # only in an acknowledged-transport image (a review of 2026-12-07; the bytes: test_l552_unchanged.py)
    guarded = "#if defined(BENCH_RNG_ACK) && BENCH_RNG_ACK\n    UART_CR1 = UART_CR1_FIFOEN;"
    assert src.count(guarded) == 2 and src.count("UART_CR1 = UART_CR1_FIFOEN;") == 2
