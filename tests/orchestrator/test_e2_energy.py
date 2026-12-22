"""orchestrator.e2_energy: one PPK2 pulse per trial, the handshake cut out of it by the trial's marks."""

from __future__ import annotations

import csv
import json

import numpy as np

from orchestrator import e2_energy, energy
from tests.orchestrator.test_energy import MODIFIERS, make_words


def run_dir(tmp_path, pulses: int, trials: int):
    n = 4000
    d0 = np.zeros(n, dtype=np.uint32)
    for k in range(pulses):  # 1000-sample pulses (10 ms) from sample 500 + 1500 k
        d0[500 + 1500 * k:1500 + 1500 * k] = 1
    adc = np.where(d0 == 1, 3000, 1000)
    (tmp_path / "ppk2_raw.bin").write_bytes(make_words(adc, np.full(n, 2), d0).tobytes())
    (tmp_path / "ppk2.json").write_text(json.dumps({"vdd_mv": 3300, "modifiers": MODIFIERS, "power_on_sample": 100}))
    (tmp_path / "vcp.log").write_text("#e2_client,board=l552zeq,crypto=asm,vdd_mv=3000\n")
    with (tmp_path / "e2.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["trial", "result", "total_ms", "clock_hz"])
        w.writeheader()
        w.writerows({"trial": t, "result": "ok", "total_ms": "10.00", "clock_hz": "110000000"} for t in range(trials))
    with (tmp_path / "e2_marks.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["trial", "hs_start", "hs_end", "app_end"])
        w.writeheader()  # handshake 2-8 ms, echo to 9 ms, in 110 MHz cycles
        w.writerows({"trial": t, "hs_start": 220000, "hs_end": 880000, "app_end": 990000} for t in range(trials))
    return tmp_path


def test_handshake_energy_is_the_marked_part_of_the_pulse(tmp_path):
    status, info, rows = e2_energy.analyse(run_dir(tmp_path, 2, 2))
    assert status == 0 and info["trigger_pulses"] == 2 and info["v_supply"] == 3.0
    w = energy.words((tmp_path / "ppk2_raw.bin").read_bytes())
    cur = energy.decode(w, MODIFIERS, 3300)
    whole = float(cur[500:1500].sum()) * 1e-6 * 3.0 / energy.SAMPLE_HZ * 1e3
    hs = float(cur[700:1300].sum()) * 1e-6 * 3.0 / energy.SAMPLE_HZ * 1e3
    assert abs(float(rows[0]["trial_mj"]) - whole) < 1e-4 and abs(float(rows[0]["hs_mj"]) - hs) < 1e-4
    assert rows[0]["hs_ms"] == "6.00" and rows[1]["pulse_first_sample"] == 2000
    assert info["pulse_vs_counter_ms_max"] == 0.0


def test_pulses_that_do_not_match_the_trials_are_not_joined(tmp_path):
    status, info, rows = e2_energy.analyse(run_dir(tmp_path, 2, 3))
    assert status == 5 and rows == [] and "2 trigger pulses" in info["join"]


def test_a_session_trial_is_tiled_into_segments_and_idle_current_measured(tmp_path):
    """E3 (stage 16): the pulse (10 ms here, sample 500-1500) is tiled into setup, handshake, the first echo, idle,
    a session echo, a key update, idle, tail; idle current comes from the idle stretches only. Marks in 110 MHz
    cycles: handshake 2-8 ms, echo to 9 ms (run_dir); here a session echo at 9.2-9.4 ms, key update 9.5-9.6 ms,
    end 9.8 ms. The idle stretches draw 1000 (ADC), events 3000."""
    d = run_dir(tmp_path, 1, 1)
    w = energy.words((d / "ppk2_raw.bin").read_bytes())
    adc = np.where(energy.logic(w, 0) == 1, 3000, 1000)
    for lo, hi in ((900, 920), (940, 950), (960, 980)):  # the pulse's idle stretches (samples 500 + 10 per 0.1 ms)
        adc[500 + lo:500 + hi] = 1000
    (d / "ppk2_raw.bin").write_bytes(make_words(adc, np.full(len(adc), 2), energy.logic(w, 0)).tobytes())
    with (d / "e2_session.csv").open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["trial", "kind", "seq", "start", "end", "result"])
        wr.writeheader()
        wr.writerows([{"trial": 0, "kind": "echo", "seq": 1, "start": 1012000, "end": 1034000, "result": "ok"},
                      {"trial": 0, "kind": "key_update", "seq": 0, "start": 1045000, "end": 1056000, "result": "ok"},
                      {"trial": 0, "kind": "end", "seq": 0, "start": 1078000, "end": 1078000, "result": "ok"}])
    status, info, rows = e2_energy.analyse(d)
    assert status == 0
    segs = [(s["segment"], s["seq"], s["first_sample"], s["samples"]) for s in rows[0]["_segments"]]
    assert segs == [("setup", 0, 500, 200), ("handshake", 0, 700, 600), ("echo", 0, 1300, 100), ("idle", 1, 1400, 20),
                    ("echo", 1, 1420, 20), ("idle", 2, 1440, 10), ("key_update", 0, 1450, 10), ("idle", 3, 1460, 20),
                    ("tail", 0, 1480, 20)]
    assert sum(s[3] for s in segs) == 1000  # the whole pulse, once
    cur = energy.decode(energy.words((d / "ppk2_raw.bin").read_bytes()), MODIFIERS, 3300)
    assert abs(float(rows[0]["idle_mean_ma"]) - float(cur[1400:1420].mean()) / 1e3) < 1e-3
    assert rows[0]["idle_ms"] == "0.5" and rows[0]["ku_ms"] == "0.100"
    assert e2_energy.main(["--run-dir", str(d)]) == 0
    assert (d / "e3_segments.csv").read_text().splitlines()[0] == ",".join(e2_energy.SEGMENT_COLUMNS)
