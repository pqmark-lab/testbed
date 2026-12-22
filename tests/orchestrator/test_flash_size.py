"""orchestrator.flash_size and orchestrator.clockcheck.fit."""

from __future__ import annotations

from orchestrator import clockcheck, flash_size

B = "/b/build/harness/l552zeq-pqclean"
MAP = f"""Discarded input sections

 .text.unused   0x00000000       0x40 {B}/libs/PQClean/crypto_kem/ml-kem-768/clean/poly.c.o

Linker script and memory map

.text           0x08000000     0x2000
 .text.main     0x08000100       0x20 {B}/harness/main_board.o
 .text.PQCLEAN_MLKEM768_CLEAN_poly_ntt
                0x08000200      0x100 {B}/libs/PQClean/crypto_kem/ml-kem-768/clean/poly.c.o
 .rodata.zetas  0x08000300       0x80 {B}/libs/PQClean/crypto_kem/ml-kem-768/clean/ntt.c.o
 .text.sign     0x08000400      0x200 {B}/libs/PQClean/crypto_sign/ml-dsa-65/clean/sign.c.o
 .text.KeccakF1600_StatePermute
                0x08000600      0x400 {B}/libs/PQClean/common/fips202.c.o
 *fill*         0x08000a00        0x4 
.data           0x20000000       0x10 load address 0x08002000
 .data.x        0x20000000       0x10 {B}/libs/PQClean/crypto_sign/ml-dsa-65/clean/sign.c.o
.bss            0x20000010      0x100
 .bss.big       0x20000010      0x100 {B}/libs/PQClean/crypto_sign/ml-dsa-65/clean/sign.c.o
"""

UNITY = """Linker script and memory map

.text           0x08000000     0x2000
 .text.mlk_keccakf1600_permute
                0x08000000      0x300 /b/build/harness/x/libs/mlkem-native/mlkem/mlkem_native.c.o
 .text.mlkem768_keypair
                0x08000300      0x500 /b/build/harness/x/libs/mlkem-native/mlkem/mlkem_native.c.o
"""


def test_flash_by_alg_pqclean() -> None:
    assert flash_size.flash_by_alg(MAP) == {
        "ML-KEM-768": {"scheme": 0x180, "fips202": 0x400},
        "ML-DSA-65": {"scheme": 0x210, "fips202": 0x400},  # .data load image counts, .bss does not
    }


def test_flash_by_alg_unity_build_splits_keccak_by_section_name() -> None:
    assert flash_size.flash_by_alg(UNITY) == {"ML-KEM-768": {"scheme": 0x500, "fips202": 0x300}}


def test_flash_by_alg_unity_build_takes_set_from_namespace() -> None:
    m = UNITY.replace("mlkem768_", "mlkem1024_")
    assert flash_size.flash_by_alg(m) == {"ML-KEM-1024": {"scheme": 0x500, "fips202": 0x300}}
    pq = MAP.replace("ml-kem-768", "ml-kem-512").replace("ml-dsa-65", "ml-dsa-87")
    assert set(flash_size.flash_by_alg(pq)) == {"ML-KEM-512", "ML-DSA-87"}




def test_clockcheck_fit() -> None:
    hz = 20_000_000
    pts = [(k, int(k * 1.002e9)) for k in range(1, 11)]  # 1.002 s per line: clock 0.2 % slow
    res = clockcheck.fit(pts, hz)
    assert abs(res["measured_hz"] / (hz / 1.002) - 1) < 1e-9
    assert res["max_residual_s"] < 1e-9


def test_clockcheck_line_tolerates_reset_noise() -> None:
    noisy = b"\xff\xfe \x00#clk,0\r".decode(errors="replace")
    assert clockcheck._CLK.search(noisy).group(1) == "0"
    assert clockcheck._CLK.search("#clk,10").group(1) == "10"
    assert clockcheck._CLK.search("#clk,1x") is None
