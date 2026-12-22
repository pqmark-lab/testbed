"""Turn an E2 client's text output into E2 rows (orchestrator/schema.md, "E2").

The client (firmware/e2_client) prints a banner, an `e2_raw` header, one
`#flight` line per flight and one `e2_raw` row per trial, then `#end,<n>`.
This module parses that, converts counter units to milliseconds with the
measured clock, adds what only the host knows (run id, link profile and
seed, flash and static RAM from the ELF) and writes:

    <run-dir>/e2.csv           one row per trial (E2 schema)
    <run-dir>/e2_flights.csv   one row per flight
    <run-dir>/e2.json          banner, footprint, counts
    <run-dir>/e2_server_flights.csv   the ground server's flights (own server, stage 9)
    <run-dir>/e2_marks.csv     per trial, handshake start / end and echo end from the trial's
                               start (#tmark lines), cycles and ms: where the handshake sits in
                               the trial's trigger pulse (orchestrator/e2_energy.py)
    <run-dir>/e2_session.csv   E3 session runs only: one row per session event (#smark lines: echo,
                               key_update, end), start / end in cycles and ms from the trial's start

    python -m orchestrator.e2_capture --log RUN/vcp.log --run-dir RUN --profile ideal \\
        --link-seed 1 --cookie on --clock-hz 110190000 --elf RUN/e2_client_l552zeq.elf --map RUN/e2_client_l552zeq.map

Exit status: 0 if the log is complete (#end seen, one row per trial), 1
if it is partial (rows written anyway), 2 if there is nothing to parse.
"""

from __future__ import annotations

import argparse
import csv
import json
import struct
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

from orchestrator.optional import optional as _optional

_V = _optional("vendor")  # the vendor line kinds (ruling 2(a), 2026-12-12); absent from a public tree

E2_SCHEMA = 6  # 6 (2026-11-16): server_margin_ms, server_late
# #tmark,<trial>,<hs start>,<hs end>,<echo end>: counter cycles from the trial's start (e2_client.c emit_marks)
MARK_FIELDS = ["trial", "hs_start", "hs_end", "app_end"]
# #smark,<trial>,<kind>,<seq>,<start>,<end>,<result>,<retries>,<unexpected>: E3 session events (e2_client.c emit_marks)
SMARK_FIELDS = ["trial", "kind", "seq", "start", "end", "result", "retries", "unexpected"]
SMARK_KINDS = ("echo", "key_update", "end")
# #stop1,<trial>,<stops>,<timer wakes>,<wfi>,<re-lock 16 MHz cycles sum>,<max>,<LSE ticks slept>: IDLE=stop1 (E3b)
# #e4mark,<trial>,<scheme>,<delivery start>,<delivery end>,<verify start>,<verify end>,<result>,<chunks>,<repeats>,
#        <acks>,<image bytes>,<signature bytes>,<chunk size>: E4 (stage 17; e2_client.c emit_marks)
E4MARK_FIELDS = ["trial", "scheme", "dl_start", "dl_end", "vf_start", "vf_end", "result", "chunks", "repeats", "acks",
                 "image_bytes", "sig_bytes", "chunk"]
# #e4pass,<trial>,<session>,<hs start>,<hs end>,<end>,<from chunk>,<next chunk at end>,<result>: E4 resume (E4_RESUME,
#         2026-11-03), one per session of the trial (0: the first, whose handshake is #tmark's); cycles from the trial's start
E4PASS_FIELDS = ["trial", "session", "hs_start", "hs_end", "end", "from_chunk", "to_chunk", "result"]
STOP1_FIELDS = ["trial", "stops", "timer_wakes", "wfi", "relock_cycles_hsi", "relock_cycles_hsi_max", "slept_ticks"]
RAW_SCHEMAS = ("1", "2")

# Stage 8's columns first, in its order; then the ones that explain them.
COLUMNS = [
    "e2_schema", "run_id", "cell", "profile", "seed", "trial", "result", "handshake_ms", "flights",
    "bytes_up", "bytes_down", "datagrams_up", "datagrams_down", "fragments", "retransmissions",
    "peak_stack", "peak_heap", "flash",
    "crypto", "cookie", "round_trips", "rto_ms", "retrans_rn", "server_mode", "tags",
    "board", "fw", "lib", "lib_commit", "kex", "auth", "mtu", "link_seed", "err", "app_ms", "total_ms",
    "handshake_counts", "counter", "clock_hz", "timeouts", "retx_datagrams", "retx_bytes", "rx_dropped",
    "rx_overruns", "flight_overflow", "stack_saturated", "heap_failures", "static_ram",
    "server_start_utc", "server_stop_utc",
    "hs_result", "app_result", "app_retries", "crc_drop_up", "crc_drop_down",
    "trial_phase", "pass_phase_s", "rate_bps_start", "loss_seed", "throttle",
    "server_impl", "server_rto_ms", "server_retrans_rn", "server_result", "server_hs_ms", "server_timeouts",
    "server_retransmissions", "server_retx_datagrams", "server_sessions",
    "server_margin_ms", "server_late",
]
SERVER_LOG_COLUMNS = COLUMNS[COLUMNS.index("server_impl"):COLUMNS.index("server_margin_ms")]  # server_t<NN>.log
SERVER_FLIGHT_COLUMNS = ["run_id", "cell", "profile", "trial", "session", "idx", "phase", "dir", "datagrams", "bytes",
                         "records", "t_first_ms", "t_last_ms"]
FLIGHT_COLUMNS = ["run_id", "cell", "profile", "trial", "idx", "phase", "dir", "datagrams", "bytes", "records",
                  "t_first_ms", "t_last_ms"]
COUNTER_HZ = {"clock_monotonic_ns": 1e9}  # dwt_cyccnt: the measured core clock


def header_schema(header: list[str]) -> str:
    """The e2_raw schema a header belongs to (2 added hs_result ... rx_crc_dropped)."""
    return "2" if "hs_result" in header else "1"


def split_results(r: dict[str, str]) -> tuple[str, str, str]:
    """(hs_result, app_result, app_retries) of a raw row; schema-1 rows (before
    stage 9) are derived from `result`, and had no app retries."""
    if "hs_result" in r:
        return r["hs_result"], r["app_result"], r["app_retries"]
    res = r["result"]
    if res in ("hs_fail", "setup_fail"):
        return res, "none", "0"
    app = {"ok": "ok", "stack_saturated": "ok", "app_timeout": "timeout", "app_fail": "fail",
           "echo_mismatch": "mismatch"}.get(res, "none")
    return "ok", app, "0"


def read_link_trials(path: Path | None) -> dict[str, dict[str, str]]:
    """link_trials.csv (emulator/trials.py) by trial index, the last row of each
    trial (its start row is followed by the complete one); empty without one."""
    if path is None or not path.exists():
        return {}
    with path.open(newline="") as fh:
        return {r["trial"]: r for r in csv.DictReader(fh)}


SERVER_MARGIN_FLAG_MS = 100.0  # 2026-10-30: flag a run whose server came up less than this before its trial


def server_margins(server: list[dict[str, str]], link_trials: dict[str, dict[str, str]],
                   started_utc: str | None) -> dict[str, object] | None:
    """How long before each trial's first datagram its server was ready, in ms.

    The server's `ready` time (server.csv; `start` if it has none) against the
    trial's start in the emulator (link_trials.csv `t_s`, from the emulator's
    `started_utc` in link.csv.meta.json). Both are written by the ground, so
    one clock. A remote ground's controller hears the client's lines over ssh,
    so the margin is checked on every run; None without the inputs.
    """
    if not server or not link_trials or not started_utc:
        return None
    t0 = datetime.fromisoformat(started_utc)
    ready: dict[str, datetime] = {}
    for r in server:
        if r.get("event") == "ready" or (r.get("event") == "start" and r["trial"] not in ready):
            ready[r["trial"]] = datetime.fromisoformat(r["utc"])
    margin = {t: 1e3 * ((t0 - ready[t]).total_seconds() + float(lt["t_s"]))
              for t, lt in link_trials.items() if t in ready and lt.get("t_s") not in ("", None)}
    if not margin:
        return None
    return {"trials": len(margin), "min_ms": round(min(margin.values()), 1),
            "median_ms": round(median(margin.values()), 1), "flag_ms": SERVER_MARGIN_FLAG_MS,
            "flagged_trials": sorted((t for t, m in margin.items() if m < SERVER_MARGIN_FLAG_MS), key=int),
            "by_trial_ms": {t: round(m, 1) for t, m in sorted(margin.items(), key=lambda kv: int(kv[0]))}}


def parse_server_log(text: str) -> dict:
    """Banner, session rows and flights of one ground server's output
    (ground/e2_server); a log without a banner is wolfSSL's example server's."""
    banner: dict[str, str] = {}
    row_h: list[str] | None = None
    fl_h: list[str] | None = None
    sessions: list[dict[str, str]] = []
    flights: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#e2_server,"):
            banner = dict(kv.split("=", 1) for kv in line.split(",")[1:] if "=" in kv)
        elif line.startswith("#srow_header,"):
            row_h = line.split(",")[1:]
        elif line.startswith("#sflight_header,"):
            fl_h = line.split(",")[1:]
        elif line.startswith("#srow,") and row_h and len(line.split(",")) - 1 == len(row_h):
            sessions.append(dict(zip(row_h, line.split(",")[1:])))
        elif line.startswith("#sflight,") and fl_h and len(line.split(",")) - 1 == len(fl_h):
            flights.append(dict(zip(fl_h, line.split(",")[1:])))
    return {"banner": banner, "sessions": sessions, "flights": flights}


def server_columns(log: dict | None) -> dict[str, object]:
    """The e2.csv columns of one trial's server. Several sessions (stray
    datagrams after a trial can open one) are counted; the values are the
    last session that completed a handshake, else the last one."""
    out: dict[str, object] = dict.fromkeys(SERVER_LOG_COLUMNS, "")
    if log is None:
        return out
    if not log["banner"]:
        out.update({"server_impl": "example", "server_rto_ms": "1000", "server_retrans_rn": "3"})
        return out
    b = log["banner"]
    out.update({"server_impl": b.get("impl", "e2_server"),
                              "server_rto_ms": int(b.get("rto_s", "1")) * 1000,
                "server_retrans_rn": b.get("retrans_rn", ""), "server_sessions": len(log["sessions"])})
    if log["sessions"]:
        done = [x for x in log["sessions"] if int(x["handshake_ns"]) > 0]
        x = (done or log["sessions"])[-1]
        out.update({"server_result": x["result"],
                    "server_hs_ms": f"{int(x['handshake_ns']) / 1e6:.3f}" if int(x["handshake_ns"]) else "",
                    "server_timeouts": x["timeouts"], "server_retransmissions": x["retx_rounds"],
                    "server_retx_datagrams": x["retx_datagrams"]})
    return out


def passes_mismatch(meta_path: str | Path, gap_s: str | float | None) -> str | None:
    """Why the emulator's passes (link.csv.meta.json) are not what the run asked for, or None: two passes with this
    gap when `gap_s` is given (E4 resume), one otherwise. A missing or unreadable meta is a mismatch only when two
    passes were asked for."""
    want = 2 if gap_s not in (None, "") else 1
    try:
        meta = json.loads(Path(meta_path).read_text())
    except (OSError, ValueError) as e:
        return f"asked for 2 passes, {meta_path} unreadable ({e})" if want == 2 else None
    got = int(meta.get("passes", 1))
    if got != want:
        return f"asked for {want} pass(es), the emulator ran {got}"
    if want == 2 and float(meta.get("pass_gap_s", -1)) != float(gap_s):  # type: ignore[arg-type]
        return f"asked for a {float(gap_s):g} s gap, the emulator had {meta.get('pass_gap_s')}"  # type: ignore[arg-type]
    return None


def ground_fault(ground_rc: int | str, link_fault: bool | str, meta_path: str | Path) -> str | None:
    """Why the ground half ended badly, or None (2026-11-16, the ruling: a ground that exits 0 after its
    emulator was killed, a runner that ignores the ground's exit code and a capture that tolerates a missing link
    summary are three ways for one bad run to read as valid). With no link fault already: a non-zero exit of the
    ground (laptop: the emulator; remote: e2_ground over ssh, 6 when it had to kill the emulator) or a missing or
    unreadable link.csv.meta.json is a ground fault. scripts/e2_run.sh then treats the run as it treats a link fault
    (trials without a closed link record dropped; a campaign segment kept as partial and resumed). Under a link
    fault the emulator died during the run, so neither is news and None is returned."""
    if str(link_fault).lower() in ("1", "true", "yes"):
        return None
    try:
        rc = int(ground_rc)
    except (TypeError, ValueError):
        return f"ground exit status unknown ({ground_rc!r})"
    if rc != 0:
        return f"ground exit {rc}" + (" (the emulator did not stop on SIGINT and was killed)" if rc == 6 else "")
    try:
        json.loads(Path(meta_path).read_text())
    except (OSError, ValueError) as e:
        return f"no link summary: {Path(meta_path).name} unreadable ({type(e).__name__})"
    return None


def framing_mismatch(meta_path: str | Path, profile: str) -> str | None:
    """Why the emulator's link (link.csv.meta.json) is not the profile the run asked for, or None: the same profile
    file (SHA-256 against this checkout's), with its framing section (emulator/ccsds.py) recorded exactly when the
    profile has one (stage 18). A missing or unreadable meta is a mismatch only for a framing profile."""
    from emulator import load_profile

    prof = load_profile(profile)
    try:
        meta = json.loads(Path(meta_path).read_text())
    except (OSError, ValueError) as e:
        return f"asked for framing profile {profile}, {meta_path} unreadable ({e})" if prof.framing is not None else None
    if meta.get("profile_sha256") and meta["profile_sha256"] != prof.source_sha256:
        return (f"the emulator ran profile {meta.get('profile_name')} sha256 {meta['profile_sha256'][:12]}, "
                f"this checkout's {profile} is {prof.source_sha256[:12]}")
    if ("framing" in meta) != (prof.framing is not None):
        return f"profile {profile} {'has' if prof.framing is not None else 'has no'} framing, the emulator's meta " \
               f"{'has none' if prof.framing is not None else 'has a framing section'}"
    return None


def read_server_logs(run_dir: Path) -> dict[str, dict]:
    """server_t<NN>.log of each trial (orchestrator.e2_servers), parsed, by trial index."""
    out = {}
    for p in sorted(run_dir.glob("server_t*.log")):
        try:
            trial = str(int(p.stem[len("server_t"):]))
        except ValueError:
            continue
        out[trial] = parse_server_log(p.read_text(errors="replace"))
    return out


def parse_log(text: str) -> dict:
    """Banner fields, raw rows (dicts) and flights (dicts) from the client's lines."""
    banner: dict[str, str] = {}
    header: list[str] | None = None
    flight_header: list[str] | None = None
    rows: list[dict[str, str]] = []
    flights: list[dict[str, str]] = []
    vend: dict[str, list[dict[str, str]]] = {}  # the vendor line kinds (orchestrator/vendor.py; none without it)
    marks: list[dict[str, str]] = []
    smarks: list[dict[str, str]] = []
    stop1: list[dict[str, str]] = []
    temps: dict[str, str] = {}
    e4marks: list[dict[str, str]] = []
    e4passes: list[dict[str, str]] = []
    stop1_cfg: dict[str, str] = {}
    end: int | None = None
    errors: list[str] = []
    for raw in text.splitlines():
        line = raw.strip("\r\n\x00 ")
        if not line:
            continue
        if "#e2_client," in line:
            # the VCP can hold a stale tail of the previous image's output ahead of the banner
            line = line[line.index("#e2_client,"):]
        if line.startswith("#e2_client,"):
            banner = dict(kv.split("=", 1) for kv in line.split(",")[1:] if "=" in kv)
        elif line.startswith("e2_raw_schema,"):
            header = line.split(",")
        elif line.startswith("#flight_header,"):
            flight_header = line.split(",")[1:]
        elif line.startswith("#flight,") and flight_header:
            vals = line.split(",")[1:]
            if len(vals) == len(flight_header):
                flights.append(dict(zip(flight_header, vals)))
        elif line.startswith("#tmark,"):
            vals = line.split(",")[1:]
            if len(vals) == len(MARK_FIELDS) and all(v.isdigit() for v in vals):
                marks.append(dict(zip(MARK_FIELDS, vals)))
            else:
                errors.append(f"bad #tmark line: {line[:80]}")
        elif line.startswith("#e4mark,"):
            vals = line.split(",")[1:]
            if len(vals) == len(E4MARK_FIELDS) and all(vals[k].isdigit() for k in (0, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12)):
                e4marks.append(dict(zip(E4MARK_FIELDS, vals)))
            else:
                errors.append(f"bad #e4mark line: {line[:80]}")
        elif line.startswith("#e4pass,"):
            vals = line.split(",")[1:]
            if len(vals) == len(E4PASS_FIELDS) and all(v.isdigit() for v in vals[:7]):
                e4passes.append(dict(zip(E4PASS_FIELDS, vals)))
            else:
                errors.append(f"bad #e4pass line: {line[:80]}")
        elif line.startswith("#temp,"):  # #temp,<trial>,<die temperature, 0.1 C> (2026-11-02)
            vals = line.split(",")[1:]
            if len(vals) == 2 and vals[0].isdigit() and vals[1].lstrip("-").isdigit():
                temps[vals[0]] = vals[1]
            else:
                errors.append(f"bad #temp line: {line[:80]}")
        elif line.startswith("#stop1_cfg,"):
            stop1_cfg = dict(kv.split("=", 1) for kv in line.split(",")[1:] if "=" in kv)
        elif line.startswith("#stop1,"):
            vals = line.split(",")[1:]
            if len(vals) == len(STOP1_FIELDS) and all(v.isdigit() for v in vals):
                stop1.append(dict(zip(STOP1_FIELDS, vals)))
            else:
                errors.append(f"bad #stop1 line: {line[:80]}")
        elif line.startswith("#smark,"):
            vals = line.split(",")[1:]
            if (len(vals) == len(SMARK_FIELDS) and vals[1] in SMARK_KINDS
                    and all(vals[k].isdigit() for k in (0, 2, 3, 4, 6, 7))):
                smarks.append(dict(zip(SMARK_FIELDS, vals)))
            else:
                errors.append(f"bad #smark line: {line[:80]}")
        elif _V is not None and (kind := _V.e2_capture_lines(line.split(",", 1)[0])) is not None:
            key, fields = kind
            vals = line.split(",")[1:]
            if len(vals) == len(fields) and all(v.isdigit() for v in vals[1:]):
                vend.setdefault(key, []).append(dict(zip(fields, vals)))
            else:
                errors.append(f"bad {line.split(',', 1)[0]} line: {line[:80]}")
        elif line.startswith("#end,"):
            end = int(line.split(",")[1])
        elif line.startswith("#error"):
            errors.append(line)
        elif header and line.split(",", 1)[0] == header_schema(header):
            vals = line.split(",")
            if len(vals) == len(header):
                rows.append(dict(zip(header, vals)))
            else:
                errors.append(f"bad row ({len(vals)} fields): {line[:80]}")
    return {"banner": banner, "rows": rows, "flights": flights, "marks": marks, "smarks": smarks, "stop1": stop1, "temps": temps, "e4marks": e4marks, "e4passes": e4passes,
            "stop1_cfg": stop1_cfg, "end": end,
            "errors": errors}


def elf_sections(path: Path) -> list[tuple[str, int, int, int]]:
    """(name, type, flags, size) of each section of a 32-bit little-endian ELF."""
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise ValueError(f"{path}: not a 32-bit little-endian ELF")
    shoff, = struct.unpack_from("<I", data, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    hdrs = [struct.unpack_from("<IIIIIIIIII", data, shoff + i * shentsize) for i in range(shnum)]
    stroff = hdrs[shstrndx][4]
    out = []
    for h in hdrs:
        name_end = data.index(b"\0", stroff + h[0])
        out.append((data[stroff + h[0]:name_end].decode(), h[1], h[2], h[5]))
    return out


SHT_NOBITS = 8
SHF_ALLOC, SHF_WRITE = 0x2, 0x1


def footprint(elf: Path, map_file: Path | None = None) -> dict[str, object]:
    """Flash (code, constants, .data image) and static RAM (.data + .bss; not the .stack reserve) of an image.

    With the linker map, flash is also split by origin: wolfSSL, the E2
    client, the harness/link code, and the C library and startup. The split
    is approximate: the map gives mergeable string sections their size
    before the linker merges them, so the parts add up to slightly more
    (0.3% for the L552 image) than `flash`, which comes from the ELF."""
    flash = ram = 0
    for name, typ, flags, size in elf_sections(elf):
        if not flags & SHF_ALLOC or size == 0 or name == ".stack":
            continue  # .stack: the stack reserve of the sram1 layout (stage 15), not static data
        if typ == SHT_NOBITS:
            ram += size  # .bss
        elif flags & SHF_WRITE:
            flash += size  # .data: load image in flash, copy in RAM
            ram += size
        else:
            flash += size
    fp: dict[str, object] = {"flash": flash, "static_ram": ram}
    if map_file is not None:
        from orchestrator.flash_size import FLASH_OUTPUT, sections
        parts = {"wolfssl": 0, "e2_client": 0, "link_harness": 0, "libc_startup": 0}
        for out, _sec, size, obj in sections(map_file.read_text(errors="replace")):
            if out not in FLASH_OUTPUT:
                continue
            if "/wolfssl/" in obj:
                parts["wolfssl"] += size
            elif "/e2/" in obj and "startup" not in obj and "syscalls" not in obj:
                parts["e2_client"] += size
            elif "/harness/" in obj or "/common/" in obj or "/board/" in obj:
                parts["link_harness"] += size
            else:
                parts["libc_startup"] += size
        fp["flash_by_origin"] = parts
    return fp


def _ms(counts: str, hz: float) -> str:
    return f"{int(counts) / hz * 1e3:.3f}"


def round_trips(flights: list[dict[str, str]], trial: str) -> int:
    """Round trips until wolfSSL_connect() returned: handshake-phase flights
    from the server that answer a flight from the client (up -> down)."""
    n, prev = 0, ""
    for f in flights:
        if f["trial"] != trial or f["phase"] != "hs":
            continue
        if f["dir"] == "down" and prev == "up":
            n += 1
        prev = f["dir"]
    return n


def e2_rows(parsed: dict, run_id: str, profile: str, link_seed: str, clock_hz: float,
            fp: dict[str, object] | None, cookie: str = "on", server: list[dict[str, str]] | None = None,
            tags: str = "", link_trials: dict[str, dict[str, str]] | None = None,
            server_logs: dict[str, dict] | None = None,
            ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """`crypto`, `rto_ms`, `retrans_rn` and `throttle` come from the banner;
    images that printed none (before stages 8b / 8c) were the portable C
    configuration, "generic", with wolfSSL's as-shipped 1000 ms timer and
    3-entry window; images before 2026-10-25 printed no throttle and were
    all built with NO_ASN_TIME, so "off".
    `server` is the run's server.csv (orchestrator.e2_servers): with it, each
    trial had its own server process (server_mode per_trial) and gets its
    start and stop times; without it one server served the run (shared).
    `link_trials` (the emulator's link_trials.csv) gives each trial's pass
    phase, link rate at its start, loss seed and the up-direction CRC drops;
    without it (before stage 9) those columns are empty."""
    rows, flights = [], []
    banner = parsed["banner"]
    crypto = banner.get("crypto", "generic")
    rto_ms, retrans_rn = banner.get("rto_ms", "1000"), banner.get("retrans_rn", "3")
    started: dict[str, str] = {}
    stopped: dict[str, str] = {}
    for ev in server or []:
        if ev["event"] == "start":
            started.setdefault(ev["trial"], ev["utc"])
        elif ev["event"] == "stop":
            stopped[ev["trial"]] = ev["utc"]
    for r in parsed["rows"]:
        hz = COUNTER_HZ.get(r["counter"], clock_hz)
        hs_result, app_result, app_retries = split_results(r)
        lt = (link_trials or {}).get(r["trial"], {})
        rows.append({
            "server_margin_ms": "", "server_late": "",  # set in main() from the server-start margin
            "e2_schema": E2_SCHEMA, "run_id": run_id, "cell": r["cell"], "profile": profile, "seed": r["seed"],
            "trial": r["trial"], "result": r["result"], "handshake_ms": _ms(r["handshake"], hz),
            "flights": r["flights"], "bytes_up": r["bytes_up"], "bytes_down": r["bytes_down"],
            "datagrams_up": r["datagrams_up"], "datagrams_down": r["datagrams_down"],
            "fragments": int(r["records_up"]) + int(r["records_down"]), "retransmissions": r["retx_rounds"],
            "peak_stack": r["peak_stack"], "peak_heap": r["peak_heap"],
            "flash": "" if fp is None else fp["flash"],
            "crypto": crypto, "cookie": cookie, "round_trips": round_trips(parsed["flights"], r["trial"]),
            "rto_ms": rto_ms, "retrans_rn": retrans_rn, "server_mode": "per_trial" if server else "shared",
            "tags": tags,
            "board": r["board"], "fw": r["fw"], "lib": r["lib"], "lib_commit": r["lib_commit"], "kex": r["kex"],
            "auth": r["auth"], "mtu": r["mtu"], "link_seed": link_seed, "err": r["err"],
            "app_ms": _ms(r["app"], hz), "total_ms": _ms(r["total"], hz), "handshake_counts": r["handshake"],
            "counter": r["counter"], "clock_hz": f"{hz:.0f}", "timeouts": r["timeouts"],
            "retx_datagrams": r["retx_datagrams"], "retx_bytes": r["retx_bytes"], "rx_dropped": r["rx_dropped"],
            "rx_overruns": r["rx_overruns"], "flight_overflow": r["flight_overflow"],
            "stack_saturated": r["stack_saturated"], "heap_failures": r["heap_failures"],
            "static_ram": "" if fp is None else fp["static_ram"],
            "server_start_utc": started.get(r["trial"], ""), "server_stop_utc": stopped.get(r["trial"], ""),
            "hs_result": hs_result, "app_result": app_result, "app_retries": app_retries,
            "crc_drop_up": lt.get("up_crc_drop", ""), "crc_drop_down": r.get("rx_crc_dropped", ""),
            "trial_phase": lt.get("mode", ""), "pass_phase_s": lt.get("pass_phase_s", ""),
            "rate_bps_start": lt.get("rate_bps", ""), "loss_seed": lt.get("loss_seed", ""),
            "throttle": banner.get("throttle", "off"),
            **server_columns((server_logs or {}).get(r["trial"])),
        })
    counter = {r["trial"]: r["counter"] for r in parsed["rows"]}
    cell = parsed["rows"][0]["cell"] if parsed["rows"] else parsed["banner"].get("cell", "")
    for f in parsed["flights"]:
        hz = COUNTER_HZ.get(counter.get(f["trial"], ""), clock_hz)
        flights.append({"run_id": run_id, "cell": cell, "profile": profile, "trial": f["trial"], "idx": f["idx"],
                        "phase": f["phase"], "dir": f["dir"], "datagrams": f["datagrams"], "bytes": f["bytes"],
                        "records": f["records"], "t_first_ms": _ms(f["t_first"], hz),
                        "t_last_ms": _ms(f["t_last"], hz)})
    return rows, flights


def server_flight_rows(server_logs: dict[str, dict], run_id: str, cell: str, profile: str) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for trial, log in sorted(server_logs.items(), key=lambda kv: int(kv[0])):
        for f in log["flights"]:
            out.append({"run_id": run_id, "cell": cell, "profile": profile, "trial": trial, "session": f["session"],
                        "idx": f["idx"], "phase": f["phase"], "dir": f["dir"], "datagrams": f["datagrams"],
                        "bytes": f["bytes"], "records": f["records"],
                        "t_first_ms": f"{int(f['t_first_ns']) / 1e6:.3f}",
                        "t_last_ms": f"{int(f['t_last_ns']) / 1e6:.3f}"})
    return out


def write_csv(path: Path, columns: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--log", type=Path, required=True, help="the client's raw output (VCP log)")
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--run-id", default="", help="default: the run directory's name")
    ap.add_argument("--profile", required=True, help="link emulator profile (or 'direct' for no emulator)")
    ap.add_argument("--link-seed", default="", help="the emulator's --seed")
    ap.add_argument("--cookie", default="on", choices=["on", "off"], help="the server's HRR cookie")
    ap.add_argument("--clock-hz", type=float, required=True, help="measured core clock (clockcheck.json)")
    ap.add_argument("--elf", type=Path, help="flashed image, for flash and static RAM")
    ap.add_argument("--map", type=Path, help="its linker map, for flash by origin")
    ap.add_argument("--trials", type=int, default=0, help="trials the image runs, to check completeness")
    ap.add_argument("--server-log", type=Path, help="server.csv of orchestrator.e2_servers (one server per trial)")
    ap.add_argument("--tags", default="", help="run tags, ';'-separated (e.g. allow_rto_collapse)")
    ap.add_argument("--link-trials", type=Path, help="the emulator's link_trials.csv (default: next to the log)")
    ap.add_argument("--link-fault", action="store_true",
                    help="the emulator died during the run (e.g. the FTDI was lost): keep only the trials whose "
                         "link record closed (end != open); the others ran over a dead link")
    args = ap.parse_args(argv)

    parsed = parse_log(args.log.read_text(errors="replace"))
    if not parsed["rows"] and not parsed["banner"]:
        print(f"e2_capture: nothing to parse in {args.log}", file=sys.stderr)
        return 2
    fp = footprint(args.elf, args.map) if args.elf else None
    run_id = args.run_id or args.run_dir.name
    server = None
    if args.server_log is not None:
        with args.server_log.open(newline="") as fh:
            server = list(csv.DictReader(fh))
    link_trials = read_link_trials(args.link_trials or args.run_dir / "link_trials.csv")
    server_logs = read_server_logs(args.run_dir) if server is not None else {}
    rows, flights = e2_rows(parsed, run_id, args.profile, args.link_seed, args.clock_hz, fp, args.cookie,
                            server, args.tags, link_trials, server_logs)
    dropped: list[str] = []
    closed: set[str] | None = None
    if args.link_fault:
        closed = {t for t, r in link_trials.items() if r.get("end") not in ("", "open", None)}
        dropped = sorted({str(r["trial"]) for r in rows} - closed, key=int)
        rows = [r for r in rows if str(r["trial"]) in closed]
        flights = [f for f in flights if str(f["trial"]) in closed]
    # The server-start margin per trial (server ready against the trial's first datagram, one clock on the ground):
    # a trial whose server was ready less than SERVER_MARGIN_FLAG_MS before it, or after it, met the previous
    # trial's server first, so its duration contains the swap (the ruling, 2026-11-16).
    meta_path = (args.link_trials or args.run_dir / "link_trials.csv").parent / "link.csv.meta.json"
    try:
        started = json.loads(meta_path.read_text()).get("started_utc") if meta_path.exists() else None
    except ValueError:
        started = None
    margin = server_margins(server or [], link_trials, started)
    for r in rows:
        m = None if margin is None else margin["by_trial_ms"].get(str(r["trial"]))
        r["server_margin_ms"] = "" if m is None else f"{m:.1f}"
        r["server_late"] = "" if m is None else int(m < SERVER_MARGIN_FLAG_MS)
    args.run_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.run_dir / "e2.csv", COLUMNS, rows)
    write_csv(args.run_dir / "e2_flights.csv", FLIGHT_COLUMNS, flights)
    if any(log["banner"] for log in server_logs.values()):
        cell = rows[0]["cell"] if rows else parsed["banner"].get("cell", "")
        sflights = server_flight_rows(server_logs, run_id, str(cell), args.profile)
        if closed is not None:
            sflights = [f for f in sflights if str(f["trial"]) in closed]
        write_csv(args.run_dir / "e2_server_flights.csv", SERVER_FLIGHT_COLUMNS, sflights)
    keep = {str(r["trial"]) for r in rows}
    if parsed["marks"]:
        mk = [dict(r, **{f"{k}_ms": f"{1e3 * int(r[k]) / args.clock_hz:.3f}" for k in MARK_FIELDS[1:]})
              for r in parsed["marks"] if r["trial"] in keep]
        write_csv(args.run_dir / "e2_marks.csv", MARK_FIELDS + [f"{k}_ms" for k in MARK_FIELDS[1:]], mk)
    if parsed["smarks"]:
        sm = [dict(r, start_ms=f"{1e3 * int(r['start']) / args.clock_hz:.3f}", end_ms=f"{1e3 * int(r['end']) / args.clock_hz:.3f}")
              for r in parsed["smarks"] if r["trial"] in keep]
        write_csv(args.run_dir / "e2_session.csv", SMARK_FIELDS + ["start_ms", "end_ms"], sm)
    if parsed["e4marks"]:  # E4: delivery and verification per trial, ms from the trial's start
        ms = lambda c: f"{1e3 * int(c) / args.clock_hz:.3f}"  # noqa: E731
        e4 = [dict(r, dl_start_ms=ms(r["dl_start"]), dl_end_ms=ms(r["dl_end"]), vf_start_ms=ms(r["vf_start"]),
                   vf_end_ms=ms(r["vf_end"]), delivery_ms=ms(int(r["dl_end"]) - int(r["dl_start"])) if int(r["dl_end"]) else "",
                   verify_ms=ms(int(r["vf_end"]) - int(r["vf_start"])) if int(r["vf_end"]) else "")
              for r in parsed["e4marks"] if r["trial"] in keep]
        write_csv(args.run_dir / "e2_e4.csv", list(e4[0]), e4)
    if parsed.get("e4passes"):  # E4 resume: per session of each trial, ms from the trial's start, chunks it brought
        ms = lambda c: f"{1e3 * int(c) / args.clock_hz:.3f}"  # noqa: E731
        ep = [dict(r, hs_start_ms=ms(r["hs_start"]), hs_end_ms=ms(r["hs_end"]), end_ms=ms(r["end"]),
                   chunks=int(r["to_chunk"]) - int(r["from_chunk"])) for r in parsed["e4passes"] if r["trial"] in keep]
        write_csv(args.run_dir / "e2_e4_pass.csv", list(ep[0]), ep)
    if parsed["temps"]:  # the die temperature after each trial, in C (BENCH_TEMP_NONE -32768: not measured)
        tr = [{"trial": t, "temp_c": "" if v == "-32768" else f"{int(v) / 10:.1f}"}
              for t, v in sorted(parsed["temps"].items(), key=lambda kv: int(kv[0])) if t in keep]
        write_csv(args.run_dir / "e2_temp.csv", ["trial", "temp_c"], tr)
    if parsed["stop1"]:  # E3b: per trial, the Stop 1 sleeps and their re-lock time (16 MHz cycles -> us)
        st = [dict(r, relock_us_mean=f"{int(r['relock_cycles_hsi']) / max(1, int(r['stops'])) / 16:.2f}",
                   relock_us_max=f"{int(r['relock_cycles_hsi_max']) / 16:.2f}",
                   slept_s=f"{int(r['slept_ticks']) / 32768:.3f}", **{f"cfg_{k}": v for k, v in parsed["stop1_cfg"].items()})
              for r in parsed["stop1"] if r["trial"] in keep]
        write_csv(args.run_dir / "e2_stop1.csv", list(st[0]), st)
    if _V is not None:
        _V.e2_capture_write(parsed, keep, args.clock_hz, args.run_dir, write_csv)
    complete = parsed["end"] is not None and (args.trials == 0 or len(rows) == args.trials) and not args.link_fault
    summary = {"run_id": run_id, "banner": parsed["banner"], "footprint": fp, "rows": len(rows),
               "flights": len(flights), "not_ok": parsed["end"], "complete": complete,
               "errors": parsed["errors"], "profile": args.profile, "link_seed": args.link_seed,
               "cookie": args.cookie, "tags": args.tags,
               "server_mode": "per_trial" if server else "shared",
               "link_trials": len(link_trials),
               "link_fault": args.link_fault, "dropped_trials": dropped,
               "clock_hz": args.clock_hz}
    if margin is not None:
        summary["server_margin"] = margin
        if margin["flagged_trials"]:
            print(f"e2_capture: server ready less than {SERVER_MARGIN_FLAG_MS:.0f} ms before trials "
                  f"{', '.join(margin['flagged_trials'])} (min {margin['min_ms']} ms)", file=sys.stderr)
    (args.run_dir / "e2.json").write_text(json.dumps(summary, indent=2) + "\n")
    ok = sum(r["result"] == "ok" for r in rows)
    print(f"e2_capture: {len(rows)} trials ({ok} ok), {len(flights)} flights -> {args.run_dir}/e2.csv"
          + ("" if complete else " (PARTIAL)")
          + (f"; link fault: dropped trials {', '.join(dropped) or 'none'} (link record not closed)"
             if args.link_fault else ""))
    return 0 if complete else 1


if __name__ == "__main__":
    sys.exit(main())
