"""orchestrator.e2_capture / e2_summary: the client's lines to E2 rows, the documented
schema, the one-table summary."""

from __future__ import annotations

import csv
import re
import time
from pathlib import Path

import pytest

from orchestrator import e2_capture, e2_summary
from tests import needs


@pytest.fixture(autouse=True)
def _made_up_firmware_ids_are_not_qualified(monkeypatch):
    """Tests here build rows with made-up firmware ids ("f", "abc"). In the development repository git answers that
    such an id descends from nothing, so the row is unqualified; in a tree without that history the qualified-at table
    raises NotInTable for an id it does not hold (the guard for real runs). Give a made-up id the development answer;
    a real id still goes through the table, and its absence still raises outside these tests."""
    from orchestrator import qualified_at as qa
    real = e2_summary._qualified_since

    def since(fw: str, since_: str, crypto: str) -> bool:
        try:
            return real(fw, since_, crypto)
        except qa.NotInTable:
            assert not re.fullmatch(r"[0-9a-f]{7,}", fw.split("-")[0]), f"a real firmware id missing from the table: {fw}"
            return False
    monkeypatch.setattr(e2_summary, "_qualified_since", since)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DOC = ROOT / "orchestrator" / "schema.md"
CLIENT_C = ROOT / "firmware" / "e2_client" / "e2_client.c"

RAW_HEAD = ("e2_raw_schema,board,fw,lib,lib_commit,cell,kex,auth,mtu,seed,trial,counter,result,err,total,handshake,"
            "app,flights,bytes_up,bytes_down,datagrams_up,datagrams_down,records_up,records_down,app_bytes_up,"
            "app_bytes_down,timeouts,retx_rounds,retx_datagrams,retx_bytes,rx_dropped,rx_overruns,flight_overflow,"
            "peak_stack,stack_saturated,peak_heap,heap_allocs,heap_failures,hs_result,app_result,app_retries,"
            "rx_crc_dropped")
RAW_HEAD_V1 = RAW_HEAD.rsplit(",hs_result", 1)[0]


def raw_row(trial: int, handshake: int, result: str = "ok", flights: int = 2, v1: bool = False) -> str:
    base = (f"{1 if v1 else 2},l552zeq,abc,wolfssl,v5.9.4-stable-3c5eead44904,a,X25519MLKEM768,p256,1400,"
            f"{1 + trial},{trial},dwt_cyccnt,{result},0,{handshake * 2},{handshake},1100000,{flights},1335,2000,1,2,"
            f"1,3,86,86,0,0,0,0,0,0,0,3000,0,40000,900,0")
    if v1:
        return base
    app = {"ok": "ok", "app_timeout": "timeout"}.get(result, "none")
    return base + f",{'hs_fail' if result == 'hs_fail' else 'ok'},{app},{1 if result == 'app_timeout' else 0},0"


def log(trials: int = 2, end: bool = True) -> str:
    lines = ["noise before the banner\x00", "#e2_client,board=l552zeq,fw=abc,wolfssl=5.9.4,cell=a,clock_hz=110000000",
             RAW_HEAD, "#flight_header,trial,idx,phase,dir,datagrams,bytes,records,t_first,t_last"]
    for t in range(trials):
        lines += [f"#flight,{t},0,hs,up,1,1335,1,0,0", f"#flight,{t},1,hs,down,2,2000,3,55000000,{110000000 + t}",
                  f"#flight,{t},2,app,up,1,86,1,120000000,120000000"]
        lines.append(raw_row(t, 110_000_000 * (t + 1)))
    if end:
        lines.append("#end,0")
    return "\r\n".join(lines) + "\r\n"


def doc_block(after: str) -> list[str]:
    text = SCHEMA_DOC.read_text(encoding="utf-8")
    section = text.split("## E2 rows", 1)[1]
    m = re.search(after + r"\s*```\s*\n(.+?)\n```", section, re.S)
    assert m, after
    return m.group(1).strip().splitlines()


def test_documented_header_is_the_writers():
    assert doc_block("Header line:")[0].split(",") == e2_capture.COLUMNS


def test_documented_raw_header_is_the_clients():
    c = CLIENT_C.read_text()
    m = re.search(r"static const char raw_header\[\] =\s*((?:\"[^\"]*\"\s*)+);", c)
    assert m
    in_c = "".join(re.findall(r"\"([^\"]*)\"", m.group(1)))
    assert in_c == RAW_HEAD
    assert doc_block(r"VCP; the host build prints them on stdout:")[1] == RAW_HEAD


def test_parse_log_reads_banner_rows_flights_and_end():
    p = e2_capture.parse_log(log())
    assert p["banner"]["cell"] == "a" and p["banner"]["clock_hz"] == "110000000"
    assert [r["trial"] for r in p["rows"]] == ["0", "1"] and p["end"] == 0 and not p["errors"]
    assert len(p["flights"]) == 6 and p["flights"][1]["datagrams"] == "2"


def test_banner_behind_a_stale_vcp_tail_is_found():
    # the board run after a prim run: the VCP held "#p" ahead of the banner
    text = "#prim,asm,mldsa65_verify,9,dwt_cyccnt,3767379,0,ok\n#p" + log()
    p = e2_capture.parse_log(text)
    assert p["banner"]["cell"] == "a" and len(p["rows"]) == 2


def test_partial_log_has_no_end_and_bad_rows_are_reported():
    text = log(trials=1, end=False) + raw_row(1, 5)[:-6] + "\n"
    p = e2_capture.parse_log(text)
    assert p["end"] is None and len(p["rows"]) == 1 and len(p["errors"]) == 1


def test_rows_convert_counts_with_the_measured_clock():
    p = e2_capture.parse_log(log())
    rows, flights = e2_capture.e2_rows(p, "run1", "ideal", "7", 110_000_000.0, {"flash": 270000, "static_ram": 13000})
    r0, r1 = rows
    assert r0["handshake_ms"] == "1000.000" and r1["handshake_ms"] == "2000.000"
    assert r0["total_ms"] == "2000.000" and r0["app_ms"] == "10.000"
    assert r0["fragments"] == 4 and r0["retransmissions"] == "0" and r0["link_seed"] == "7"
    assert (r0["crypto"], r0["cookie"], r0["round_trips"]) == ("generic", "on", 1)
    assert (r0["flash"], r0["static_ram"], r0["profile"], r0["run_id"]) == (270000, 13000, "ideal", "run1")
    assert set(r0) == set(e2_capture.COLUMNS)
    assert flights[1]["t_first_ms"] == "500.000" and set(flights[0]) == set(e2_capture.FLIGHT_COLUMNS)
    assert r0["throttle"] == "off"  # images before 2026-10-25 printed no throttle: all NO_ASN_TIME
    p = e2_capture.parse_log(log().replace("clock_hz=110000000", "clock_hz=110000000,throttle=on"))
    assert e2_capture.e2_rows(p, "run1", "ideal", "7", 110_000_000.0, None)[0][0]["throttle"] == "on"


def test_host_counter_is_nanoseconds_whatever_clock_is_given():
    text = log().replace("dwt_cyccnt", "clock_monotonic_ns")
    rows, _ = e2_capture.e2_rows(e2_capture.parse_log(text), "r", "ideal", "", 110e6, None)
    assert rows[0]["handshake_ms"] == "110.000" and rows[0]["clock_hz"] == "1000000000"


def test_main_writes_files_and_flags_partial(tmp_path):
    (tmp_path / "vcp.log").write_text(log(trials=2))
    assert e2_capture.main(["--log", str(tmp_path / "vcp.log"), "--run-dir", str(tmp_path), "--profile", "ideal",
                            "--clock-hz", "110e6", "--trials", "2"]) == 0
    with (tmp_path / "e2.csv").open() as fh:
        assert next(csv.reader(fh)) == e2_capture.COLUMNS
    assert e2_capture.main(["--log", str(tmp_path / "vcp.log"), "--run-dir", str(tmp_path), "--profile", "ideal",
                            "--clock-hz", "110e6", "--trials", "5"]) == 1
    (tmp_path / "empty.log").write_text("garbage\n")
    assert e2_capture.main(["--log", str(tmp_path / "empty.log"), "--run-dir", str(tmp_path / "x"),
                            "--profile", "ideal", "--clock-hz", "1"]) == 2


BOARD_ELF = ROOT / "build" / "e2_client" / "l552zeq-cella-asm-thr" / "e2_client_l552zeq.elf"  # the default image (CRYPTO=asm, THROTTLE=on)


@pytest.mark.skipif(not BOARD_ELF.exists(), reason="board image not built (make -C firmware/e2_client BOARD=l552zeq CELL=a)")
def test_footprint_of_the_board_image():
    fp = e2_capture.footprint(BOARD_ELF, BOARD_ELF.with_suffix(".map"))
    parts = fp["flash_by_origin"]
    assert 150_000 < fp["flash"] < 512 * 1024 and 4_000 < fp["static_ram"] < 64 * 1024
    assert parts["wolfssl"] > 0.8 * fp["flash"]
    # The map lists mergeable strings before the linker merges them: the split overshoots a little.
    assert 0 <= sum(parts.values()) - fp["flash"] < 0.01 * fp["flash"]


def write_run(d: Path, cell: str, profile: str, hs_ms: list[float], flights: list[list[tuple[str, int]]],
              results: list[str] | None = None) -> Path:
    d.mkdir(parents=True)
    rows, frows = [], []
    for t, ms in enumerate(hs_ms):
        rows.append({c: "" for c in e2_capture.COLUMNS} | {
            "e2_schema": 1, "run_id": d.name, "cell": cell, "profile": profile, "seed": 1 + t, "trial": t,
            "result": (results or ["ok"] * len(hs_ms))[t], "handshake_ms": ms, "flights": len(flights[t]),
            "bytes_up": sum(b for di, b in flights[t] if di == "up"),
            "bytes_down": sum(b for di, b in flights[t] if di == "down"), "datagrams_up": 2, "datagrams_down": 5,
            "fragments": 9, "retransmissions": 0, "timeouts": 0, "peak_stack": 3000 + t, "peak_heap": 40000 - t,
            "flash": 270000, "static_ram": 13000, "board": "l552zeq", "fw": "f", "lib_commit": "w", "kex": "K",
            "auth": "A", "mtu": 1400})
        for i, (di, b) in enumerate(flights[t]):
            frows.append({"run_id": d.name, "cell": cell, "profile": profile, "trial": t, "idx": i, "phase": "hs",
                          "dir": di, "datagrams": 1, "bytes": b, "records": 1, "t_first_ms": 0, "t_last_ms": 0})
    e2_capture.write_csv(d / "e2.csv", e2_capture.COLUMNS, rows)
    e2_capture.write_csv(d / "e2_flights.csv", e2_capture.FLIGHT_COLUMNS, frows)
    return d / "e2.csv"


def test_summary_medians_flight_bytes_and_maxima(tmp_path):
    fl = [("up", 1335), ("down", 168), ("up", 1451), ("down", 1939)]
    a = write_run(tmp_path / "ra", "a", "ideal", [100.0, 120.0, 110.0], [fl, fl, [(d, b + 2) for d, b in fl]])
    lossy = write_run(tmp_path / "rl", "a", "leo_narrow", [9000.0, 12000.0], [fl, fl + [("up", 82)]],
                      results=["ok", "hs_fail"])
    rows = e2_summary.summarise([a, lossy])
    ideal = next(r for r in rows if r["profile"] == "ideal")
    assert ideal["handshake_ms_median"] == "110.0" and ideal["ok"] == 3
    assert ideal["flight_bytes"] == "1335u 168d 1451u 1939d"
    assert ideal["peak_stack"] == 3002 and ideal["peak_heap"] == 40000
    leo = next(r for r in rows if r["profile"] == "leo_narrow")
    assert leo["ok"] == 1 and leo["handshake_ms_median"] == "9000.0" and leo["flight_bytes"] == "1335u 168d 1451u 1939d"
    two = write_run(tmp_path / "rv", "b", "leo_narrow", [1.0, 2.0], [fl, fl + [("up", 82)]])
    assert next(r for r in e2_summary.summarise([two]))["flight_bytes"] == "varies"


def test_summary_refuses_two_runs_of_one_group(tmp_path):
    fl = [("up", 1), ("down", 2)]
    a = write_run(tmp_path / "r1", "a", "ideal", [1.0], [fl])
    b = write_run(tmp_path / "r2", "a", "ideal", [2.0], [fl])
    with pytest.raises(SystemExit, match="same group"):
        e2_summary.summarise([a, b])


def test_a_campaign_run_supersedes_a_plain_run_of_its_group(tmp_path):
    """e2_main repeats the spike's settings: its run is taken, the spike's goes to the appendix (2026-10-22)."""
    import json

    fl = [("up", 1), ("down", 2)]
    plain = write_run(tmp_path / "spike", "a", "ideal", [1.0], [fl])
    camp = write_run(tmp_path / "C-0000", "a", "ideal", [2.0, 4.0], [fl, fl])
    camp.with_name("manifest.json").write_text(json.dumps({"campaign": {"campaign": "C", "run_id": "C-0000"}}))
    for order in ([plain, camp], [camp, plain]):
        excluded: list[dict[str, object]] = []
        (row,) = e2_summary.summarise(order, excluded)
        assert row["trials"] == 2 and row["handshake_ms_median"] == "3.0"
        assert [(e["run_id"], e["reason"]) for e in excluded] == [("spike", "superseded by C-0000")]
    other = write_run(tmp_path / "C-0001", "a", "ideal", [5.0], [fl])
    other.with_name("manifest.json").write_text(json.dumps({"campaign": {"campaign": "C", "run_id": "C-0001"}}))
    with pytest.raises(SystemExit, match="same group"):
        e2_summary.summarise([camp, other])


def test_two_campaigns_repeating_a_setting_keep_one_group_each(tmp_path):
    """Two campaigns repeat a setting: one row per campaign; a plain run of
    the same settings is superseded."""
    import json

    fl = [("up", 1), ("down", 2)]
    runs = []
    for name, ms in (("T", 1.0), ("S", 2.0)):
        e2 = write_run(tmp_path / f"{name}-0000", "a", "leo_narrow", [ms], [fl])
        e2.with_name("manifest.json").write_text(json.dumps({"campaign": {"campaign": name, "run_id": f"{name}-0000"}}))
        runs.append(e2)
    plain = write_run(tmp_path / "plain", "a", "leo_narrow", [3.0], [fl])
    excluded: list[dict[str, object]] = []
    rows = e2_summary.summarise(runs + [plain], excluded)
    assert sorted((r["campaign"], r["handshake_ms_median"]) for r in rows) == [("S", "2.0"), ("T", "1.0")]
    assert [(e["run_id"], e["reason"]) for e in excluded] == [("plain", "superseded by S-0000")]


def test_untagged_trials_of_a_campaign_run_take_its_planned_tags(tmp_path, monkeypatch):
    """Segments recovered before 4cf829a lost their tags (e2_main_mldsa 0008-0011): the campaign file has them."""
    import hashlib
    import json

    needs.inputs("campaigns/e2_main_mldsa.yaml")
    raw = (ROOT / "campaigns" / "e2_main_mldsa.yaml").read_bytes()
    monkeypatch.setattr(e2_summary, "campaign_file", lambda commit, name, *_: raw)
    e2_summary.planned_tags.cache_clear()
    fl = [("up", 1), ("down", 2)]
    rows = []
    for i, cell in ((8, "c"), (0, "b")):  # run 8: window-3 control, rn3_control; run 0: untagged primary
        e2 = write_run(tmp_path / f"e2_main_mldsa-9589961-{i:04d}", cell, "leo_narrow", [1.0], [fl])
        e2.with_name("manifest.json").write_text(json.dumps({"campaign": {
            "campaign": "e2_main_mldsa", "commit": "9589961", "file_sha256": hashlib.sha256(raw).hexdigest(),
            "run_id": f"e2_main_mldsa-9589961-{i:04d}"}}))
        rows.append(e2)
    assert {r["cell"]: r["tags"] for r in e2_summary.summarise(rows)} == {"c": "rn3_control", "b": ""}
    monkeypatch.setattr(e2_summary, "campaign_file", lambda commit, name, *_: raw + b"\n")
    e2_summary.planned_tags.cache_clear()
    with pytest.raises(SystemExit, match="not the file its runs recorded"):
        e2_summary.summarise(rows[:1])


def test_summary_main_writes_three_files(tmp_path):
    a = write_run(tmp_path / "r1", "a", "ideal", [1.0], [[("up", 1), ("down", 2)]])
    assert e2_summary.main(["--e2", str(a), "--out-dir", str(tmp_path / "out")]) == 0
    md = (tmp_path / "out" / "e2_summary.md").read_text()
    assert "| a | K | A | ideal (MTU 1400) |  | generic | on | 1000 | 3 | shared |  | example | 1000 | 3 | continuous | off | " + e2_summary.qualified({"crypto": "generic", "server_impl": "example", "tags": ""}) \
        + " |  | 1/1 | 1/1 | 1/1 |" in md
    assert (tmp_path / "out" / "e2_summary.json").exists() and (tmp_path / "out" / "e2_summary.csv").exists()


def test_summary_groups_by_baud_from_the_banner(tmp_path):
    fl = [("up", 1), ("down", 2)]
    a = write_run(tmp_path / "r1", "a", "ideal", [1.0], [fl])
    b = write_run(tmp_path / "r2", "a", "ideal", [2.0], [fl])
    (tmp_path / "r1" / "e2.json").write_text('{"banner": {"baud": "921600"}}')
    (tmp_path / "r2" / "e2.json").write_text('{"banner": {"baud": "115200"}}')
    rows = e2_summary.summarise([a, b])
    assert sorted(r["baud"] for r in rows) == ["115200", "921600"]


def test_crypto_from_banner_cookie_from_caller_round_trips_from_flights():
    p = e2_capture.parse_log(log().replace("cell=a,", "crypto=asm,cell=a,"))
    rows, _ = e2_capture.e2_rows(p, "r", "ideal", "", 110e6, None, cookie="off")
    assert (rows[0]["crypto"], rows[0]["cookie"], rows[0]["round_trips"]) == ("asm", "off", 1)
    seq = [("hs", "up"), ("hs", "down"), ("hs", "up"), ("hs", "down"), ("hs", "down"), ("hs", "up"), ("hs", "down"),
           ("app", "up"), ("app", "down")]
    fl = [{"trial": "0", "phase": ph, "dir": d} for ph, d in seq] + [{"trial": "1", "phase": "hs", "dir": "up"}]
    assert e2_capture.round_trips(fl, "0") == 3 and e2_capture.round_trips(fl, "1") == 0


def test_prim_parse_and_compare(tmp_path):
    from orchestrator import e2_prim
    gen = "#prim_header,...\n" + "".join(f"#prim,generic,x25519_shared,{i},dwt_cyccnt,{51_000_000 + i},0,ok\n"
                                         for i in range(3)) + "#end,0\n"
    asm = "".join(f"#prim,asm,x25519_shared,{i},dwt_cyccnt,{1_100_000 + i},0,ok\n" for i in range(3)) + \
        "#prim,asm,p256_verify,0,dwt_cyccnt,5,-1,fail\n#end,1\n"
    for name, text in (("g", gen), ("a", asm)):
        (tmp_path / f"{name}.log").write_text(text)
    assert e2_prim.main(["--log", str(tmp_path / "g.log"), "--out", str(tmp_path / "g.csv"), "--clock-hz", "110e6"]) == 0
    assert e2_prim.main(["--log", str(tmp_path / "a.log"), "--out", str(tmp_path / "a.csv"), "--clock-hz", "110e6"]) == 1
    variants, rows = e2_prim.compare([tmp_path / "g.csv", tmp_path / "a.csv"])
    assert variants == ["generic", "asm"]
    (row,) = rows  # the failed p256 row is not compared
    assert row["generic_ms"] == "463.636" and row["ratio"] == "46.36"


def test_raw_v1_logs_still_parse_and_get_split_results():
    lines = ["#e2_client,board=l552zeq,fw=abc,cell=a", RAW_HEAD_V1, raw_row(0, 1000, v1=True),
             raw_row(1, 1000, "app_timeout", v1=True), raw_row(2, 1000, "hs_fail", v1=True), "#end,2"]
    parsed = e2_capture.parse_log("\n".join(lines))
    rows, _ = e2_capture.e2_rows(parsed, "R", "ideal", "1", 110e6, None)
    assert [(r["hs_result"], r["app_result"], r["app_retries"]) for r in rows] == [
        ("ok", "ok", "0"), ("ok", "timeout", "0"), ("hs_fail", "none", "0")]
    assert rows[0]["crc_drop_down"] == "" and rows[0]["rate_bps_start"] == ""


def test_v2_rows_and_link_trials_fill_the_prompt9_columns(tmp_path):
    lt = tmp_path / "link_trials.csv"
    lt.write_text("trial,t_s,pass_phase_s,rate_bps,delay_ms,p_loss_good,p_loss_bad,mode,loss_seed,up_frames,"
                  "up_forward,up_drop,up_crc_drop,down_frames,down_forward,down_drop,flushed,crc_drop_down,end\n"
                  "1,5.0,0.000,2400.0,8.000,0.038,0.5,restart,1:1,10,9,0,1,8,8,0,0,0,next_trial\n")
    parsed = e2_capture.parse_log(log(trials=2))
    rows, _ = e2_capture.e2_rows(parsed, "R", "leo_narrow", "1", 110e6, None,
                                 link_trials=e2_capture.read_link_trials(lt))
    assert (rows[1]["rate_bps_start"], rows[1]["pass_phase_s"], rows[1]["crc_drop_up"], rows[1]["loss_seed"],
            rows[1]["trial_phase"]) == ("2400.0", "0.000", "1", "1:1", "restart")
    assert (rows[1]["hs_result"], rows[1]["app_result"], rows[1]["crc_drop_down"]) == ("ok", "ok", "0")
    assert rows[0]["rate_bps_start"] == ""


def test_summary_excludes_invalid_runs_and_counts_completed_handshakes(tmp_path):
    """The handshake median covers every completed handshake;
    a run marked invalid in the ledger is listed, not summarised."""
    good, bad = tmp_path / "good", tmp_path / "bad"
    for d in (good, bad):
        d.mkdir()
        p = e2_capture.parse_log(log(trials=3))
        rows, flights = e2_capture.e2_rows(p, d.name, "leo_narrow", "1", 110e6, None)
        rows[2]["result"], rows[2]["hs_result"], rows[2]["app_result"] = "app_timeout", "ok", "timeout"
        e2_capture.write_csv(d / "e2.csv", e2_capture.COLUMNS, rows)
        e2_capture.write_csv(d / "e2_flights.csv", e2_capture.FLIGHT_COLUMNS, flights)
    (bad / "e2.csv").write_text((bad / "e2.csv").read_text().replace(",leo_narrow,", ",leo_broad,"))
    ledger = {"bad": {"run_id": "bad", "valid": "false", "reason": "pre-CRC", "tags": "truncated"}}
    excluded: list = []
    (g,) = e2_summary.summarise([good / "e2.csv", bad / "e2.csv"], excluded, ledger)
    assert (g["ok"], g["hs_ok"], g["app_ok"]) == (2, 3, 2)
    assert g["handshake_ms_median"] == "2000.0" and g["handshake_ms_max"] == "3000.0"  # trial 2 counted
    assert excluded == [{"run_id": "bad", "cell": "a", "profile": "leo_broad", "throttle": "off", "trials": 3, "tags": "truncated",
                         "reason": "pre-CRC"}]
    md = e2_summary.markdown([g], excluded)
    assert "## Appendix: excluded runs" in md and "| bad | a | leo_broad | off | 3 | truncated | pre-CRC |" in md


FAULT_RUN = ROOT / "data/raw/e2/l552zeq/wolfssl/3c5eead44904/smoke-10b58bf-0002-s00"


@pytest.mark.skipif(not FAULT_RUN.exists(), reason="allowed-skip: the stage 10b FTDI-loss segment is not in this checkout")
def test_a_link_fault_keeps_only_trials_whose_link_record_closed(tmp_path):
    # The FTDI was detached mid trial 1 (stage 10b): the emulator died, trials 1 and 2 then
    # failed over a dead link (hs_fail after ~127 s); only trial 0's link record closed.
    import json
    import shutil
    for f in ("vcp.log", "link_trials.csv", "server.csv", "server_t00.log", "server_t01.log", "server_t02.log"):
        shutil.copy(FAULT_RUN / f, tmp_path / f)
    args = ["--log", str(tmp_path / "vcp.log"), "--run-dir", str(tmp_path), "--profile", "leo_narrow",
            "--link-seed", "1", "--clock-hz", "110201800", "--trials", "3", "--server-log", str(tmp_path / "server.csv")]
    assert e2_capture.main(args) == 0  # the board itself reported all three
    assert [r["result"] for r in csv.DictReader((tmp_path / "e2.csv").open())] == ["ok", "hs_fail", "hs_fail"]
    assert e2_capture.main(args + ["--link-fault"]) == 1  # partial
    assert [r["trial"] for r in csv.DictReader((tmp_path / "e2.csv").open())] == ["0"]
    assert {r["trial"] for r in csv.DictReader((tmp_path / "e2_flights.csv").open())} == {"0"}
    summary = json.loads((tmp_path / "e2.json").read_text())
    assert summary["link_fault"] and summary["dropped_trials"] == ["1", "2"] and not summary["complete"]


def test_a_stack_qualified_after_the_fact_counts_only_for_runs_from_its_commit():
    """docs/qualification/wolfssl.md: qualified_since keeps every earlier E2 run qualified: no."""
    since = e2_summary._registry().libraries["wolfssl"]["impls"]["asm"].get("qualified_since")
    if not since:
        pytest.skip("allowed-skip: the wolfSSL client has no qualified_since")
    needs.history("a5837dd6efda")
    row = {"crypto": "asm", "server_impl": "e2_server", "tags": ""}
    assert e2_summary.qualified(row | {"fw": "a5837dd6efda"}) == "no"  # e2_main, before the qualification
    assert e2_summary.qualified(row | {"fw": since}) == "yes"
    assert e2_summary.qualified(row | {"fw": since, "tags": "unqualified"}) == "no"



def test_smark_lines_are_parsed_and_bad_ones_reported():
    """E3 session events (#smark, stage 16)."""
    text = log(trials=1, end=False) + ("#tmark,0,1100,2200000,2300000\r\n"
                                       "#smark,0,echo,1,1100000000,1100200000,ok,0,0\r\n"
                                       "#smark,0,key_update,0,3300000000,3300400000,ok,0,0\r\n"
                                       "#smark,0,end,0,6600000000,6600000000,ok,0,0\r\n"
                                       "#smark,0,nap,0,1,1,ok,0,0\r\n#end,0\r\n")
    p = e2_capture.parse_log(text)
    assert [(s["kind"], s["start"]) for s in p["smarks"]] == [("echo", "1100000000"), ("key_update", "3300000000"),
                                                              ("end", "6600000000")]
    assert len(p["errors"]) == 1 and "#smark" in p["errors"][0]


def test_stop1_lines_are_parsed():
    """E3b: the IDLE=stop1 image's #stop1_cfg line and per-trial #stop1 counts."""
    text = log(trials=1, end=False) + ("#stop1_cfg,hz_lse=110184000,baud_actual=914285,tick_lse=164\r\n"
                                       "#stop1,0,12000,11800,3,960000,1600,1966080\r\n#stop1,0,x\r\n#end,0\r\n")
    p = e2_capture.parse_log(text)
    assert p["stop1_cfg"]["hz_lse"] == "110184000"
    assert p["stop1"] == [{"trial": "0", "stops": "12000", "timer_wakes": "11800", "wfi": "3",
                           "relock_cycles_hsi": "960000", "relock_cycles_hsi_max": "1600", "slept_ticks": "1966080"}]
    assert len(p["errors"]) == 1


def test_temp_lines_are_parsed():
    """The die temperature after each trial (#temp, tenths of a degree; 2026-11-02)."""
    p = e2_capture.parse_log(log(trials=1, end=False) + "#temp,0,312\r\n#temp,1,-5\r\n#temp,x\r\n#end,0\r\n")
    assert p["temps"] == {"0": "312", "1": "-5"} and len(p["errors"]) == 1


def test_e4mark_lines_are_parsed():
    """E4's per-trial delivery and verification marks (#e4mark, stage 17)."""
    line = "#e4mark,0,lms,1000,2000,2100,18700000,valid,52,1,53,65536,1456,1331\r\n"
    p = e2_capture.parse_log(log(trials=1, end=False) + line + "#e4mark,0,lms,x\r\n#end,0\r\n")
    assert p["e4marks"][0]["result"] == "valid" and p["e4marks"][0]["repeats"] == "1" and len(p["errors"]) == 1


def test_a_run_whose_emulator_ran_other_passes_than_asked_is_caught(tmp_path):
    """E4 resume (2026-11-03, the ground's review of ffe1b975): the remote ground's command once lacked the pass
    option; e2_run.sh now marks a run invalid when link.csv.meta.json's passes differ from what it asked for."""
    import json as _json
    from orchestrator.e2_capture import passes_mismatch
    m = tmp_path / "link.csv.meta.json"
    m.write_text(_json.dumps({"seed": 1}))
    assert passes_mismatch(m, None) is None
    assert "ran 1" in passes_mismatch(m, "5")
    m.write_text(_json.dumps({"passes": 2, "pass_gap_s": 5.0}))
    assert passes_mismatch(m, "5") is None and "gap" in passes_mismatch(m, "4")
    assert "ran 2" in passes_mismatch(m, None)
    assert "unreadable" in passes_mismatch(tmp_path / "none.json", "5") and passes_mismatch(tmp_path / "none.json", None) is None


def test_every_ground_command_in_e2_run_carries_the_pass_option():
    """The three emulator invocations in scripts/e2_run.sh (the laptop's, its GROUND_CMDS record, and the remote
    ground's e2_ground line) each carry the pass option, so a resume run cannot run single-pass on any ground."""
    src = (ROOT / "scripts" / "e2_run.sh").read_text()
    laptop = src.split('--serial "$FTDI_TTY"', 1)[1].split("& PIDS+=", 1)[0]
    record = src.split('--command "python -m emulator', 1)[1].split('")', 1)[0]
    remote = src.split('REMOTE="', 1)[1].split("FIFO=", 1)[0]
    assert "$PASSARGS" in laptop and "$PASSARGS" in record
    assert "${E4_RESUME_GAP_S:+--pass-gap-s $E4_RESUME_GAP_S}" in remote


def test_a_run_whose_emulator_ran_another_profile_or_framing_is_caught(tmp_path):
    """Stage 18: e2_run.sh marks a run invalid when link.csv.meta.json's profile hash differs from this checkout's
    profile, or its framing section is present for a plain profile / absent for a framing one."""
    import json as _json
    from emulator import load_profile
    from orchestrator.e2_capture import framing_mismatch
    needs.inputs("emulator/profiles/ccsds_tctm_narrow.yaml")
    m = tmp_path / "link.csv.meta.json"
    cc = load_profile("ccsds_tctm_narrow")
    plain = load_profile("leo_narrow")
    m.write_text(_json.dumps({"profile_name": "ccsds_tctm_narrow", "profile_sha256": cc.source_sha256, "framing": {}}))
    assert framing_mismatch(m, "ccsds_tctm_narrow") is None
    m.write_text(_json.dumps({"profile_name": "ccsds_tctm_narrow", "profile_sha256": cc.source_sha256}))
    assert "has none" in framing_mismatch(m, "ccsds_tctm_narrow")
    m.write_text(_json.dumps({"profile_name": "ccsds_tctm_narrow", "profile_sha256": "0" * 64, "framing": {}}))
    assert "sha256" in framing_mismatch(m, "ccsds_tctm_narrow")
    m.write_text(_json.dumps({"profile_name": "leo_narrow", "profile_sha256": plain.source_sha256}))
    assert framing_mismatch(m, "leo_narrow") is None
    assert framing_mismatch(tmp_path / "none.json", "leo_narrow") is None
    assert "unreadable" in framing_mismatch(tmp_path / "none.json", "ccsds_tctm_narrow")


def test_ground_fault_classifies_how_the_ground_half_ended(tmp_path):
    """2026-11-16 (the ruling): a non-zero ground exit or a missing link summary is a ground fault unless
    a link fault already explains it; scripts/e2_run.sh then drops trials without a closed link record."""
    import json as _json
    from orchestrator.e2_capture import ground_fault
    meta = tmp_path / "link.csv.meta.json"
    meta.write_text(_json.dumps({"mode": "serial_udp"}))
    missing = tmp_path / "none.json"
    assert ground_fault(0, 0, meta) is None and ground_fault("0", "0", meta) is None
    assert "ground exit 6" in ground_fault(6, 0, meta) and "killed" in ground_fault("6", "0", meta)
    assert ground_fault(7, 0, meta) == "ground exit 7"
    assert "no link summary" in ground_fault(0, 0, missing)
    (tmp_path / "bad.json").write_text("{not json")
    assert "no link summary" in ground_fault(0, 0, tmp_path / "bad.json")
    assert ground_fault(5, 1, missing) is None and ground_fault(6, "1", missing) is None  # the link fault explains it
    assert "unknown" in ground_fault("", 0, meta)


def test_e2_run_acts_on_the_ground_exit_and_the_link_summary():
    """e2_run.sh no longer ignores the ground's exit status, bounds the laptop emulator's stop, and routes a ground
    fault through the link-fault path (e2_capture --link-fault, a partial segment, never a silent success)."""
    s = (Path(__file__).resolve().parents[2] / "scripts" / "e2_run.sh").read_text()
    stop = s.split("stop_ground() {", 1)[1].split("\n}\n", 1)[0]
    assert 'wait "${PIDS[0]}" 2>/dev/null || true; GROUND_RC=7' in stop and "GROUND_RC=6" in stop
    assert 'wait "${PIDS[1]}" 2>/dev/null && GROUND_RC=0 || GROUND_RC=$?' in stop
    assert "from orchestrator.e2_capture import ground_fault" in s
    assert '$([[ $LINK_FAULT -eq 1 || $GROUND_FAULT -eq 1 ]] && echo --link-fault)' in s
    assert s.count("$FAULT_TXT") == 2 and "[[ $RC -eq 0 ]] && RC=6" in s


def test_controller_stops_a_failed_trials_server_at_once_and_caps_the_grace(tmp_path):
    """The late swap (2026-11-05 to 2026-11-16): after a failed trial the controller stops
    its server at once (a failed session never ends by itself); after an ok trial it waits for the session's end at
    most SESSION_END_GRACE_S, well under the client's 1 s gap. Servers whose sessions never end: the worst case."""
    from orchestrator import e2_servers

    class Fake:
        def __init__(self) -> None:
            self.events: list[tuple[str, int, float]] = []
            self.trial = -1

        def start(self, trial: int) -> None:
            self.trial = trial
            self.events.append(("start", trial, time.monotonic()))

        def stop(self, note: str = "") -> None:
            self.events.append(("stop", self.trial, time.monotonic()))

        def session_ended(self) -> bool:
            return False

    lines = ["#e2_client,board=l552zeq,fw=abc,wolfssl=5.9.4,cell=a,clock_hz=110000000", RAW_HEAD,
             raw_row(0, 110_000_000, result="hs_fail"), raw_row(1, 110_000_000, result="ok"),
             raw_row(2, 110_000_000, result="stack_saturated"), "#end,1"]
    live = tmp_path / "vcp.live"
    live.write_text("\r\n".join(lines) + "\r\n")
    fake = Fake()
    t0 = time.monotonic()
    e2_servers.follow(live, fake, trials=3, timeout=10, poll_s=0.01)  # type: ignore[arg-type]
    stops = {trial: t for kind, trial, t in fake.events if kind == "stop"}
    assert stops[0] - t0 < 0.2  # the failed trial: no grace
    g = e2_servers.SESSION_END_GRACE_S
    assert g - 0.05 <= stops[1] - stops[0] < g + 0.3  # ok: the grace
    assert g - 0.05 <= stops[2] - stops[1] < g + 0.3  # stack_saturated is a completed session too (the experimenter's review)
    assert e2_servers.SESSION_END_GRACE_S * e2_servers.GRACE_GAP_FACTOR <= 1.0  # E2_GAP_MS 1000


def test_runner_refuses_e2_when_the_grace_is_not_well_under_the_clients_gap():
    from orchestrator import run
    assert run.client_gap_ms() == 1000 and run.grace_preflight() is None
    assert "not at least 2 x" in run.grace_preflight(gap_ms=1000, grace_s=2.0)  # the 2026-11-05 setting
    assert run.grace_preflight(gap_ms=1000, grace_s=0.5) is None and run.grace_preflight(gap_ms=1000, grace_s=0.51)


def test_runner_refuses_e2_when_the_clients_gap_cannot_be_read(tmp_path, monkeypatch):
    """An unreadable GAP_MS refuses, never passes (the experimenter's review)."""
    from orchestrator import run
    mk = tmp_path / "Makefile"
    mk.write_text("# no gap here\nFOO ?= 1\n")
    assert run.client_gap_ms(mk) is None
    monkeypatch.setattr(run, "client_gap_ms", lambda makefile=None: None)
    assert "not readable" in run.grace_preflight()
