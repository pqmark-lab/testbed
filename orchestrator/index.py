"""The results index: data/index.sqlite from the run manifests, and the summaries regenerated from it.

    python -m orchestrator.index                 # (re)build data/index.sqlite (git-ignored)
    python -m orchestrator.index --summaries     # and regenerate the committed summaries from it
    python -m orchestrator.index --summaries --check   # regenerate into runs/index_check/ and diff

The database is never the record: it is rebuilt from data/raw (every
manifest.json, and the e2.csv / serial.csv / energy.csv beside it), the
validity ledger (data/run_validity.csv) and the corrected copies in
data/processed/e2/reparsed/. Tables:

  runs       one row per run directory: path, run (directory name), experiment,
             kind (e2, e2_prim, e1_harness, e1_energy, e1_pqm4, e1_kat, clockcheck,
             unsupported), board, fw, lib, lib_commit, written, valid and
             valid_reason (manifest), ledger_valid / ledger_reason
             (data/run_validity.csv), campaign, run_id, segment, first_trial,
             complete, summarise (a campaign with summarise: false stays out),
             qualified (0: made by a campaign with allow_unqualified: true, its
             E2 rows tagged unqualified; 1: a campaign run of qualified impls
             and stacks; NULL: not a campaign run; docs/ONBOARDING.md), ground
             (E2 to E4: the manifest's ground id, else ground_check.json's,
             else the remote ground if ground.json exists, else laptop;
             ground_of(); NULL otherwise; docs/ground_station.md)
  e2_trials  every row of every E2 run's e2.csv (all columns as text), with path
  e1_rows    every harness row (serial.csv, or energy.csv for energy runs), with path

Summaries, and which runs they take (rules, not hand-kept lists):
  data/processed/e2/e2_summary.*  every E2 board run with an e2.csv; a corrected
        copy under data/processed/e2/reparsed/<run>/ replaces its raw e2.csv;
        segments of one campaign run are merged into that run (their rows, one
        per trial) under build/index/e2/<run_id>/. Invalid runs (manifest or
        ledger) are passed too: e2_summary lists them in its appendix.
  data/processed/e2/e2_link.*     every E2 board run with per-trial servers (server.csv)
  data/processed/e1/l4r5zi_pqm4_*.csv   parse_pqm4 over the pqm4 benchmark runs
        (orchestrator/summaries.yaml, pqm4_runs_glob)
  data/processed/e1/e1_summary.*  harness runs (serial.csv, not energy) and energy
        runs (energy.csv), minus runs the ledger marks invalid; for a campaign
        E1 run, its last segment that completed; a harness run whose manifest
        clock is not its board's CLOCK=ref goes in as --harness-clock
  data/processed/index_selection.md  what each summary took, and every run left out with its reason

Fixed inputs that are not runs (the published pqm4 table, the L4R5ZI clock
check) are in orchestrator/summaries.yaml.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sqlite3
import sys
import re
from pathlib import Path

import yaml

from orchestrator.registry import load as load_registry

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "index.sqlite"
LEDGER = ROOT / "data" / "run_validity.csv"
REPARSED = ROOT / "data" / "processed" / "e2" / "reparsed"
MERGED = ROOT / "build" / "index" / "e2"
CONFIG = ROOT / "orchestrator" / "summaries.yaml"


def rel(p: Path) -> str:
    return str(p.resolve().relative_to(ROOT))


def read_csv(p: Path) -> list[dict[str, str]]:
    with p.open(newline="", errors="replace") as fh:
        return list(csv.DictReader(fh))


def kind_of(run: Path, man: dict) -> str:
    parts = run.relative_to(ROOT / "data" / "raw").parts
    if parts[0] == "frodo_link":  # stage G2: TLS 1.3 host to host through the emulator, no board (docs/frodo_link_report.md)
        return "frodo_link"
    if parts[0] == "e4":  # E4 (stage 17): delivery runs, and the verifiers' on-target self-tests (not measurements)
        return "e4_test" if ((run / "e4test.json").exists() or "_e4test_" in run.name) else "e4"
    if parts[0] == "e3":
        return "e3"  # E3 session runs (stage 16): the E2 client's session phase with energy; docs/e3_report.md
    if parts[0] == "e2":
        if (run / "prim.csv").exists() or "_prim_" in run.name:
            return "e2_prim"
        if (run / "wctest.json").exists() or "_wctest_" in run.name:
            return "e2_wctest"  # wolfCrypt's test suite on the board (scripts/e2_run.sh wctest): not a measurement
        return "e2"
    if "clockcheck" in parts:
        return "clockcheck"
    if "pqm4" in parts[:3]:
        return "e1_pqm4"
    if (run / "kat.json").exists() or "_kat_" in run.name:
        return "e1_kat"  # known-answer self-test (scripts/e1_harness.sh kat): not a measurement, in no summary
    if man.get("unsupported") and not (run / "serial.csv").exists() and not (run / "energy.csv").exists():
        return "unsupported"
    if (run / "energy.csv").exists() or man.get("energy"):
        return "e1_energy"
    return "e1_harness"


def ground_of(run: Path, man: dict, remote: tuple[str, ...] | None = None) -> str:
    """The ground platform that ran a segment's emulator and server (the ruling 6, 2026-12-12 12:40 ET).

    1. The manifest's `ground` block (the pre-run snapshot, written by scripts/e2_run.sh for a remote ground).
    2. Else the segment's own `ground_check.json`, the snapshot the manifest would have carried.
    3. Else `ground.json`: only orchestrator.e2_ground writes it, and only a remote ground runs e2_ground (scripts/e2_run.sh,
       GROUND != laptop); it names no ground, so the ground is the registry's one remote ground ("remote" if there are
       several, which no run has needed).
    4. Else the laptop.
    Found 2026-12-12: final_e2_main-86b1a06-0054-s00 and -0055-s00 (the segments cut by the interruptions of
    2026-11-10) have neither 1 nor 2, and were indexed as the laptop's although they ran on the Pi; 11 segments of
    e2_gx_pi4b_lt1 and 3 of e4_smoke have 2 but not 1. data/raw is not edited."""
    g = man.get("ground")
    if g:
        return g.get("id", "laptop")
    gc = run / "ground_check.json"
    if gc.exists():
        gid = json.loads(gc.read_text()).get("id")
        if gid:
            return gid
    if (run / "ground.json").exists():
        if remote is None:
            remote = tuple(n for n in load_registry().grounds if n != "laptop")
        return remote[0] if len(remote) == 1 else "remote"
    return "laptop"


def e1_complete(run: Path) -> bool:
    ser = run / "serial.csv"
    return ser.exists() and b"#end," in ser.read_bytes()


def build(db_path: Path = DB) -> sqlite3.Connection:
    from orchestrator import e1_summary
    ledger = {r["run_id"]: r for r in read_csv(LEDGER)} if LEDGER.exists() else {}
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("""create table runs (path text primary key, run text, experiment text, kind text, board text,
                   fw text, lib text, lib_commit text, written text, valid integer, valid_reason text,
                   ledger_valid integer, ledger_reason text, campaign text, run_id text, segment text,
                   first_trial integer, complete integer, summarise integer, qualified integer, ground text)""")
    e2_cols: list[str] = []
    remote = tuple(n for n in load_registry().grounds if n != "laptop")
    for man_path in sorted((ROOT / "data" / "raw").rglob("manifest.json")):
        run = man_path.parent
        man = json.loads(man_path.read_text())
        kind = kind_of(run, man)
        libs = man.get("libs") or {}
        lib, lib_commit = (next(iter(libs.items())) if libs else ("", {}))
        led = ledger.get(run.name)
        camp = man.get("campaign") or {}
        complete = None
        if kind in ("e2", "e3", "e4") and (run / "e2.csv").exists():
            complete = int(json.loads((run / "e2.json").read_text()).get("complete", False)) \
                if (run / "e2.json").exists() else 0
        elif kind.startswith("e1_"):
            complete = int(e1_complete(run))
        con.execute("insert into runs values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            rel(run), run.name, run.relative_to(ROOT / "data" / "raw").parts[0], kind,
            (man.get("board") or {}).get("id", ""), (man.get("repo") or {}).get("commit", "")[:12], lib,
            (lib_commit or {}).get("commit", "")[:12], man.get("written", ""),
            None if "valid" not in man else int(bool(man["valid"])), man.get("valid_reason", ""),
            None if led is None else int(led["valid"] == "true"), "" if led is None else led["reason"],
            camp.get("campaign", ""), camp.get("run_id", ""), camp.get("segment", ""),
            camp.get("first_trial"), complete, None if not camp else int(bool(camp.get("summarise", True))),
            None if not camp else int(bool(camp.get("qualified", True))),
            ground_of(run, man, remote) if kind.startswith(("e2", "e3", "e4")) else None))
        if kind == "e2" and (run / "e2.csv").exists():
            rows = read_csv(run / "e2.csv")
            if rows:
                new = [c for c in rows[0] if c not in e2_cols]
                if not e2_cols:
                    con.execute("create table e2_trials (path text, " + ", ".join(f'"{c}" text' for c in rows[0]) + ")")
                    e2_cols = list(rows[0])
                for c in new:
                    if c not in e2_cols:
                        con.execute(f'alter table e2_trials add column "{c}" text')
                        e2_cols.append(c)
                con.executemany(f"insert into e2_trials (path, {', '.join(chr(34) + c + chr(34) for c in rows[0])}) "
                                f"values ({', '.join('?' * (len(rows[0]) + 1))})",
                                [(rel(run), *r.values()) for r in rows])
        if kind in ("e1_harness", "e1_energy"):
            src = run / ("energy.csv" if kind == "e1_energy" and (run / "energy.csv").exists() else "serial.csv")
            if src.exists():
                text = [l.strip("\x00\r ") for l in src.read_text(errors="replace").splitlines()]  # reset noise
                text = e1_summary.from_header(text)
                if text is not None:
                    head = text[0].split(",")
                    con.execute("create table if not exists e1_rows (path text, line text)")
                    con.executemany("insert into e1_rows values (?, ?)",
                                    [(rel(run), l) for l in text[1:] if l and not l.startswith("#")])
                    con.execute("create table if not exists e1_headers (path text, header text)")
                    con.execute("insert into e1_headers values (?, ?)", (rel(run), ",".join(head)))
    con.commit()
    return con


# ------------------------------------------------------------------ selection --

def merge_campaign_run(run_id: str, segs: list[Path]) -> Path:
    """One directory for a campaign E2 run: its segments' rows (one per trial), flights, banner, manifest."""
    out = MERGED / run_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rows, flights, cols, fcols = [], [], None, None
    for s in sorted(segs):
        if (s / "e2.csv").exists():
            r = read_csv(s / "e2.csv")
            cols = cols or (list(r[0]) if r else None)
            rows += [{**x, "run_id": run_id} for x in r]
        if (s / "e2_flights.csv").exists():
            f = read_csv(s / "e2_flights.csv")
            fcols = fcols or (list(f[0]) if f else None)
            flights += [{**x, "run_id": run_id} for x in f]
    rows.sort(key=lambda r: int(r["trial"]))
    for name, cs, data in (("e2.csv", cols, rows), ("e2_flights.csv", fcols, flights)):
        if cs:
            with (out / name).open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cs, lineterminator="\n")
                w.writeheader()
                w.writerows(data)
    first = sorted(segs)[0]
    for name in ("e2.json", "manifest.json"):
        if (first / name).exists():
            shutil.copy(first / name, out / name)
    (out / "segments.json").write_text(json.dumps([rel(s) for s in sorted(segs)], indent=1) + "\n")
    return out


def selection(con: sqlite3.Connection) -> dict:
    q = lambda sql, *a: con.execute(sql, a).fetchall()  # noqa: E731
    sel: dict = {"e2": [], "e2_link": [], "e1_harness": [], "e1_harness_clock": [], "e1_energy": [], "excluded": []}
    # E2: plain runs, then campaign runs merged from their segments
    campaigns: dict[str, list[Path]] = {}
    unsummarised_e2 = {p for (p,) in q("select path from runs where summarise = 0")}
    for path, name, run_id in q("select path, run, run_id from runs where kind='e2' order by run"):
        p = ROOT / path
        if not (p / "e2.csv").exists():
            sel["excluded"].append((path, "no e2.csv"))
            continue
        if run_id:
            if path in unsummarised_e2:
                sel["excluded"].append((path, f"campaign run {run_id}: its campaign has summarise: false"))
                continue
            campaigns.setdefault(run_id, []).append(p)
            continue
        fixed = REPARSED / name / "e2.csv"
        sel["e2"].append(fixed if fixed.exists() else p / "e2.csv")
        if fixed.exists():
            sel["excluded"].append((path, f"replaced by its corrected copy {rel(fixed.parent)}"))
    for run_id, segs in sorted(campaigns.items()):
        sel["e2"].append(merge_campaign_run(run_id, segs) / "e2.csv")
    sel["e2"].sort(key=lambda p: p.parent.name)
    for (path,) in q("select path from runs where kind='e2' and (summarise is null or summarise = 1) order by run"):
        if (ROOT / path / "server.csv").exists() and (ROOT / path / "link.csv").exists():
            sel["e2_link"].append(ROOT / path)
    # E1
    camp_e1: dict[str, list[tuple[str, int]]] = {}
    unsummarised = {p for (p,) in q("select path from runs where summarise = 0")}
    for path, kind, lv, lr, run_id, complete in q(
            "select path, kind, ledger_valid, ledger_reason, run_id, complete from runs "
            "where kind in ('e1_harness','e1_energy') order by run"):
        if lv == 0:
            sel["excluded"].append((path, lr))
            continue
        if path in unsummarised:
            sel["excluded"].append((path, f"campaign run {run_id}: its campaign has summarise: false"))
            continue
        if run_id:
            camp_e1.setdefault(run_id, []).append((path, complete or 0))
            continue
        if kind == "e1_energy":
            if (ROOT / path / "energy.csv").exists():
                sel["e1_energy"].append(ROOT / path / "energy.csv")
            else:
                sel["excluded"].append((path, "energy run without energy.csv (not joined)"))
        elif (ROOT / path / "serial.csv").exists():
            sel["e1_harness"].append(ROOT / path / "serial.csv")
    for run_id, segs in sorted(camp_e1.items()):
        done = [p for p, c in segs if c]
        for p, _ in segs:
            if not done or p != done[-1]:
                sel["excluded"].append((p, f"campaign run {run_id}: not its last complete segment"))
        if done:
            p = ROOT / done[-1]
            sel["e1_energy" if (p / "energy.csv").exists() else "e1_harness"].append(
                p / ("energy.csv" if (p / "energy.csv").exists() else "serial.csv"))
    # A harness run at a clock other than its board's CLOCK=ref is the same build measured under other flash
    # wait states, not a second run of it: e1_summary --harness-clock, outside the CLOCK=ref statistics.
    sel["e1_harness_clock"] = [s for s in sel["e1_harness"] if not at_ref_clock(s)]
    sel["e1_harness"] = [s for s in sel["e1_harness"] if at_ref_clock(s)]
    # A campaign run supersedes the plain runs of the same build (board, lib, impl, alg): e1_summary takes one
    # run per build. A plain run sharing any build with a campaign run goes to excluded.
    camp_paths = {ROOT / p for segs in camp_e1.values() for p, _ in segs}
    owner = {k: s for s in sel["e1_harness"] if s.parent in camp_paths for k in e1_builds(s)}
    keep = []
    for s in sel["e1_harness"]:
        hit = sorted({owner[k].parent.name for k in e1_builds(s) if k in owner}) if s.parent not in camp_paths else []
        if hit:
            sel["excluded"].append((str(s.parent.relative_to(ROOT)), f"superseded by campaign run {', '.join(hit)}"))
        else:
            keep.append(s)
    sel["e1_harness"] = keep
    # Stack placement policy (stage 15): on a board with a policy region, a run whose stack lies in it
    # (manifest stack_region.region) supersedes every other run of the same build at the same clock. The
    # superseded rows stay in the index (runs table, stack_region in their manifests), out of the summaries.
    for key in ("e1_harness", "e1_harness_clock", "e1_energy"):
        policy = [s for s in sel[key] if is_policy_run(s)]
        owner = {k: s for s in policy for k in e1_builds_at_clock(s)}
        keep = []
        for s in sel[key]:
            hit = sorted({owner[k].parent.name for k in e1_builds_at_clock(s) if k in owner}) if s not in policy else []
            if hit:
                sel["excluded"].append((str(s.parent.relative_to(ROOT)),
                                        f"superseded by stack-policy run {', '.join(hit)} (stack_region "
                                        f"{STACK_POLICY[stack_region_of(s)[0]]})"))
            else:
                keep.append(s)
        sel[key] = keep
    # The final matrix (tag final-2026-11-07; campaigns/final): a run of a final_* campaign supersedes every other run of
    # the same build at the same clock, campaign or plain (the earlier rows stay in the index and in data/raw, out of the
    # summaries; e.g. e1_pico2_open_m33 and the energy check of 2026-11-07 against final_e1_pico2_m33*).
    def is_final(s: Path) -> bool:
        return s.parent.name.startswith("final_")
    for key in ("e1_harness", "e1_harness_clock", "e1_energy"):
        fowner = {k: s for s in sel[key] if is_final(s) for k in e1_builds_at_clock(s)}
        fkeep = []
        for s in sel[key]:
            hit = sorted({fowner[k].parent.name for k in e1_builds_at_clock(s) if k in fowner}) if not is_final(s) else []
            if hit:
                sel["excluded"].append((str(s.parent.relative_to(ROOT)), f"superseded by final campaign run {', '.join(hit)}"))
            else:
                fkeep.append(s)
        sel[key] = fkeep
    # Data link (2026-11-06): of the runs of one build at one clock, the one on the board's own link (registry
    # e1_uart) is the summary's row; a run on another link (e1_l552b_open ran L552 #1 on vcp beside its ftdi rows, to
    # pair it with L552 #2) is a side measurement, read from its raw data (orchestrator/board_variance.py).
    uarts = {n: b.get("e1_uart") for n, b in load_registry().boards.items()}
    for key in ("e1_harness", "e1_harness_clock", "e1_energy"):
        by_build: dict = {}
        for s in sel[key]:
            for k in e1_builds_at_clock(s):
                by_build.setdefault(k, []).append(s)
        off = set()
        for k, runs in by_build.items():
            own = [s for s in runs if uart_of(s) in (None, uarts.get(k[0]))]
            if len(runs) > 1 and own:
                off |= {s for s in runs if s not in own}
        for s in sorted(off):
            sel["excluded"].append((str(s.parent.relative_to(ROOT)),
                                    f"a side run on UART={uart_of(s)}, not the board's own link "
                                    f"(registry e1_uart {uarts.get(stack_region_of(s)[0])})"))
        sel[key] = [s for s in sel[key] if s not in off]
    # Board variance (2026-11-09): a campaign that ran a second unit (registry unit_of) pairs it with the reference
    # board; the reference board's runs there are side measurements (read by orchestrator/board_variance.py) whenever
    # another run covers the same build at the same clock. Since the 2026-11-08 ruling ran L552 #1's own final
    # groups on vcp too, the data-link rule above no longer separates final_e1_l552b_open from final_e1_l552_*.
    reg = load_registry().boards
    second_units = {n for n, b in reg.items() if b.get("unit_of")}
    def campaign_of(s: Path) -> str:
        return s.parent.name.rsplit("-", 2)[0]
    def board_of(s: Path) -> str:
        return s.relative_to(ROOT / "data" / "raw" / "e1").parts[0]
    variance = {campaign_of(s) for key in ("e1_harness", "e1_harness_clock", "e1_energy") for s in sel[key]
                if board_of(s) in second_units}
    for key in ("e1_harness", "e1_harness_clock", "e1_energy"):
        by_build = {}
        for s in sel[key]:
            for k in e1_builds_at_clock(s):
                by_build.setdefault(k, []).append(s)
        off = set()
        for k, runs in by_build.items():
            pair = [s for s in runs if campaign_of(s) in variance and board_of(s) not in second_units]
            if pair and len(pair) < len(runs):
                off |= set(pair)
        for s in sorted(off):
            sel["excluded"].append((str(s.parent.relative_to(ROOT)),
                                    f"a board-variance pairing run ({campaign_of(s)}), read by board_variance.py; the "
                                    "board's own group covers this build"))
        sel[key] = [s for s in sel[key] if s not in off]
    return sel


def uart_of(capture: Path) -> str | None:
    """The data link a harness run used, from its manifest note ("... UART=vcp; ..."); None when not recorded."""
    man = capture.parent / "manifest.json"
    notes = (json.loads(man.read_text()) if man.exists() else {}).get("notes") or []
    for n in notes:
        m = re.search(r"\bUART=(\w+)", n)
        if m:
            return m.group(1)
    return None


# The board's policy stack region (stage 15; docs/ONBOARDING.md item B1). A board absent here has no
# policy run yet, so nothing is superseded on it.
STACK_POLICY = {"l552zeq": "sram1", "l552zeq_b": "sram1", "l4r5zi": "sram1"}


def stack_region_of(capture: Path) -> tuple[str, str]:
    """(board id, stack_region.region) of a capture's manifest; region "" when not recorded (runs before the
    policy; their stack layout is the board's old one)."""
    man = capture.parent / "manifest.json"
    m = json.loads(man.read_text()) if man.exists() else {}
    board = m.get("board") or {}
    return (board.get("id", "") if isinstance(board, dict) else board), (m.get("stack_region") or {}).get("region", "")


def is_policy_run(capture: Path) -> bool:
    board, region = stack_region_of(capture)
    return bool(region) and STACK_POLICY.get(board) == region


def e1_builds_at_clock(capture: Path) -> set[tuple]:
    """(board, lib, impl, alg, sysclk_hz) of a harness or energy capture's measured rows."""
    man = capture.parent / "manifest.json"
    hz = ((json.loads(man.read_text()) if man.exists() else {}).get("clock") or {}).get("sysclk_hz")
    return {(*b, hz) for b in e1_builds(capture)}


def at_ref_clock(serial: Path) -> bool:
    """The capture's manifest clock.sysclk_hz is its board's registry CLOCK=ref (true without either)."""
    from orchestrator.registry import load
    man = serial.parent / "manifest.json"
    m = json.loads(man.read_text()) if man.exists() else {}
    hz = (m.get("clock") or {}).get("sysclk_hz")
    board = m.get("board") or {}
    ref = (load().boards.get(board.get("id") if isinstance(board, dict) else board) or {}).get("clocks_hz", {}).get("ref")
    return hz is None or ref is None or int(hz) == int(ref)


def e1_builds(serial: Path) -> set[tuple[str, str, str, str]]:
    """(board, lib, impl, alg) of a harness capture's measured rows, impl renamed as e1_summary does."""
    from orchestrator import e1_summary
    rows = e1_summary.relabel(e1_summary.read_rows(serial), e1_summary.impl_label_map(serial))
    return {(r["board"], r["lib"], r["impl"], r["alg"]) for r in rows if r["op"] != "setup"}


# ------------------------------------------------------------------ summaries --

REPORT_TOOLS = {"e3": "`orchestrator/e3_report.py`", "e4": "`orchestrator/e4_report.py`"}


def report_tool_runs() -> list[tuple[str, str]]:
    """(run directory, the tool that reads it) for every final-campaign E3 and E4 run with summarise: false."""
    out = []
    for exp, tool in REPORT_TOOLS.items():
        for man in sorted((ROOT / "data" / "raw" / exp).rglob("manifest.json")):
            camp = (json.loads(man.read_text()).get("campaign") or {})
            if str(camp.get("campaign", "")).startswith("final_") and camp.get("summarise") is False:
                out.append((rel(man.parent), tool))
    return out


def regenerate(sel: dict, out_root: Path, overwrite: bool) -> None:
    from orchestrator import e1_summary, e2_link, e2_summary, parse_pqm4

    cfg = yaml.safe_load(CONFIG.read_text())["e1"]
    ow = ["--overwrite"] if overwrite else []
    e2_out, e1_out = out_root / "e2", out_root / "e1"
    args = [a for p in sel["e2"] for a in ("--e2", rel(p))]
    if e2_summary.main(args + ["--out-dir", str(e2_out)] + ow) != 0:
        raise SystemExit("index: e2_summary failed")
    args = [a for p in sel["e2_link"] for a in ("--run", rel(p))]
    if e2_link.main(args + ["--out-dir", str(e2_out), "--name", "e2_link"]) != 0:
        raise SystemExit("index: e2_link failed")
    pqm4_runs = sorted(ROOT.glob(cfg["pqm4_runs_glob"]))
    # pqm4's own benchmark runs (reference figures beside our rows) are not in every tree (the public release carries
    # the final runs only): without them the summary has no pqm4-script rows
    if pqm4_runs and parse_pqm4.main([rel(p) for p in pqm4_runs] + ["--out-dir", str(e1_out)] + ow) != 0:
        raise SystemExit("index: parse_pqm4 failed")
    pqm4 = sorted(e1_out.glob("l4r5zi_pqm4_*.csv"))
    args = []
    for p in pqm4:
        args += ["--pqm4-size" if p.name.endswith("_size.csv") else "--pqm4", rel(p)]
    args += [a for p in sel["e1_harness"] for a in ("--harness", rel(p))]
    args += [a for p in sel["e1_harness_clock"] for a in ("--harness-clock", rel(p))]
    args += [a for p in sel["e1_energy"] for a in ("--energy", rel(p))]
    args += [a for b, p in cfg["clock_checks"].items() for a in ("--clock-check", f"{b}={p}")]
    args += ["--published", cfg["published"], "--out-dir", str(e1_out), "--name", "e1_summary"]
    if e1_summary.main(args) != 0:
        raise SystemExit("index: e1_summary failed")
    lines = ["# Summary inputs (orchestrator/index.py)", "",
             "Generated from data/index.sqlite: rules over data/raw, the validity ledger data/run_validity.csv "
             "and data/processed/e2/reparsed/. Nothing here is a hand-kept list.", ""]
    for key, title in (("e2", "E2 summary"), ("e2_link", "E2 link cost"), ("e1_harness", "E1 summary: harness runs"),
                       ("e1_harness_clock", "E1 summary: harness runs at a non-ref clock"),
                       ("e1_energy", "E1 summary: energy runs")):
        lines += [f"## {title} ({len(sel[key])})", ""] + [f"- `{rel(p)}`" for p in sel[key]] + [""]
    direct = report_tool_runs()
    lines += [f"## Read by the report tools, not the summaries ({len(direct)})", "",
              "Final-campaign runs whose campaign says `summarise: false`: neither summary takes them, and they are "
              "not left out either. The tool named reads each one directly from `data/raw` (a review, "
              "2026-11-14).", "", "| run | read by |", "|---|---|"]
    lines += [f"| `{p}` | {tool} |" for p, tool in direct] + [""]
    lines += [f"## Left out ({len(sel['excluded'])})", "", "| run | reason |", "|---|---|"]
    lines += [f"| `{p}` | {r} |" for p, r in sorted(sel["excluded"])]
    (out_root / "index_selection.md").write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--summaries", action="store_true", help="regenerate the committed summaries from the index")
    ap.add_argument("--check", action="store_true", help="with --summaries: write to runs/index_check/ and diff")
    args = ap.parse_args(argv)
    con = build(args.db)
    n = con.execute("select count(*) from runs").fetchone()[0]
    kinds = dict(con.execute("select kind, count(*) from runs group by kind").fetchall())
    print(f"index: {args.db.relative_to(ROOT) if args.db.is_relative_to(ROOT) else args.db}: {n} runs {kinds}")
    if not args.summaries:
        return 0
    sel = selection(con)
    if args.check:
        out = ROOT / "runs" / "index_check"
        if out.exists():
            shutil.rmtree(out)
        regenerate(sel, out, overwrite=True)
        diffs = []
        for f in sorted(out.rglob("*")):
            if f.is_file():
                ref = ROOT / "data" / "processed" / f.relative_to(out)
                if not ref.exists() and _ignored(ref):
                    continue  # a local note this checkout does not keep (a copy whose .gitignore lists it)
                same = ref.exists() and (f.read_text(errors="replace").replace("runs/index_check/", "data/processed/")
                                         == ref.read_text(errors="replace"))
                if not same:
                    diffs.append(str(f.relative_to(out)))
        print(f"index: --check: {len(diffs)} files differ from data/processed: {diffs}")
        return 1 if diffs else 0
    regenerate(sel, ROOT / "data" / "processed", overwrite=True)
    return 0



def _ignored(path: Path) -> bool:
    """True when git ignores the path in this checkout (False outside a git checkout)."""
    r = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(path)], capture_output=True)
    return r.returncode == 0


if __name__ == "__main__":
    sys.exit(main())
