import pytest

from orchestrator import kat_check


def test_frodokem_is_checked_against_its_own_host_build_and_the_rest_against_pqclean():
    make, binary, which = kat_check.ref_build(["ML-KEM-768", "ML-DSA-65"])
    assert make[0] == "LIB=pqclean" and binary == kat_check.REF_BIN and which["impl"] == "pqclean_c"
    make, binary, which = kat_check.ref_build(["eFrodoKEM-976-SHAKE"])
    assert make == ["LIB=frodokem", "ALGS=eFrodoKEM-976-SHAKE"]
    assert binary.parent.name == "host-frodokem-efrodokem-976-shake"
    assert which == {"lib": "frodokem", "impl": "fast_generic"}
    with pytest.raises(SystemExit):  # an image holds one FrodoKEM set
        kat_check.ref_build(["FrodoKEM-640-SHAKE", "FrodoKEM-976-SHAKE"])


def test_parse_and_compare_flag_a_changed_digest():
    lines = "#kat_header,alg,impl,vector,item,value\n" + "\n".join(
        f"#kat,FrodoKEM-640-SHAKE,fast_generic,{k},{item},{v}" for k in range(2)
        for item, v in (("pk", "00"), ("ss", "11"), ("decaps", "ok"), ("reject", "ok")))
    ref = kat_check.parse(lines)
    board = kat_check.parse(lines.replace("1,ss,11", "1,ss,12"))
    res = kat_check.compare(board, ref, ["FrodoKEM-640-SHAKE"])
    assert not res["ok"]
    assert res["algs"]["FrodoKEM-640-SHAKE"]["mismatches"] == [
        {"vector": 1, "item": "ss", "board": "12", "reference": "11"}]
