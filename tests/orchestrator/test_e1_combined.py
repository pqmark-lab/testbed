from __future__ import annotations

import pytest

from orchestrator import e1_combined as ec


@pytest.mark.report_freshness
def test_report_tables_are_up_to_date():
    assert ec.main(["--check"]) == 0


def test_image_flash_splits_keccak_from_the_rest_of_the_library():
    obj = "/r/build/harness/l552zeq-libcrux-ml-kem-768-os/libs/libcrux/libcrux-ml-kem/extracts/c/generated"
    harness = "/r/build/harness/l552zeq-libcrux-ml-kem-768-os/harness/main_board.o"
    m = "\n".join([
        "Linker script and memory map", "",
        ".text           0x08000000    0x9000",
        f" .text.libcrux_ml_kem_ind_cca_encapsulate_1\n                0x08000000     0x1000 {obj}/libcrux_mlkem768_portable.c.o",
        f" .text.libcrux_sha3_generic_keccak_keccakf1600_80_71\n                0x08001000      0x400 {obj}/libcrux_sha3_portable.c.o",
        f" .text.main      0x08001400      0x200 {harness}",
    ])
    assert ec.image_flash(m, "libcrux") == {"scheme": 0x1000, "keccak": 0x400}


def test_an_image_that_was_never_built_takes_its_impl_from_the_build_switch():
    cmd = ["make -C firmware/harness BOARD=l552zeq CLOCK=ref LIB=libcrux ITERATIONS=400 LCX_OPT=O3 ALGS=ML-KEM-768"]
    assert ec.impl_of_build("libcrux", cmd) == "libcrux"
    assert ec.impl_of_build("libcrux", [cmd[0].replace("O3", "Os")]) == "libcrux_os"
    assert ec.impl_of_build("libcrux", ["make LIB=libcrux"]) == ""


def test_without_e2_prim_the_e1_against_e2_table_is_left_out(monkeypatch, tmp_path):
    """A tree without data/processed/e2/e2_prim.csv gets no E1-against-E2 table; here, with the file, it is there."""
    from tests import needs
    d = ec.Data()
    with_prim = "\n".join(ec.t_wolfcrypt_e2(d))
    needs.present(ec.E2_PRIM.exists(), "data/processed/e2/e2_prim.csv")
    assert "E1 operation against the E2 client's timing" in with_prim
    monkeypatch.setattr(ec, "E2_PRIM", tmp_path / "absent.csv")
    without = "\n".join(ec.t_wolfcrypt_e2(d))
    assert "E1 operation against the E2 client's timing" not in without and "e2_prim" not in without
    assert "### E2 handshakes of the same library" in without
    assert with_prim.endswith(without)
