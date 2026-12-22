"""orchestrator.e1_summary: reading raw captures and the published table."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from orchestrator import e1_summary as es

ROOT = Path(__file__).resolve().parents[2]
HEADER = ("schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,"
          "stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status")


def _row(op: str, it: int, elapsed: int, status: str = "ok") -> str:
    return (f"2,l4r5zi,abc,pqclean,0586a824fc0d,clean,ML-KEM-768,3,{op},{it},1,dwt_cyccnt,{elapsed},0,"
            f"10000,1184,2400,1088,0,0,0,{status}")


def test_read_rows_skips_pre_reset_lines_and_trailer(tmp_path: Path) -> None:
    raw = tmp_path / "serial.csv"
    raw.write_text("\n".join([_row("decaps", 141, 999), HEADER, _row("keypair", 0, 10), _row("keypair", 1, 30),
                              "#end,0", ""]))
    rows = es.read_rows(raw)
    assert [(r["op"], r["iter"]) for r in rows] == [("keypair", "0"), ("keypair", "1")]


def test_read_rows_finds_a_header_glued_to_an_unterminated_pre_reset_line(tmp_path: Path) -> None:
    raw = tmp_path / "serial.csv"
    raw.write_text("\n".join(["\x00", _row("decaps", 141, 999), _row("keypair", 142, 999)[:40] + HEADER,
                              _row("keypair", 0, 10), "#end,0", ""]))
    assert [(r["op"], r["iter"]) for r in es.read_rows(raw)] == [("keypair", "0")]


def test_group_stats_ignores_not_ok(tmp_path: Path) -> None:
    raw = tmp_path / "serial.csv"
    raw.write_text("\n".join([HEADER, _row("keypair", 0, 10), _row("keypair", 1, 30), _row("keypair", 2, 1000, "fail")]))
    d = es.group_stats(es.read_rows(raw))[("l4r5zi", "pqclean", "clean", "ML-KEM-768", "keypair")]
    assert (d["n"], d["median"], d["mean"], d["min"], d["max"], d["stack_mode"], d["stack_max"]) == \
        (2, 20, 20, 10, 30, 10000, 10000)


def test_impl_label_map_from_manifest_and_keccak_share(tmp_path: Path) -> None:
    rows = []
    for name, old, new, cycles in (("c", "clean", "pqclean_c", 100), ("asm", "clean_pqm4keccak", "pqclean_m4keccak", 70)):
        raw = tmp_path / name / "serial.csv"
        raw.parent.mkdir()
        raw.write_text("\n".join([HEADER, _row("keypair", 0, cycles).replace(",clean,", f",{old},")]))
        (raw.parent / "manifest.json").write_text(json.dumps({"impl_label_map": {old: new}}))
        rows += es.relabel(es.read_rows(raw), es.impl_label_map(raw))
    stats = es.group_stats(rows)
    assert {k[2] for k in stats} == {"pqclean_c", "pqclean_m4keccak"}
    assert es.keccak_share(stats)[1:] == ["- l4r5zi ML-KEM-768: keypair 30.0%"]
    assert es.impl_label_map(tmp_path / "none" / "serial.csv") == {}


def test_parse_published_reads_pqm4_tables() -> None:
    speed, stack = es.parse_published(ROOT / "libs" / "pqm4" / "benchmarks.md")
    assert speed[("ml-kem-768", "clean", "keypair")] == {"avg": 988722, "min": 985880, "max": 998135, "n": 10}
    assert speed[("ml-dsa-65", "m4f", "sign")]["n"] == 1000
    assert stack[("ml-dsa-65", "clean", "sign")] == 79624


def test_main_refuses_two_runs_of_one_build(tmp_path: Path) -> None:
    for name in ("a", "b"):
        raw = tmp_path / name / "serial.csv"
        raw.parent.mkdir()
        raw.write_text("\n".join([HEADER, _row("keypair", 0, 10)]))
    args = ["--harness", str(tmp_path / "a" / "serial.csv"), "--harness", str(tmp_path / "b" / "serial.csv"),
            "--published", str(ROOT / "libs" / "pqm4" / "benchmarks.md"), "--out-dir", str(tmp_path / "out")]
    try:
        es.main(args)
    except SystemExit as e:
        assert "comes from both" in str(e)
    else:
        raise AssertionError("pooled two runs")


def test_alg_table_ratio_ms_and_flash() -> None:
    def d(median: float) -> dict[str, float]:
        return {"n": 3, "median": median, "stack_mode": 100, "stack_max": 104}
    stats = {("l4r5zi", "pqm4", "m4f", "ML-DSA-65", op): d(1000) for op in ("keypair", "sign", "verify")}
    stats.update({("l552zeq", "mldsa_native", "c", "ML-DSA-65", op): d(2000) for op in ("keypair", "sign", "verify")})
    meta = es.Meta()
    meta.clock["l552zeq"] = 20_000_000.0
    meta.flash[("l552zeq", "mldsa_native", "c", "ML-DSA-65")] = {"scheme": 1500, "fips202": 700}
    rows = [l for l in es.alg_tables(stats, meta) if l.startswith("| L552")]
    assert rows == ["| L552ZE-Q (M33) | mldsa_native | c | C, same permutation, stack ctx | 2,000 / 2,000 / 2,000 | "
                    "0.1 / 0.1 / 0.1 | 2.00 / 2.00 / 2.00 | 100 / 100 / 100 | 104 / 104 / 104 | 1,500 + 700 | "
                    f"{meta.qualified('l552zeq', 'mldsa_native', 'c', 'ML-DSA-65')} |"]


def test_main_names_run_after_measured_row_not_unsupported_setup(tmp_path: Path) -> None:
    # mldsa-native's first row is the ML-KEM "unsupported" setup row, which has no impl.
    raw = tmp_path / "run" / "serial.csv"
    raw.parent.mkdir()
    setup = "2,l4r5zi,abc,pqclean,0586a824fc0d,,ML-DSA-65,0,setup,0,1,dwt_cyccnt,0,0,0,0,0,0,0,0,0,unsupported"
    raw.write_text("\n".join([HEADER, setup, _row("keypair", 0, 10)]))
    es.main(["--harness", str(raw), "--published", str(ROOT / "libs" / "pqm4" / "benchmarks.md"),
             "--out-dir", str(tmp_path / "out")])
    assert (tmp_path / "out" / "l4r5zi_harness_pqclean_clean_fwabc.csv").exists()


def _sig_row(alg: str, op: str, it: int, elapsed: int) -> str:
    return (f"2,l552zeq,abc,mldsa_native,6daba6073b1b,c,{alg},3,{op},{it},1,dwt_cyccnt,{elapsed},0,"
            f"40000,1952,4032,0,3309,59,0,ok")


def test_main_json_matches_csv_and_reports_external_mu(tmp_path: Path) -> None:
    raw = tmp_path / "run" / "serial.csv"
    raw.parent.mkdir()
    lines = [HEADER]
    for it, (sign, mu) in enumerate(((1000, 900), (3000, 2890), (2000, 1905))):
        lines += [_sig_row("ML-DSA-65", "keypair", it, 500), _sig_row("ML-DSA-65", "sign", it, sign),
                  _sig_row("ML-DSA-65", "verify", it, 400), _sig_row("ML-DSA-65", "sign_mu", it, mu)]
    lines += [_sig_row("ML-DSA-87", "keypair", 0, 800), _sig_row("ML-DSA-87", "sign", 0, 1600),
              _sig_row("ML-DSA-87", "verify", 0, 700)]
    raw.write_text("\n".join(lines))
    out = tmp_path / "out"
    es.main(["--harness", str(raw), "--published", str(ROOT / "libs" / "pqm4" / "benchmarks.md"), "--out-dir", str(out)])
    doc = json.loads((out / "e1_summary.json").read_text())
    with (out / "e1_summary.csv").open() as f:
        csv_rows = f.read().splitlines()[1:]
    assert len(doc["groups"]) == len(csv_rows) == 7
    assert [t["alg"] for t in doc["per_algorithm"]] == ["ML-DSA-65", "ML-DSA-87"]
    assert doc["per_algorithm"][0]["ops"] == ["keypair", "sign", "verify"]
    (mu,) = doc["external_mu"]
    assert (mu["n_pairs"], mu["mu_cost_median"], mu["mu_cost_min"], mu["mu_cost_max"]) == (3, 100, 95, 110)
    assert "External μ" in (out / "e1_summary.md").read_text()


def test_alg_order_kem_first_then_by_size() -> None:
    algs = ["ML-DSA-87", "ML-KEM-1024", "ML-DSA-44", "ML-KEM-512", "ML-KEM-768"]
    assert sorted(algs, key=es.alg_order) == ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024", "ML-DSA-44", "ML-DSA-87"]
    assert es.ref_impl("ML-KEM-512") == "m4fspeed" and es.ref_impl("ML-DSA-44") == "m4f"


def test_main_tags_per_set_run_and_keeps_each_runs_clock(tmp_path: Path) -> None:
    # Two runs of one build at different fw, restricted to different sets: separate per-run
    # CSVs, and each set's ms uses its own run's measured clock, not the last one read.
    import json
    for d, alg, hz in (("a", "ML-DSA-65", 20_000_000.0), ("b", "ML-DSA-87", 25_000_000.0)):
        raw = tmp_path / d / "serial.csv"
        raw.parent.mkdir()
        raw.write_text("\n".join([HEADER] + [_sig_row(alg, op, 0, 1000) for op in ("keypair", "sign", "verify")]))
        (raw.parent / "manifest.json").write_text(json.dumps({"algs": [alg], "clock": {"measured_hz": hz}}))
    es.main(["--harness", str(tmp_path / "a" / "serial.csv"), "--harness", str(tmp_path / "b" / "serial.csv"),
             "--published", str(ROOT / "libs" / "pqm4" / "benchmarks.md"), "--out-dir", str(tmp_path / "out")])
    out = tmp_path / "out"
    assert (out / "l552zeq_harness_mldsa_native_c_ml-dsa-65_fwabc.csv").exists()
    assert (out / "l552zeq_harness_mldsa_native_c_ml-dsa-87_fwabc.csv").exists()
    groups = json.loads((out / "e1_summary.json").read_text())["groups"]
    hz = {g["alg"]: g["clock_hz"] for g in groups if g["op"] == "sign"}
    assert hz == {"ML-DSA-65": 20_000_000.0, "ML-DSA-87": 25_000_000.0}


def _energy_run(root: Path, name: str, sysclk: int, cycles: list[int], mj: list[float], idle_ma: float) -> Path:
    """An orchestrator.energy run directory: energy.csv (v3), energy_segments.csv, manifest.json."""
    d = root / name
    d.mkdir()
    head = HEADER + ",energy_mj,v_supply"
    rows = [f"3,l552zeq,abc,mlkem_native,7da6bd118a94,c,ML-KEM-768,3,encaps,{i},1,dwt_cyccnt,{c},0,"
            f"17256,1184,2400,1088,0,0,0,ok,{e:.6f},3.300" for i, (c, e) in enumerate(zip(cycles, mj))]
    (d / "energy.csv").write_text("\n".join([head, *rows]) + "\n")
    segs = ["pulse,alg,op,iter,first_sample,samples,width_us,elapsed_us,mean_ma,energy_mj,energy_dyn_mj,lost_samples"]
    for i, (c, e) in enumerate(zip(cycles, mj)):
        width = 1e6 * c / sysclk
        segs.append(f"{i},ML-KEM-768,encaps,{i},0,0,{width:.0f},,0,{e:.6f},"
                    f"{e - idle_ma * 3.3 * width * 1e-6:.6f},0")
    (d / "energy_segments.csv").write_text("\n".join(segs) + "\n")
    (d / "manifest.json").write_text(json.dumps({"clock": {"sysclk_hz": sysclk, "measured_hz": sysclk},
                                                 "energy": {"idle_ma": idle_ma, "trigger_edges": 2 * len(cycles)},
                                                 "algs": ["ML-KEM-768"]}))
    return d / "energy.csv"


def test_main_energy_section_column_and_clock_ratio_without_pooling_cycles(tmp_path: Path) -> None:
    ref = _energy_run(tmp_path, "ref", 20_000_000, [1_000_000, 1_000_000, 1_000_000], [0.40, 0.42, 0.41], 2.8)
    nom = _energy_run(tmp_path, "nom", 110_000_000, [1_100_000] * 3, [0.30, 0.31, 0.29], 11.0)
    cyc = tmp_path / "cyc" / "serial.csv"
    cyc.parent.mkdir()
    cyc.write_text("\n".join([HEADER, *(f"2,l552zeq,abc,mlkem_native,7da6bd118a94,c,ML-KEM-768,3,encaps,{i},1,"
                                        f"dwt_cyccnt,1346000,0,17256,1184,2400,1088,0,0,0,ok" for i in range(5))]))
    out = tmp_path / "out"
    es.main(["--harness", str(cyc), "--energy", str(ref), "--energy", str(nom),
             "--published", str(ROOT / "libs" / "pqm4" / "benchmarks.md"), "--out-dir", str(out)])
    doc = json.loads((out / "e1_summary.json").read_text())
    (g,) = doc["groups"]
    assert (g["n"], g["median"], g["energy_mj_ref"], g["energy_mj_nominal"]) == (5, 1346000, 0.41, 0.30)
    lines = (out / "e1_summary.csv").read_text().splitlines()
    assert lines[0].endswith(",energy_mj_ref,energy_mj_nominal,p99,qualified")
    assert lines[1].rsplit(",", 1)[0].endswith(",0.4100,0.3000,1346000") and lines[1].rsplit(",", 1)[1] in ("yes", "no")
    e20, e110 = doc["energy"]
    assert (e20["sysclk_hz"], e20["n"], e20["energy_mj_median"], e20["idle_ma"]) == (20_000_000, 3, 0.41, 2.8)
    assert e20["energy_dyn_mj_median"] == pytest.approx(0.41 - 2.8 * 3.3 * 0.05)  # mA * V * s = mJ
    (r,) = doc["energy_clock_ratio"]
    assert r["total_ratio"] == pytest.approx(0.30 / 0.41) and r["time_ratio"] == pytest.approx(0.2)
    assert (out / "l552zeq_energy_mlkem_native_c_ml-kem-768_110mhz_fwabc.csv").exists()
    assert "Energy per operation" in (out / "e1_summary.md").read_text()


def test_p99_is_the_nearest_rank() -> None:
    assert es.p99(list(range(1, 101))) == 99 and es.p99(list(range(1, 201))) == 198 and es.p99([7]) == 7
    assert es.p99(list(range(1000, 0, -1))) == 990


def test_main_sign_attempts_from_matched_replays_and_measured_peak_stack(tmp_path: Path) -> None:
    """Stage 9e: mean / p99 of sign, mean attempts over attempts.csv rows that matched (a mismatch is left out),
    and the measured-peak-stack table with the secret key's seed / expanded size."""
    run = tmp_path / "run"
    run.mkdir()
    lines = [HEADER]
    for it in range(4):
        lines += [_sig_row("ML-DSA-65", "keypair", it, 500), _sig_row("ML-DSA-65", "sign", it, 1000 * (it + 1)),
                  _sig_row("ML-DSA-65", "verify", it, 400)]
    (run / "serial.csv").write_text("\n".join(lines))
    (run / "attempts.csv").write_text(
        "alg,iter,attempts,board_fnv64,replay_fnv64,match\n"
        "ML-DSA-65,0,2,a,a,yes\nML-DSA-65,1,4,b,b,yes\nML-DSA-65,2,9,c,d,no\nML-DSA-65,3,6,e,e,yes\n")
    pub = tmp_path / "benchmarks.md"
    pub.write_text("# Speed Evaluation\n")
    out = tmp_path / "out"
    es.main(["--harness", str(run / "serial.csv"), "--published", str(pub), "--out-dir", str(out)])
    doc = json.loads((out / "e1_summary.json").read_text())
    (s,) = doc["sign_attempts"]
    assert (s["n"], s["mean"], s["p99"]) == (4, 2500, 4000)
    assert (s["attempts_mean"], s["attempts_matched"], s["attempts_rows"], s["attempts_mismatched"]) == (4, 3, 4, 1)
    assert s["attempts_ref"] == 5.137 and round(s["attempts_delta_pct"], 1) == -22.1
    (p,) = doc["measured_peak_stack"]
    assert (p["sk_seed_bytes"], p["sk_expanded_bytes"], p["peak"]["sign"]) == (32, 4032, 40000)
    md = (out / "e1_summary.md").read_text()
    assert "Measured peak stack" in md and "| 32 / 4,032 |" in md and "3 / 4" in md
    assert (out / "e1_summary.csv").read_text().splitlines()[0].endswith(",p99,qualified")


def test_read_rows_replaces_undecodable_reset_noise(tmp_path: Path) -> None:
    raw = tmp_path / "serial.csv"
    raw.write_bytes(b"\xfc\xff\x00garbage\n" + "\n".join([HEADER, _row("keypair", 0, 10), ""]).encode())
    assert [r["op"] for r in es.read_rows(raw)] == ["keypair"]


def test_read_rows_drops_rows_hit_by_line_noise(tmp_path: Path) -> None:
    raw = tmp_path / "serial.csv"
    noisy = _row("encaps", 0, 20).replace("ML-KEM", "ML\0-KEM", 1)
    raw.write_bytes("\n".join([HEADER, _row("keypair", 0, 10), noisy, _row("decaps", 0, 30), ""]).encode())
    assert [r["op"] for r in es.read_rows(raw)] == ["keypair", "decaps"]




def test_read_heap_and_ram_stack_plus_heap(tmp_path: Path) -> None:
    """wolfcrypt: "#heap" trailer lines give each operation's heap peak; RAM = painted stack + that peak."""
    raw = tmp_path / "run" / "serial.csv"
    raw.parent.mkdir()
    rows = [_sig_row("ML-DSA-44", op, 0, 1000).replace("mldsa_native,6daba6073b1b,c,", "wolfcrypt,3c5eead44904,"
                                                                                     "wolfcrypt_asm,")
            for op in ("keypair", "sign", "verify")]
    raw.write_text("\n".join([HEADER, *rows, "#heap,ML-DSA-44,wolfcrypt_asm,keypair,37424,26",
                              "#heap,ML-DSA-44,wolfcrypt_asm,sign,59248,66",
                              "#heap,ML-DSA-44,wolfcrypt_asm,verify,38448,19", "#end,0", ""]))
    assert es.read_heap(raw) == {"ML-DSA-44": {"keypair": 37424, "sign": 59248, "verify": 38448}}
    pub = tmp_path / "benchmarks.md"
    pub.write_text("# Speed Evaluation\n")
    out = tmp_path / "out"
    es.main(["--harness", str(raw), "--published", str(pub), "--out-dir", str(out)])
    (r,) = json.loads((out / "e1_summary.json").read_text())["ram_stack_plus_buffer"]
    assert (r["kind"], r["extra"]["sign"], r["ram"]["sign"]) == ("heap", 59248, 40000 + 59248)


def test_family_is_the_name_before_the_first_numeric_field() -> None:
    from orchestrator import e1_summary as es
    assert [es.family(a) for a in ("ML-KEM-768", "ML-DSA-65", "FrodoKEM-976-SHAKE", "eFrodoKEM-640-SHAKE")] == \
        ["ML-KEM", "ML-DSA", "FrodoKEM", "eFrodoKEM"]
    assert es.alg_ops("eFrodoKEM-976-SHAKE") == es.alg_ops("ML-KEM-768")
    algs = ["ML-DSA-65", "FrodoKEM-976-SHAKE", "ML-KEM-1024", "eFrodoKEM-640-SHAKE", "FrodoKEM-640-SHAKE", "ML-KEM-768"]
    assert sorted(algs, key=es.alg_order) == ["ML-KEM-768", "ML-KEM-1024", "FrodoKEM-640-SHAKE", "FrodoKEM-976-SHAKE",
                                              "eFrodoKEM-640-SHAKE", "ML-DSA-65"]
