"""data/dropped_rows.csv regenerates exactly from data/raw (orchestrator/dropped_rows.py)."""

import csv
from pathlib import Path

from orchestrator import dropped_rows


def test_the_committed_list_of_dropped_rows_regenerates_from_the_raw_data():
    with dropped_rows.OUT.open(newline="") as f:
        committed = list(csv.reader(f))[1:]
    assert committed == dropped_rows.table()


def test_a_row_naming_an_algorithm_outside_its_manifest_is_dropped_as_alg(tmp_path):
    """N5 (the decision of 2026-12-13): line noise that keeps the field count (ML-KEM-512 -> ML-KEM-52)."""
    import json
    from orchestrator import dropped_rows as dr
    from orchestrator.e1_summary import read_rows
    run = tmp_path / "run"
    run.mkdir()
    (run / "manifest.json").write_text(json.dumps({"algs": ["ML-KEM-512"]}))
    cols = ("schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,stack_bytes,"
            "pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status,energy_mj,v_supply,out_fnv64").split(",")
    def row(alg):
        r = {c: "" for c in cols}
        r.update(schema="4", board="b", lib="l", impl="c", alg=alg, op="encaps", status="ok", elapsed="1")
        return ",".join(r[c] for c in cols)
    (run / "serial.csv").write_text("\n".join([",".join(cols), row("ML-KEM-512"), row("ML-KEM-52"), row("ML-KEM-512")]) + "\n")
    assert dr.dropped(run / "serial.csv") == [(3, "alg")]
    assert [r["alg"] for r in read_rows(run / "serial.csv")] == ["ML-KEM-512", "ML-KEM-512"]
