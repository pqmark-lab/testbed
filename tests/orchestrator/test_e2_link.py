"""orchestrator.e2_link: link.csv cut into trials at the per-trial server stops."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from orchestrator import e2_link

ROOT = Path(__file__).resolve().parents[2]


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def make_run(tmp_path: Path, lost_fraction: float = 0.7) -> Path:
    """Two trials; link.csv's clock starts `lost_fraction` s after started_utc's whole second."""
    run = tmp_path / "run"
    run.mkdir()
    (run / "link.csv.meta.json").write_text(json.dumps({
        "started_utc": "2026-10-21T01:00:00+00:00", "profile_name": "leo_narrow",
        "profile_path": str(ROOT / "emulator" / "profiles" / "leo_narrow.yaml")}))
    up, down = "mcu_to_ground", "ground_to_mcu"
    # trial 0: CH1, reply, Finished, ACK, two more Finished (one dropped); stop at 10.03 s
    # trial 1 starts 1 s after its row: CH1 at 11.0 s, Finished at 12.0 s; stop at 12.53 s
    frames = [(1.0, up, 115, "forward"), (1.2, down, 77, "forward"), (9.0, up, 82, "forward"),
              (9.1, down, 40, "forward"), (9.2, up, 82, "drop"), (10.0, up, 82, "forward"),
              (11.0, up, 115, "forward"), (11.3, down, 77, "forward"), (12.0, up, 82, "forward"),
              (12.5, up, 24, "forward")]
    write_csv(run / "link.csv", [{"timestamp": t, "direction": d, "length": n, "action": a,
                                  "queue_delay_ms": 0} for t, d, n, a in frames])

    def at(link_s: float) -> str:
        sec = link_s + lost_fraction
        return f"2026-10-21T01:00:{sec:06.3f}+00:00"

    write_csv(run / "server.csv", [
        {"trial": 0, "event": "start", "utc": at(0.0), "t_s": 0, "pid": 1, "rc": "", "note": ""},
        {"trial": 0, "event": "ready", "utc": at(0.02), "t_s": 0, "pid": 1, "rc": "", "note": ""},
        {"trial": 0, "event": "stop", "utc": at(10.03), "t_s": 0, "pid": 1, "rc": -15, "note": ""},
        {"trial": 1, "event": "ready", "utc": at(10.05), "t_s": 0, "pid": 2, "rc": "", "note": ""},
        {"trial": 1, "event": "stop", "utc": at(12.53), "t_s": 0, "pid": 2, "rc": -15, "note": ""}])
    base = {"run_id": "R", "cell": "a", "profile": "leo_narrow", "rto_ms": 1000, "retrans_rn": 3, "cookie": "off",
            "handshake_ms": 8000.0, "retransmissions": 0, "timeouts": 1}
    write_csv(run / "e2.csv", [{**base, "trial": 0, "result": "ok"}, {**base, "trial": 1, "result": "app_timeout"}])
    return run


@pytest.mark.parametrize("lost_fraction", [0.0, 0.4, 0.95])
def test_trials_are_cut_in_the_silence_after_each_stop(tmp_path, lost_fraction):
    rows, frac = e2_link.run_rows(make_run(tmp_path, lost_fraction))
    assert frac == pytest.approx(max(lost_fraction + 0.03 - 0.02, 0.0), abs=1e-6)
    r0, r1 = rows
    assert (r0["link_up"], r0["link_down"], r0["link_drops"], r0["finished_up"]) == (4, 2, 1, 3)
    assert (r1["link_up"], r1["link_down"], r1["finished_up"], r1["result"]) == (3, 1, 1, "app_timeout")
    assert r0["pass_t_s"] == "1.0" and r0["rate_bps"] == "2447"  # 2400 + (4263 - 2400) / 40


def test_a_shared_server_run_is_refused(tmp_path):
    run = make_run(tmp_path)
    (run / "server.csv").unlink()
    with pytest.raises(ValueError, match="shared server"):
        e2_link.run_rows(run)


def test_main_writes_csv_and_md(tmp_path):
    run = make_run(tmp_path)
    assert e2_link.main(["--run", str(run), "--out-dir", str(tmp_path / "out")]) == 0
    md = (tmp_path / "out" / "e2_link.md").read_text()
    assert ("| R | a | leo_narrow | 1000 | 3 | off | off | 1/2 | 8.0 (8.0-8.0) | 3.5 / 1.5 | 2, 3 | 0, 0 | 1 "
            "| 0.5, 1 | 0.5 | 1, 1 | 0 |") in md
    assert len((tmp_path / "out" / "e2_link.csv").read_text().splitlines()) == 3


def test_runs_with_trial_markers_are_cut_at_the_markers(tmp_path):
    """Stage 9: link.csv carries the client's trial markers; no server.csv timing needed."""
    run = make_run(tmp_path)
    (run / "server.csv").unlink()
    up, down = "mcu_to_ground", "ground_to_mcu"
    frames = [(0.5, up, 14, "trial_start"), (1.0, up, 115, "forward"), (1.2, down, 77, "forward"),
              (1.3, up, 82, "forward"), (1.4, up, 82, "crc_drop"), (5.0, up, 14, "trial_start"),
              (5.1, down, 40, "flushed"), (5.2, up, 82, "drop"), (6.0, up, 14, "trial_end")]
    write_csv(run / "link.csv", [{"timestamp": t, "direction": d, "length": n, "action": a,
                                  "queue_delay_ms": ""} for t, d, n, a in frames])
    (run / "link_trials.csv").write_text("trial,pass_phase_s,rate_bps\n0,0.000,2400.0\n1,0.000,2400.0\n")
    rows, frac = e2_link.run_rows(run)
    assert frac == 0.0
    r0, r1 = rows
    assert (r0["link_up"], r0["link_down"], r0["finished_up"], r0["link_drops"]) == (2, 1, 1, 0)
    assert (r1["link_up"], r1["link_down"], r1["link_drops"], r1["rate_bps"], r1["pass_phase_s"]) == (
        1, 0, 1, "2400", "0.000")


def test_retransmission_window_columns(tmp_path):
    """Finished copies that answer a server ACK, copies per server message, queue-full drops (2026-10-22)."""
    run = make_run(tmp_path)
    (run / "server.csv").unlink()
    up, down = "mcu_to_ground", "ground_to_mcu"
    # one trial, MTU 256, RTO 5 s: the server's flight (256, 256, 100) twice, the second 256 of the
    # second copy dropped on a full queue; an ACK that waited 1 s in the queue reaches the client at
    # 3.0 s and is answered at 3.2 s; the client's timer copy at 9.0 s answers nothing
    frames = [(0.5, up, 14, "trial_start", ""), (1.0, down, 256, "forward", 0), (1.1, down, 256, "forward", 0),
              (1.2, down, 100, "forward", 0), (1.5, down, 256, "forward", 0), (1.6, down, 256, "drop_queue_full", ""),
              (1.7, down, 100, "forward", 0), (2.0, down, 40, "forward", 1000), (3.2, up, 82, "forward", 0),
              (9.0, up, 82, "forward", 0), (9.5, up, 14, "trial_end", "")]
    write_csv(run / "link.csv", [{"timestamp": t, "direction": d, "length": n, "action": a,
                                  "queue_delay_ms": q} for t, d, n, a, q in frames])
    (run / "link_trials.csv").write_text("trial,pass_phase_s,rate_bps\n0,0.000,2400.0\n")
    base = {"run_id": "R", "cell": "b", "profile": "leo_narrow", "rto_ms": 5000, "retrans_rn": 3, "cookie": "on",
            "mtu": 256, "handshake_ms": 8000.0, "retransmissions": 1, "timeouts": 1}
    write_csv(run / "e2.csv", [{**base, "trial": 0, "result": "ok"}])
    (r,), _ = e2_link.run_rows(run)
    assert (r["finished_up"], r["finished_after_ack"], r["ack_down"]) == (2, 1, 1)
    assert (r["server_msg_copies"], r["queue_drops"]) == ("2", 1)


def test_recorded_profile_falls_back_to_the_bundled_file_with_the_same_hash():
    """A run recorded on the laptop names /home/user/...: elsewhere (CI) the bundled profile is used if its hash matches."""
    import hashlib
    from emulator.profile import PROFILES_DIR
    sha = hashlib.sha256((PROFILES_DIR / "ideal.yaml").read_bytes()).hexdigest()
    meta = {"profile_path": "/nonexistent/emulator/profiles/ideal.yaml", "profile_name": "ideal", "profile_sha256": sha}
    assert e2_link.recorded_profile(meta).source_sha256 == sha
    with pytest.raises(ValueError, match="not the run's"):
        e2_link.recorded_profile({**meta, "profile_sha256": "0" * 64})
