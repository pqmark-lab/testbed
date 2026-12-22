"""One table from E2 runs: per (board, cell, profile, MTU, baud, crypto, cookie, RTO, retransmission window,
server mode, tags, server implementation, trial phase, resend throttle; campaign), the trials' handshake time,
flights, bytes and datagrams (with bytes per flight), fragments, retransmissions,
peak stack and heap, flash and static RAM.

    python -m orchestrator.e2_summary --e2 RUN1/e2.csv --e2 RUN2/e2.csv ...
        -> runs/e2_summary/<run1>+<n>/e2_summary.{csv,md,json} (git-ignored)

    python -m orchestrator.e2_summary --inputs-from data/processed/e2/e2_summary.json \\
        [--e2 NEW/e2.csv ...] --out-dir data/processed/e2 --overwrite
        the committed summary: its recorded inputs plus any new runs

Writing over a committed file needs --overwrite (orchestrator/outputs.py).

Reads each run's e2_flights.csv next to its e2.csv. Writes <name>.csv,
<name>.md and <name>.json. A group may hold one run only (no pooling across
runs; a second run of the same group is refused, as in e1_summary). The
campaign (manifest "campaign", orchestrator/run.py) is part of the group
(since 2026-10-27): campaigns that repeat a setting, e.g. two campaigns
that run one setting, keep one group each. A plain run (no campaign) whose
settings a campaign run repeats is superseded by it: it goes to the appendix
as "superseded by <run_id>" (since 2026-10-22; e2_main repeats the spike's
settings).

Validity: a run is excluded when its manifest says "valid": false or when
data/run_validity.csv (the ledger for runs whose manifests predate the
field; data/raw is never edited) marks it false. Excluded groups are listed
with their reason in an appendix (<name>.md) and under "excluded"
(<name>.json). The ledger's tags are added to the run's own.

Handshake time is the median over every trial whose handshake completed
(hs_result ok), whatever its echo did; app_ok counts the echoes.
"""

from __future__ import annotations

import argparse
import csv
import functools
import hashlib
import json
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from orchestrator import server_late as sl

KEY = ("board", "cell", "profile", "mtu", "baud", "crypto", "cookie", "rto_ms", "retrans_rn", "server_mode", "tags",
       "server_impl", "server_rto_ms", "server_retrans_rn", "trial_phase", "throttle")  # + the campaign
ROOT = Path(__file__).resolve().parents[1]
VALIDITY = ROOT / "data" / "run_validity.csv"
COLUMNS = ["board", "cell", "kex", "auth", "profile", "mtu", "baud", "crypto", "cookie", "rto_ms", "retrans_rn",
           "server_mode", "tags", "server_impl", "server_rto_ms", "server_retrans_rn", "trial_phase", "throttle", "campaign", "qualified",
           "trials", "ok",
           "hs_ok", "app_ok", "rate_bps_start",
           "handshake_ms_median", "handshake_ms_min", "handshake_ms_max", "hs_late", "hs_knock_on",
           "handshake_ms_median_as_measured", "round_trips", "flights", "flight_bytes", "bytes_up", "bytes_down",
           "datagrams_up", "datagrams_down", "fragments", "retransmissions", "timeouts", "app_retries",
           "server_retransmissions", "crc_drop_up", "crc_drop_down", "peak_stack",
           "peak_heap", "flash", "static_ram", "fw", "lib_commit", "run_id"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def baud_of(e2_csv: Path) -> str:
    """The data link's baud rate, from the board's banner in the run's e2.json
    (e2_capture); empty for host runs, whose link has no UART."""
    meta = e2_csv.with_name("e2.json")
    if not meta.exists():
        return ""
    return str((json.loads(meta.read_text()).get("banner") or {}).get("baud", ""))


def round_trips_v1(flights: list[dict[str, str]], trial: str) -> int:
    from orchestrator.e2_capture import round_trips
    return round_trips(flights, trial)


def median_int(vals: list[str]) -> str:
    return f"{statistics.median(int(v) for v in vals):g}" if vals else ""


def read_validity(path: Path = VALIDITY) -> dict[str, dict[str, str]]:
    return {r["run_id"]: r for r in read_csv(path)} if path.exists() else {}


def validity(e2_csv: Path, ledger: dict[str, dict[str, str]]) -> tuple[bool, str, str]:
    """(valid, reason, extra tags) of a run: its manifest's valid / valid_reason
    (runs since 2026-10-21), overridden by the ledger row for its run id."""
    valid, reason, tags = True, "", ""
    man = e2_csv.with_name("manifest.json")
    if man.exists():
        m = json.loads(man.read_text())
        if "valid" in m:
            valid, reason = bool(m["valid"]), m.get("valid_reason", "")
    row = ledger.get(e2_csv.parent.name)
    if row is not None:
        valid, reason, tags = row["valid"] == "true", row["reason"], row["tags"]
    return valid, reason, tags


def ground_of(e2_csv: Path) -> str:
    """The ground platform that ran the emulator and server (manifest "ground"; runs before 2026-10-30, and
    every run without the field, were the laptop's). Part of the group key, so two grounds never pool."""
    man = e2_csv.with_name("manifest.json")
    return ((json.loads(man.read_text()).get("ground") or {}).get("id", "laptop") if man.exists() else "laptop")


def campaign_name(e2_csv: Path) -> str:
    """The campaign of a run (its manifest's "campaign" block), or "" for a plain run."""
    man = e2_csv.with_name("manifest.json")
    return (json.loads(man.read_text()).get("campaign") or {}).get("campaign", "") if man.exists() else ""


def campaign_run(e2_csv: Path) -> str:
    """The campaign run id of a run (its manifest's "campaign" block), or "" for a plain run."""
    man = e2_csv.with_name("manifest.json")
    return (json.loads(man.read_text()).get("campaign") or {}).get("run_id", "") if man.exists() else ""


CAMPAIGN_DIRS = ("campaigns", "campaigns/final", "campaigns/ext")  # final matrix: campaigns/final/ (2026-11-07); extension: campaigns/ext/ (2026-11-17)


def campaign_file(commit: str, name: str, file_sha256: str | None = None) -> bytes:
    """The campaign file <name>.yaml as it was at a commit: campaigns/ or campaigns/final/ (2026-11-10: the lookup knew
    only campaigns/, so every final E2 run's index step failed); with file_sha256, the one whose content the runs
    recorded."""
    found = []
    for d in CAMPAIGN_DIRS:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{d}/{name}.yaml"], capture_output=True)
        if r.returncode == 0:
            if file_sha256 is None or hashlib.sha256(r.stdout).hexdigest() == file_sha256:
                return r.stdout
            found.append(r.stdout)
    if found:
        return found[0]  # the caller's hash check reports the mismatch
    raise subprocess.CalledProcessError(128, ["git", "show", f"{commit}:{{{','.join(CAMPAIGN_DIRS)}}}/{name}.yaml"])


@functools.cache
def planned_tags(commit: str, name: str, file_sha256: str) -> tuple[str, ...]:
    """Per run index, the tags a campaign planned, as scripts/e2_run.sh passes them (campaign tags, then its own)."""
    from orchestrator import campaign

    raw = campaign_file(commit, name, file_sha256)
    if hashlib.sha256(raw).hexdigest() != file_sha256:
        raise SystemExit(f"e2_summary: {name}.yaml at {commit[:7]} (campaigns/ or campaigns/final/) is not the file its runs recorded")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"{name}.yaml"
        path.write_bytes(raw)
        runs = campaign.load(path).runs
    return tuple(";".join(t for t in (p.get("tags") or "", "allow_rto_collapse" if p.get("allow_rto_collapse") else "")
                          if t) for p in runs)


def campaign_tags(e2_csv: Path) -> str:
    """The tags the campaign planned for a campaign run, or "" for a plain run."""
    man = e2_csv.with_name("manifest.json")
    c = (json.loads(man.read_text()).get("campaign") or {}) if man.exists() else {}
    if "commit" not in c:
        return ""
    from orchestrator import planned_tags as pt
    if not pt.history(c["commit"]):  # a tree without the run's commit (the public release copy): the table, announced
        t = pt.lookup(e2_csv.parent.name)
        if t is None:
            raise SystemExit(f"e2_summary: {e2_csv.parent.name}: no history for {c['commit'][:7]} and no planned_tags row")
        return t  # the table was built from the campaign file at the run's commit: it is the check (ruling 6, 2026-12-12)
    return planned_tags(c["commit"], c["campaign"], c["file_sha256"])[int(c["run_id"].rsplit("-", 1)[1])]


def hs_completed(r: dict[str, str]) -> bool:
    if r.get("hs_result", ""):
        return r["hs_result"] == "ok"
    return r["result"] not in ("hs_fail", "setup_fail", "unknown")


def sum_int(vals: list[str]) -> str:
    """Sum of the non-empty values, or empty if every one is empty (columns a run predates)."""
    got = [int(v) for v in vals if v != ""]
    return str(sum(got)) if got else ""


def rate_range(vals: list[str]) -> str:
    """The link rate at trial start: one value if all trials agree, else min-max; empty before stage 9."""
    got = sorted({float(v) for v in vals if v != ""})
    if not got:
        return ""
    return f"{got[0]:g}" if len(got) == 1 else f"{got[0]:g}-{got[-1]:g}"


def flight_bytes(flights: list[dict[str, str]], ok_trials: set[str]) -> str:
    """'115u 168d 1451u ...' per handshake flight, the median over ok trials,
    or 'varies' when the trials' flight sequences differ (loss, retransmission)."""
    seqs: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for f in flights:
        if f["phase"] == "hs" and f["trial"] in ok_trials:
            seqs[f["trial"]].append((f["dir"], int(f["bytes"])))
    if not seqs:
        return ""
    shapes = {tuple(d for d, _ in s) for s in seqs.values()}
    if len(shapes) != 1:
        return "varies"
    (shape,) = shapes
    cols = list(zip(*[[b for _, b in s] for s in seqs.values()]))
    return " ".join(f"{statistics.median(c):g}{'u' if d == 'up' else 'd'}" for d, c in zip(shape, cols))


def summarise(paths: list[Path], excluded: list[dict[str, object]] | None = None,
              ledger: dict[str, dict[str, str]] | None = None) -> list[dict[str, object]]:
    groups: dict[tuple[str, ...], tuple[Path, list[dict[str, str]]]] = {}
    ledger = read_validity() if ledger is None else ledger
    for p in paths:
        rows = read_csv(p)
        if not rows:
            continue
        valid, reason, extra_tags = validity(p, ledger)
        if not valid:
            if excluded is not None:
                excluded.append({"run_id": p.parent.name, "cell": rows[0]["cell"], "profile": rows[0]["profile"],
                                 "throttle": rows[0].get("throttle") or "off",
                                 "trials": len(rows), "tags": ";".join(t for t in (rows[0].get("tags", ""), extra_tags)
                                                                       if t),
                                 "reason": reason})
            continue
        if any(not r.get("tags", "") for r in rows) and (planned := campaign_tags(p)):
            rows = [r if r.get("tags", "") else r | {"tags": planned} for r in rows]
        baud = baud_of(p)
        # E2 schema 1 rows (stage 8) predate crypto / cookie / round_trips:
        # those images were portable C and the server sent its cookie. Schema
        # 1 and 2 rows predate rto_ms / retrans_rn / server_mode / tags: the
        # as-shipped wolfSSL timer and window, one server for the whole run.
        # Schema 1-3 rows predate stage 9: wolfSSL's example server, one pass
        # from emulator start (no trial markers), no app retries.
        old = {"crypto": "generic", "cookie": "on", "rto_ms": "1000", "retrans_rn": "3", "server_mode": "shared",
               "tags": "", "server_impl": "example", "server_rto_ms": "1000", "server_retrans_rn": "3",
               "trial_phase": "continuous", "throttle": "off"}
        rows = [old | {k: v for k, v in r.items() if v != "" or k not in old} | {"baud": baud} for r in rows]
        if extra_tags:
            rows = [r | {"tags": ";".join(t for t in (r["tags"], extra_tags) if t)} for r in rows]
        k = tuple(rows[0][c] for c in KEY) + (ground_of(p), campaign_name(p))
        if k in groups:
            raise SystemExit(f"e2_summary: {p} and {groups[k][0]} are the same group {k}; pass one")
        groups[k] = (p, rows)
    # a plain run whose settings a campaign run repeats is superseded by it (by the first, in run id order)
    by_settings: dict[tuple[str, ...], list[Path]] = defaultdict(list)
    for k, (p, _) in groups.items():
        if k[-1]:
            by_settings[k[:-1]].append(p)
    for k in [k for k in groups if not k[-1] and k[:-1] in by_settings]:
        p, rows = groups.pop(k)
        if excluded is not None:
            q = min(by_settings[k[:-1]], key=campaign_run)
            excluded.append({"run_id": p.parent.name, "cell": rows[0]["cell"], "profile": rows[0]["profile"],
                             "throttle": rows[0].get("throttle") or "off",
                             "trials": len(rows), "tags": rows[0].get("tags", ""),
                             "reason": f"superseded by {campaign_run(q)}"})
    out = []
    for k in sorted(groups):
        p, rows = groups[k]
        flights_path = p.with_name("e2_flights.csv")
        flights = read_csv(flights_path) if flights_path.exists() else []
        ok = [r for r in rows if r["result"] == "ok"]
        ok_trials = {r["trial"] for r in ok}
        done = [r for r in rows if hs_completed(r)]
        # the rule (2026-11-16, orchestrator/server_late.py): a server_late trial is not a valid duration
        # sample; the median leaves it out, the as-measured median and the counts are reported beside it
        late = sl.late_trials(p.parent)
        is_late = lambda r: int(r["trial"]) in late  # noqa: E731
        hs = [float(r["handshake_ms"]) for r in done if not is_late(r)]
        hs_all = [float(r["handshake_ms"]) for r in done]
        first = rows[0]
        out.append({
            "board": first["board"], "cell": first["cell"], "kex": first["kex"], "auth": first["auth"],
            "profile": first["profile"], "mtu": first["mtu"], "baud": first["baud"], "crypto": first["crypto"],
            "cookie": first["cookie"], "rto_ms": first["rto_ms"], "retrans_rn": first["retrans_rn"],
            "server_mode": first["server_mode"], "tags": first["tags"], "server_impl": first["server_impl"],
            "server_rto_ms": first["server_rto_ms"], "server_retrans_rn": first["server_retrans_rn"],
            "trial_phase": first["trial_phase"], "throttle": first["throttle"], "campaign": k[-1],
            "qualified": qualified(first),
            "trials": len(rows), "ok": len(ok),
            "hs_ok": len(done),
            "app_ok": sum((r.get("app_result", "") or ("ok" if r["result"] in ("ok", "stack_saturated") else "")) == "ok"
                          for r in rows),
            "rate_bps_start": rate_range([r.get("rate_bps_start", "") for r in rows]),
            "handshake_ms_median": f"{statistics.median(hs):.1f}" if hs else "",
            "handshake_ms_min": f"{min(hs):.1f}" if hs else "", "handshake_ms_max": f"{max(hs):.1f}" if hs else "",
            "hs_late": sum(is_late(r) for r in done) if sl.has_margin(p.parent) else "",
            "hs_knock_on": sum(is_late(r) and not hs_completed(r) for r in rows) if sl.has_margin(p.parent) else "",
            "handshake_ms_median_as_measured": f"{statistics.median(hs_all):.1f}" if hs_all else "",
            "round_trips": median_int([str(r["round_trips"]) if r.get("round_trips", "") != "" else
                                       str(round_trips_v1(flights, r["trial"])) for r in ok]),
            "flights": median_int([r["flights"] for r in ok]), "flight_bytes": flight_bytes(flights, ok_trials),
            "bytes_up": median_int([r["bytes_up"] for r in ok]), "bytes_down": median_int([r["bytes_down"] for r in ok]),
            "datagrams_up": median_int([r["datagrams_up"] for r in ok]),
            "datagrams_down": median_int([r["datagrams_down"] for r in ok]),
            "fragments": median_int([r["fragments"] for r in ok]),
            "retransmissions": sum(int(r["retransmissions"]) for r in rows),
            "timeouts": sum(int(r["timeouts"]) for r in rows),
            "app_retries": sum_int([r.get("app_retries", "") for r in rows]),
            "server_retransmissions": sum_int([r.get("server_retransmissions", "") for r in rows]),
            "crc_drop_up": sum_int([r.get("crc_drop_up", "") for r in rows]),
            "crc_drop_down": sum_int([r.get("crc_drop_down", "") for r in rows]),
            "peak_stack": max((int(r["peak_stack"]) for r in rows), default=""),
            "peak_heap": max((int(r["peak_heap"]) for r in rows), default=""),
            "flash": first["flash"], "static_ram": first["static_ram"], "fw": first["fw"],
            "lib_commit": first["lib_commit"], "run_id": first["run_id"],
        })
    return out


@functools.cache
def _registry():
    from orchestrator.registry import load
    return load()


SERVER_ENTRY = {"e2_server": "own", "example": "example"}  # server_impl -> orchestrator/registry servers.yaml


@functools.cache
def _descends(fw: str, since: str) -> bool:
    """Whether firmware commit fw (12 hex, maybe -dirty) is `since` or a descendant of it."""
    import subprocess
    r = subprocess.run(["git", "merge-base", "--is-ancestor", since, fw.split("-")[0]], cwd=ROOT,
                       capture_output=True)
    return r.returncode == 0


def _qualified_since(fw: str, since: str, crypto: str) -> bool:
    """Whether fw is `since` or descends from it. A tree without the history (the public release copy; ruling 6 of
    2026-12-12) cannot ask git: there the qualification rule's recorded answer for the stack at fw is read from
    data/processed/qualified_at.csv (tests/orchestrator/test_e2_qualified_table.py: the same answer on every row here)."""
    from orchestrator import planned_tags as pt, qualified_at as qa
    if pt.history(since):
        return _descends(fw, since)
    return not qa.table_unqualified(fw.split("-")[0], [("e2_since", "wolfssl", crypto)])


def qualified(row: dict[str, str]) -> str:
    """yes / no (docs/ONBOARDING.md): the client stack's and the server's registry flags, and no
    unqualified tag (a run of a campaign with allow_unqualified: true). A stack qualified after the
    fact (registry qualified_since: the commit of its qualification) counts only for runs whose fw
    descends from that commit: earlier runs keep no, whatever was checked later."""
    reg = _registry()
    impl = reg.libraries["wolfssl"]["impls"].get(row["crypto"], {})
    since = impl.get("qualified_since")
    q = (impl.get("qualified", False) and (not since or _qualified_since(str(row.get("fw", "")), since, row["crypto"]))
         and reg.servers.get(SERVER_ENTRY.get(row["server_impl"], ""), {}).get("qualified", False)
         and "unqualified" not in str(row.get("tags", "")).split(";"))
    return "yes" if q else "no"


PAIR_KEY = ("board", "cell", "kex", "auth", "profile", "mtu", "baud", "crypto", "cookie", "rto_ms", "retrans_rn",
            "server_impl", "server_rto_ms", "server_retrans_rn", "trial_phase")


def throttle_gaps(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Throttle-on groups with no throttle-off group of the same settings (tags and server mode aside)."""
    off = {tuple(r[k] for k in PAIR_KEY) for r in rows if r["throttle"] == "off"}
    return [r for r in rows if r["throttle"] == "on" and tuple(r[k] for k in PAIR_KEY) not in off]


def markdown(rows: list[dict[str, object]], excluded: list[dict[str, object]] | None = None) -> str:
    head = ["cell", "kex", "auth", "profile", "baud", "crypto", "cookie", "RTO ms", "RN", "server", "tags",
            "server impl", "server RTO ms", "server RN", "trial phase", "throttle", "qualified", "rate at start (bit/s)", "ok",
            "handshake ok", "echo ok", "handshake ms (median, min-max; completed handshakes, in step)",
            "late-server trials: completed / failed (knock-on); median as measured",
            "round trips", "flights",
            "bytes per flight (u = client to server)", "bytes up / down", "datagrams up / down", "fragments",
            "retx", "app retries", "server retx", "CRC drops up / down", "peak stack", "peak heap", "flash",
            "static RAM", "campaign"]
    lines = ["# E2 summary", "", "Generated by `orchestrator/e2_summary.py`; columns in `orchestrator/schema.md` (E2).",
             "", "A campaign run's planned tags come from its campaign file as it was at the run's commit; in a tree "
             "without that history, from `data/processed/e2/planned_tags.csv`, which was built that way and is "
             "checked fresh where the history is.", "", "Handshake times leave out **late-server trials** (the rule of 2026-11-16; "
             "`orchestrator/server_late.py`): trials whose server was ready less than 100 ms before their first "
             "datagram, or after it, so their first ClientHello could meet the previous trial's server (the ground's "
             "late swap, 2026-11-05 to 2026-11-16; one RTO, +5 s, on a completed trial). The next column gives their "
             "count (completed / failed, a failure there being a knock-on failure) and the median as measured with "
             "them. \"n/a\": the run predates the margin record (2026-10-30), so lateness is unknown; runs before "
             "2026-11-05 predate the late swap.", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in [
            r["cell"], r["kex"], r["auth"], f"{r['profile']} (MTU {r['mtu']})", r["baud"], r["crypto"], r["cookie"],
            r["rto_ms"], r["retrans_rn"], r["server_mode"], r["tags"], r["server_impl"], r["server_rto_ms"],
            r["server_retrans_rn"], r["trial_phase"], r["throttle"], r["qualified"], r["rate_bps_start"], f"{r['ok']}/{r['trials']}",
            f"{r['hs_ok']}/{r['trials']}", f"{r['app_ok']}/{r['trials']}",
            f"{r['handshake_ms_median']} ({r['handshake_ms_min']}-{r['handshake_ms_max']})",
            ("n/a (no margin)" if r["hs_late"] == "" else "–" if not (r["hs_late"] or r["hs_knock_on"]) else
             f"{r['hs_late']} / {r['hs_knock_on']}; {r['handshake_ms_median_as_measured']}"), r["round_trips"],
            r["flights"],
            r["flight_bytes"], f"{r['bytes_up']} / {r['bytes_down']}", f"{r['datagrams_up']} / {r['datagrams_down']}",
            r["fragments"], r["retransmissions"], r["app_retries"], r["server_retransmissions"],
            f"{r['crc_drop_up']} / {r['crc_drop_down']}" if r["crc_drop_up"] != "" else "", r["peak_stack"], r["peak_heap"], r["flash"], r["static_ram"], r["campaign"],
        ]) + " |")
    gaps = throttle_gaps(rows)
    if gaps:
        lines += ["", "## Throttle matrix: groups without a throttle-off partner", "",
                  "Throttle-on groups with no throttle-off group of the same settings (cell, profile, MTU, crypto, "
                  "cookie, both sides' RTO and window, server, trial phase), so no paired throttle comparison. Not "
                  "re-run (decision of 2026-10-25); the within-campaign window pairs cover these settings.", "",
                  "| cell | profile | RTO ms | RN | server RN | trial phase | run |", "|---|---|---|---|---|---|---|"]
        lines += [f"| {r['cell']} | {r['profile']} (MTU {r['mtu']}) | {r['rto_ms']} | {r['retrans_rn']} | "
                  f"{r['server_retrans_rn']} | {r['trial_phase']} | {r['run_id']} |" for r in gaps]
    boards = sorted({str(r["board"]) for r in rows})
    lines += ["", f"Boards: {', '.join(boards)}. Runs: " + ", ".join(sorted({str(r['run_id']) for r in rows})) + "."]
    if excluded:
        lines += ["", "## Appendix: excluded runs (not valid)", "",
                  "Listed for the record; their groups are not in the table above. Validity comes from the run's "
                  "manifest (`valid`, since 2026-10-21) or from `data/run_validity.csv`.", "",
                  "| run | cell | profile | throttle | trials | tags | reason |", "|---|---|---|---|---|---|---|"]
        for x in excluded:
            lines.append(f"| {x['run_id']} | {x['cell']} | {x['profile']} | {x.get('throttle', 'off')} | {x['trials']} "
                         f"| {x['tags']} | {x['reason']} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--e2", type=Path, action="append", default=[], help="a run's e2.csv; repeat")
    ap.add_argument("--inputs-from", type=Path, help="a summary JSON whose recorded inputs are added first")
    ap.add_argument("--out-dir", type=Path, help="default: runs/e2_summary/<run>[+n]/ (git-ignored)")
    ap.add_argument("--name", default="e2_summary")
    ap.add_argument("--overwrite", action="store_true", help="allow replacing committed outputs")
    args = ap.parse_args(argv)
    from orchestrator.outputs import default_out_dir, refuse_tracked
    if args.inputs_from is not None:
        recorded = [Path(p) for p in json.loads(args.inputs_from.read_text())["inputs"]]
        args.e2 = recorded + [p for p in args.e2 if p not in recorded]
    if not args.e2:
        ap.error("give --e2 RUN/e2.csv (repeat) and/or --inputs-from SUMMARY.json")
    if args.out_dir is None:
        args.out_dir = default_out_dir("e2_summary", args.e2)
    if refuse_tracked([args.out_dir / f"{args.name}.{x}" for x in ("csv", "md", "json")], args.overwrite,
                      "e2_summary"):
        return 2
    excluded: list[dict[str, object]] = []
    rows = summarise(args.e2, excluded)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with (args.out_dir / f"{args.name}.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (args.out_dir / f"{args.name}.md").write_text(markdown(rows, excluded))
    (args.out_dir / f"{args.name}.json").write_text(json.dumps(
        {"groups": rows, "excluded": excluded, "inputs": [str(p) for p in args.e2]}, indent=2) + "\n")
    print(f"e2_summary: {len(rows)} groups ({len(excluded)} runs excluded) -> {args.out_dir}/{args.name}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
