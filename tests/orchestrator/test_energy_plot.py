"""orchestrator.energy_plot: the overview envelope, the archive fallback, and both figures from a synthetic run."""

from __future__ import annotations

import csv
import io
import json
import tarfile
from pathlib import Path

import numpy as np

from orchestrator import energy, energy_plot
from tests import needs

ROOT = Path(__file__).resolve().parents[2]
REAL_META = ROOT / ("data/raw/e1/l552zeq/mlkem_native/7da6bd118a94/"
                    "20261019T230650Z_harness_c_ml-kem-768_nominal_ftdi_energy_fwea41e4486cc0/ppk2.json")


def test_envelope_keeps_every_peak_within_the_point_budget():
    y = np.zeros(1_000_003)
    y[123_457] = 99.0
    idx, mn, mx = energy_plot.envelope(y, 2000)
    assert 2 * len(idx) <= 4002 and mx.max() == 99.0 and mn.min() == 0.0


def test_raw_samples_come_from_the_archive_when_the_file_is_gone(tmp_path, monkeypatch):
    run = tmp_path / "data" / "raw" / "e1" / "b" / "run1"
    run.mkdir(parents=True)
    tar = tmp_path / "build" / "archive" / "e1_b_run1.tar"
    tar.parent.mkdir(parents=True)
    with tarfile.open(tar, "w") as t:
        info = tarfile.TarInfo("data/raw/e1/b/run1/ppk2_raw.bin")
        info.size = 4
        t.addfile(info, io.BytesIO(b"\x01\x02\x03\x04"))
    index = tmp_path / "data" / "archive_index.csv"
    index.write_text("run,archive,archive_sha256,archive_bytes,members,created_utc,locations\n"
                     f"data/raw/e1/b/run1,e1_b_run1.tar,{'0' * 64},10240,ppk2_raw.bin,x,staging\n")
    monkeypatch.setattr(energy_plot, "ROOT", tmp_path)
    monkeypatch.setattr(energy_plot, "INDEX", index)
    data, source = energy_plot.raw_bytes(run)
    assert data == b"\x01\x02\x03\x04" and "e1_b_run1.tar" in source


def synthetic_run(run: Path) -> None:
    """2 s idle, then 12 iterations x 3 ops of 20 ms (D0 high) separated by 10 ms, at 100 kHz."""
    meta = json.loads(REAL_META.read_text())
    n_idle, op_n, gap = 200_000, 2000, 1000
    d0 = [np.zeros(n_idle, dtype=np.uint32)]
    adc = [np.full(n_idle, 3000, dtype=np.uint32)]
    segs = []
    first = n_idle
    for it in range(12):
        for op in ("keypair", "encaps", "decaps"):
            segs.append({"pulse": len(segs), "alg": "ML-KEM-768", "op": op, "iter": it, "first_sample": first,
                         "samples": op_n, "width_us": op_n * 10, "elapsed_us": "", "mean_ma": "",
                         "energy_mj": "0.500000", "energy_dyn_mj": "", "lost_samples": 0})
            d0 += [np.ones(op_n, dtype=np.uint32), np.zeros(gap, dtype=np.uint32)]
            adc += [np.full(op_n, 3400, dtype=np.uint32), np.full(gap, 2800, dtype=np.uint32)]
            first += op_n + gap
    d0a, adca = np.concatenate(d0), np.concatenate(adc)
    counter = (np.arange(len(d0a), dtype=np.uint32) % 64) << 18
    w = (adca & 0x3FFF) | (2 << 14) | counter | (d0a << 24)
    (run / "ppk2_raw.bin").write_bytes(w.astype("<u4").tobytes())
    m = {"modifiers": meta["modifiers"], "vdd_mv": 3300, "v_supply": 3.3, "v_supply_source": "setpoint",
         "power_on_sample": 0, "idle_window_samples": [100_000, 190_000], "idle_ma": 2.8}
    (run / "ppk2.json").write_text(json.dumps(m))
    with (run / "energy_segments.csv").open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(segs[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(segs)


def test_both_figures_from_a_synthetic_run(tmp_path):
    needs.inputs(REAL_META.relative_to(ROOT))
    run = tmp_path / "e1" / "synthrun"
    run.mkdir(parents=True)
    synthetic_run(run)
    data = energy_plot.load(run)
    assert len(data["spans"]) == 36 and data["cur"].dtype.kind == "f"
    out = tmp_path / "fig"
    assert energy_plot.main(["--run", str(run), "--out-dir", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["synthrun_iter10.png", "synthrun_iter10.svg", "synthrun_overview.png", "synthrun_overview.svg"]
    svg = (out / "synthrun_overview.svg").read_text()
    assert "<dc:date>" not in svg and "synthrun" in svg
    assert energy.SAMPLE_HZ == 100_000
