"""orchestrator.energy: PPK2 decoding (against ppk2-api), pulse segmentation, joining to rows."""

from __future__ import annotations

import csv
import io

import numpy as np
import pytest

from orchestrator import energy

# Calibration read from the lab's PPK2 (HW 40007), 2026-10-19.
MODIFIERS = {
    "Calibrated": "0",
    "R": {"0": 1002.3663940429688, "1": 102.58351135253906, "2": 10.36297607421875, "3": 0.9792442321777344,
          "4": 0.05670038238167763},
    "GS": {"0": 1e-19, "1": 155.14410400390625, "2": 24.833280563354492, "3": 3.401550769805908,
           "4": 0.1007256731390953},
    "GI": {"0": 1.0, "1": 0.9563220143318176, "2": 0.9471915364265442, "3": 0.9341502785682678,
           "4": 0.9452528953552246},
    "O": {"0": 154.95606994628906, "1": 108.49578857421875, "2": 91.68268585205078, "3": 71.77017974853516,
          "4": 123.95147705078125},
    "S": {"0": -7.613702734943e-08, "1": -5.0412853624948e-07, "2": -4.85640703118406e-06,
          "3": -5.046322985435836e-05, "4": 0.0014687807997688651},
    "I": {"0": 2.4350023863917e-07, "1": 1.30330511183274e-06, "2": 8.043942943913862e-05,
          "3": -0.00016761284496169537, "4": -0.005625475198030472},
    "UG": {"0": 1.0, "1": 1.0, "2": 1.0, "3": 1.0, "4": 1.0},
    "HW": "40007", "IA": "58",
}


def make_words(adc, rng, d0, start_counter=0, skip=()):
    n = len(adc)
    counter = (np.arange(n) + start_counter) % 64
    for i in skip:  # a lost sample before index i
        counter[i:] = (counter[i:] + 1) % 64
    return (np.asarray(adc, dtype=np.uint32) | (np.asarray(rng, dtype=np.uint32) << 14)
            | (counter.astype(np.uint32) << 18) | (np.asarray(d0, dtype=np.uint32) << 24)).astype("<u4")


def library(raw: bytes) -> list[float]:
    ppk2_api = pytest.importorskip("ppk2_api.ppk2_api")
    api = ppk2_api.PPK2_API.__new__(ppk2_api.PPK2_API)
    api.ser = None
    # __init__ without a port: copy its defaults, then the device's calibration.
    real_serial = ppk2_api.serial.Serial
    ppk2_api.serial.Serial = lambda *a, **k: type("FakeSerial", (), {})()  # type: ignore[assignment]
    try:
        api.__init__("none")
    finally:
        ppk2_api.serial.Serial = real_serial
    api.ser = None
    api.modifiers = {k: (dict(v) if isinstance(v, dict) else v) for k, v in MODIFIERS.items()}
    api.current_vdd = 3300
    samples, _ = api.get_samples(raw)
    return samples


def test_decode_matches_ppk2_api_including_spike_filter_and_range_4():
    rs = np.random.default_rng(1)
    n = 4000
    rng = np.repeat(rs.choice([1, 2, 3, 4], size=n // 40, p=[0.2, 0.4, 0.3, 0.1]), 40)
    rng[1000:1003] = [4, 3, 4]  # range 4 with fewer than 2 consecutive samples
    adc = rs.integers(0, 0x3FFF, size=n)
    w = make_words(adc, rng, np.zeros(n, dtype=int))
    ours = energy.decode(w, MODIFIERS, 3300)
    theirs = np.array(library(w.tobytes()))
    assert ours.shape == theirs.shape
    np.testing.assert_allclose(ours, theirs, rtol=1e-12, atol=1e-9)


def test_lost_samples_from_counter():
    w = make_words([100] * 200, [2] * 200, [0] * 200, start_counter=60, skip=(5, 70, 71))
    lost = energy.lost_samples(w)
    assert lost.sum() == 3 and lost[5] == 1 and lost[70] == 1 and lost[71] == 1


def test_pulses_skip_a_pulse_already_high_and_one_unfinished():
    d0 = np.array([1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 0, 1, 1], dtype=np.int8)
    spans, edges = energy.pulses(d0)
    assert spans == [(4, 7), (9, 10)]
    assert edges == 1 + 4 + 1  # falling edge of the first, two pulses, rise of the last


def test_segment_energy_is_sum_i_v_dt_and_dynamic_subtracts_idle():
    cur = np.full(1000, 2000.0)  # 2 mA idle
    cur[100:300] = 10000.0  # 10 mA for 200 samples = 2 ms
    w = make_words([0] * 1000, [2] * 1000, [0] * 1000)
    seg = energy.segment_table(w, cur, [(100, 300)], 3.3, idle_ma=2.0)[0]
    assert seg["energy_mj"] == pytest.approx(10e-3 * 3.3 * 2e-3 * 1e3)
    assert seg["energy_dyn_mj"] == pytest.approx(8e-3 * 3.3 * 2e-3 * 1e3)
    assert seg["mean_ma"] == pytest.approx(10.0) and seg["width_us"] == pytest.approx(2000)


def test_idle_window_ends_before_the_first_rise_and_needs_room():
    assert energy.idle_window(400_000, 100_000, 2.0, 0.1) == (190_000, 390_000)
    assert energy.idle_window(250_000, 100_000, 2.0, 0.1) is None


HEAD = ("schema,board,fw,lib,lib_commit,impl,alg,level,op,iter,seed,counter,elapsed,counter_wraps,"
        "stack_bytes,pk_bytes,sk_bytes,ct_bytes,sig_bytes,msg_bytes,rc,status,energy_mj,v_supply")


def test_join_fills_energy_in_pulse_order_and_skips_setup_rows():
    raw = ("garbage from before the reset\n" + HEAD + "\n#idle,3000\n"
           "3,l552zeq,f,mlkem_native,c0,c,ML-KEM-768,3,keypair,0,1,dwt_cyccnt,100,0,1,1,1,1,0,0,0,ok,,\n"
           "3,l552zeq,f,mlkem_native,c0,,ML-DSA-65,0,setup,0,1,dwt_cyccnt,0,0,0,0,0,0,0,0,0,unsupported,,\n"
           "3,l552zeq,f,mlkem_native,c0,c,ML-KEM-768,3,encaps,0,1,dwt_cyccnt,200,0,1,1,1,1,0,0,0,ok,,\n"
           "#end,1\n").encode()
    head, body = energy.harness_lines(raw)
    rows = energy.join(head, body, [{"energy_mj": 0.5}, {"energy_mj": 0.25}], 3.3)
    assert [(r["op"], r["energy_mj"], r["v_supply"]) for r in rows] == [
        ("keypair", "0.500000", "3.300"), ("setup", "", ""), ("encaps", "0.250000", "3.300")]
    with pytest.raises(ValueError, match="1 trigger pulses for 2 measured rows"):
        energy.join(head, body, [{"energy_mj": 0.5}], 3.3)


def test_join_refuses_a_v2_header():
    v2 = HEAD.rsplit(",", 2)[0]
    head, body = energy.harness_lines((v2 + "\n").encode())
    with pytest.raises(ValueError, match="schema v3"):
        energy.join(head, body, [], 3.3)


def test_written_energy_csv_round_trips(tmp_path):
    head, body = energy.harness_lines((HEAD + "\n3,l552zeq,f,l,c,c,ML-KEM-768,3,keypair,0,1,dwt_cyccnt,1,0,1,1,1,"
                                       "1,0,0,0,ok,,\n").encode())
    rows = energy.join(head, body, [{"energy_mj": 1.0}], 3.3)
    buf = io.StringIO()
    wr = csv.DictWriter(buf, fieldnames=head, lineterminator="\n")
    wr.writeheader()
    wr.writerows(rows)
    assert buf.getvalue().splitlines()[1].endswith(",ok,1.000000,3.300")


def test_measured_supply_is_used_and_the_setpoint_kept():
    """V for I*V*dt is the MCU's boot measurement (#vdd line) when there is one."""
    from orchestrator import energy
    serial = b"schema,board\r\n#vdd,3261,107265,64,1661\r\n#idle,8000\r\n"
    meta = {"vdd_mv": 3300}
    assert energy.supply(meta, serial) == 3.261
    assert (meta["v_setpoint"], meta["v_supply_source"], meta["vdd_measured"]["cal"]) == (3.3, "vrefint", 1661)


def test_no_measurement_falls_back_to_the_setpoint():
    from orchestrator import energy
    for serial in (b"schema,board\n#idle,8000\n", b"schema,board\n#vdd,0,0,0,0\n"):
        meta = {"vdd_mv": 3300}
        assert energy.supply(meta, serial) == 3.3 and meta["v_supply_source"] == "setpoint"


def test_chunked_decoding_equals_whole_stream_decoding():
    """2026-11-02: energy.decode_chunks carries the spike filter's state across chunks, so any chunking gives the
    whole-stream values bit for bit (orchestrator/e2_energy.py decodes 35-45 min recordings in chunks)."""
    rng = np.random.default_rng(7)
    n = 50_000
    ranges = np.repeat(rng.integers(0, 5, n // 100), 100)  # range switches every 100 samples
    w = make_words(rng.integers(0, 16000, n), ranges, np.zeros(n, dtype=np.uint32))
    whole = energy.decode(w, MODIFIERS, 3300)
    for chunk in (1, 7, 99, 100, 4096, n):
        parts = np.concatenate([c for _, c in energy.decode_chunks(w, MODIFIERS, 3300, chunk=chunk)])
        assert np.array_equal(parts, whole), chunk


def test_timing_gaps_find_block_losses_the_sample_counter_cannot_see():
    """2026-11-02 (E3): a dropout of whole 64-sample blocks leaves the 6-bit counter continuous; the recorder's
    clock log shows it as an interval short of its time. USB jitter of a few ms is not a gap."""
    rng = np.random.default_rng(3)
    t = np.arange(0, 60.0, 1.0)
    rate = 100_000 * (1 + 30e-6)  # the PPK2's clock 30 ppm fast against the host's
    # delivery jitter as on the bench (2026-11-02): each entry up to ~2 % early or late, made up by the next
    n = np.round(t * rate + rng.uniform(-1700, 1700, 60)).astype(int)
    assert energy.timing_gaps(list(zip(t.tolist(), n.tolist()))) == []  # jitter alone: no gap
    n[41:] -= 64 * 420  # 26 880 samples lost (269 ms) in the interval starting at t[40]
    gaps = energy.timing_gaps(list(zip(t.tolist(), n.tolist())))
    assert len(gaps) == 1 and gaps[0][0] == n[40] and abs(gaps[0][1] - 26_880) < 2_000
    w = make_words(np.zeros(2048, dtype=np.int64), np.zeros(2048, dtype=np.int64), np.zeros(2048, dtype=np.uint32))
    assert energy.lost_samples(np.concatenate([w[:1000], w[1000 + 64 * 10:]])).sum() == 0  # invisible to the counter
