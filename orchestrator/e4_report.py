"""E4 report tables (stage 17, 2026-11-03): firmware-signature delivery and verification on the L552.

    python -m orchestrator.e4_report [--sizes] [--write docs/e4_report.md]

Sources (data/raw/e4, each campaign's runs at its latest commit):
  * the verifiers' on-target self-tests (``*_e4test_<scheme>_fw89473c4a*``, e4test.json): verify time after delivery,
    the scheme's own hashing during delivery, peak stack;
  * e4_main_g1 (its ideal block; its leo_broad block was rerun as e4_main_g1b on the bounded-read fix), e4_main_g1b
    (leo_broad 240), e4_main_g2 (leo_narrow 240), e4_resume (leo_narrow phase 0; leo_narrow 240 with a second pass):
    per trial e2_e4.csv (delivery and verify marks, chunks, repeats) and e2_energy.csv (delivery and verify energy);
  * --sizes: flash and RAM the verifier adds, from images built now at HEAD with final_e4_main_g2's make arguments, E4=<scheme>
    against E4=none (arm-none-eabi-size: text + data flash, data + bss RAM), written to data/processed/e4/sizes.json.

Trial classes: ``delivered`` (the image and signature arrived and were verified: valid, or invalid for the run's
corrupted last trial, which is expected rejected), ``pass ended`` (result timeout: no progress for the client's app
timeout, the pass over; the decision of 2026-11-03), anything else ``failed``. Completion = delivered / trials.
Times and energies are medians (range) over delivered trials. Energies are at the PPK2's 3.3 V setpoint (scaled from
the VREFINT value used at capture, as orchestrator/e3_report.py). Sample gaps: a trial's PPK2 pulse and its counter
time differ by a rate that is constant within a run (the PPK2's sample clock against the MCU's: on the leo_narrow
runs -373 to -1037 ppm per run median, corrected 2026-11-14), so on trials of very different lengths (150-400 s) an absolute test would flag
drift (orchestrator/e3_report.py's absolute GAP_MS suits E3's equal-length trials). Here a trial's pulse - counter is
compared with its run's median rate times the trial's counter time; a residual beyond GAP_MS means lost samples
(sample_gap) and the trial's energies are left out (counted).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

from orchestrator import campaign as cmp
from orchestrator import server_late as sl

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "e4"
SIZES = ROOT / "data" / "processed" / "e4" / "sizes.json"
SCHEMES = ["ecdsa", "lms", "mldsa44", "mldsa44_extmu", "slhdsa128s"]
NAMES = {"ecdsa": "ECDSA P-256", "lms": "LMS L1 H10 W8", "mldsa44": "ML-DSA-44",
         "mldsa44_extmu": "ML-DSA-44 external-μ", "slhdsa128s": "SLH-DSA-SHAKE-128s"}
SIG_B = {"ecdsa": 64, "lms": 1456, "mldsa44": 2420, "mldsa44_extmu": 2420, "slhdsa128s": 7856}
PK_B = {"ecdsa": 64, "lms": 60, "mldsa44": 1312, "mldsa44_extmu": 1312, "slhdsa128s": 32}
IMAGE_B = 65536
SELFTEST_FW = "89473c4a"
GAP_MS = 50.0
V_BUDGET = 3.3
# (campaign, the arm's label, the run filter): the report's link conditions
ARMS = [("e4_main_g1", "ideal", lambda p: p["profile"] == "ideal"),
        ("e4_main_g1b", "leo_broad, phase 240", lambda p: True),
        ("e4_main_g2", "leo_narrow, phase 240", lambda p: True),
        ("e4_resume", "leo_narrow, phase 0", lambda p: p.get("e4_resume_gap_s") is None),
        ("e4_resume", "leo_narrow, phase 240 + 2nd pass after 5 s (same session across a short gap)",
         lambda p: p.get("e4_resume_gap_s") is not None),
        ("e4_resume40", "leo_narrow, phase 240 + 2nd pass after 40 s (new session after loss of signal)",
         lambda p: p.get("e4_resume_gap_s") is not None)]

# The final matrix (tag final-2026-11-07-complete; campaigns/final): python -m orchestrator.e4_report --final
FINAL_ARMS = [("final_e4_main_g1", "ideal", lambda p: p["profile"] == "ideal"),
              ("final_e4_main_g1", "leo_broad, phase 240", lambda p: p["profile"] == "leo_broad"),
              # re-measured after the late-server fix (the decision of 2026-11-17): final_e4_main_g2's runs had
              # 10-16 of 20 trials per scheme start against the previous trial's server; superseded in run_validity.csv
              ("e4_g2p240_rerun", "leo_narrow, phase 240", lambda p: True),
              ("final_e4_resume40", "leo_narrow, phase 240 + 2nd pass after 40 s (new session after loss of signal)",
               lambda p: p.get("e4_resume_gap_s") is not None)]
FINAL_CSV = ROOT / "data" / "processed" / "e4" / "final_e4_arms.csv"
# per scheme: verification in the final link runs and in the self-tests (a source the report's prose can cite; item 5)
FINAL_VERIFY_CSV = ROOT / "data" / "processed" / "e4" / "final_e4_verify.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def campaign_runs(name: str) -> list[Path]:
    """The campaign's runs at its latest commit (an earlier attempt's, e.g. e4_main_g2's first at c89d1b7f, stay in
    data/raw but are not this report's)."""
    by_commit: dict[str, list[tuple[str, Path]]] = {}
    for man in sorted(RAW.rglob("manifest.json")):
        m = json.loads(man.read_text())
        camp = m.get("campaign") or {}
        if camp.get("campaign") == name:
            by_commit.setdefault(camp.get("commit", ""), []).append((m.get("written", ""), man.parent))
    if not by_commit:
        return []
    latest = max(by_commit.values(), key=lambda runs: max(w for w, _ in runs))
    return [run for _, run in sorted(latest, key=lambda x: str(x[1]))]


def run_params(run: Path) -> dict:
    camp = json.loads((run / "manifest.json").read_text())["campaign"]
    return cmp.load(cmp.file_of(camp['campaign'], ROOT)).runs[int(camp["index"])]


def trial_class(result: str) -> str:
    return "delivered" if result in ("valid", "invalid") else "pass_ended" if result == "timeout" else "failed"


def run_trials(run: Path) -> list[dict]:
    """One row per trial: class, delivery and verify time and energy, chunks, repeats, sessions (resume)."""
    e4 = read_csv(run / "e2_e4.csv")
    en = {r["trial"]: r for r in read_csv(run / "e2_energy.csv")}
    sess: dict[str, list[dict[str, str]]] = {}
    for r in read_csv(run / "e2_e4_pass.csv"):
        sess.setdefault(r["trial"], []).append(r)
    # the time from the trial's start (its marker) to the end of its first pass, with --passes 2 (link_trials.csv)
    p1 = {r["trial"]: (float(r["pass1_close_t_s"]) - float(r["t_s"])) * 1e3
          for r in read_csv(run / "link_trials.csv") if r.get("pass1_close_t_s") and r["end"] != "open"}
    rates = [(float(e["pulse_ms"]) - float(e["total_ms"])) / float(e["total_ms"]) for e in en.values()
             if e.get("pulse_ms") and float(e["total_ms"]) > 0]
    rate = st.median(rates) if rates else 0.0
    late = sl.late_trials(run)  # the rule, 2026-11-16: a server_late trial lost one RTO of its pass to the swap
    out = []
    for r in e4:
        e = en.get(r["trial"], {})
        gap = bool(e) and abs(float(e["pulse_ms"]) - float(e["total_ms"]) * (1.0 + rate)) > GAP_MS
        scale = V_BUDGET / float(e["v_supply"]) if e.get("v_supply") else 1.0
        s = sess.get(r["trial"], [])
        out.append({"trial": int(r["trial"]), "result": r["result"], "class": trial_class(r["result"]),
                    "server_late": int(r["trial"]) in late,
                    "delivery_s": float(r["delivery_ms"]) / 1e3 if r["delivery_ms"] else None,
                    "verify_ms": float(r["verify_ms"]) if r["verify_ms"] else None,
                    "delivery_mj": float(e["delivery_mj"]) * scale if e.get("delivery_mj") and not gap else None,
                    "verify_mj": float(e["verify_mj"]) * scale if e.get("verify_mj") and not gap else None,
                    "sample_gap": gap, "chunks": int(r["chunks"]), "repeats": int(r["repeats"]),
                    "sessions": len(s), "chunks_per_session": [int(x["chunks"]) for x in s],
                    # the delivery ended after pass 1 closed (the dl_end mark and the marker both start the trial's clock)
                    "crossed": r["trial"] in p1 and r["dl_end_ms"] != "" and float(r["dl_end_ms"]) > p1[r["trial"]]})
    return out


def med_range(xs: list[float], fmt: str) -> str:
    xs = [x for x in xs if x is not None]
    if not xs:
        return "—"
    return f"{format(st.median(xs), fmt)} ({format(min(xs), fmt)}–{format(max(xs), fmt)})"


def med_num(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 6) if xs else None


def arm_rows() -> list[dict]:
    rows = []
    for camp, label, keep in ARMS:
        for run in campaign_runs(camp):
            p = run_params(run)
            if not keep(p):
                continue
            t = run_trials(run)
            # the rule (2026-11-16, orchestrator/server_late.py): a server_late trial started against the
            # previous trial's server and lost one RTO of its pass, so it is not a valid sample for any time or energy
            # here (on a pass profile its delivery also ran later in the pass); counts and the as-measured delivery
            # median are kept beside, and its outcomes are counted apart (a pass end or failure there may be knock-on)
            d_all = [x for x in t if x["class"] == "delivered"]
            d = [x for x in d_all if not x["server_late"]]
            lt = [x for x in t if x["server_late"]]
            rows.append({"campaign": camp, "arm": label, "run": run.name, "scheme": p["e4"], "trials": len(t),
                         "server_late": len(lt), "late_delivered": sum(x["class"] == "delivered" for x in lt),
                         "late_pass_ended": sum(x["class"] == "pass_ended" for x in lt),
                         "late_failed": sum(x["class"] == "failed" for x in lt),
                         "delivery_s_median_as_measured": med_num([x["delivery_s"] for x in d_all]),
                         "delivered": len(d_all), "delivered_in_step": len(d), "pass_ended": sum(x["class"] == "pass_ended" for x in t),
                         "failed": sum(x["class"] == "failed" for x in t),
                         "corrupt_rejected": any(x["result"] == "invalid" for x in t),
                         "delivery_s_median": med_num([x["delivery_s"] for x in d]),
                         "delivery_mj_median": med_num([x["delivery_mj"] for x in d]),
                         "verify_mj_median": med_num([x["verify_mj"] for x in d]),
                         "delivery_s": med_range([x["delivery_s"] for x in d], ".1f"),
                         "delivery_mj": med_range([x["delivery_mj"] for x in d], ".0f"),
                         "verify_mj": med_range([x["verify_mj"] for x in d], ".2f"),
                         "repeats": med_range([float(x["repeats"]) for x in d], ".0f"),
                         "sample_gap": sum(x["sample_gap"] for x in t),
                         "new_sessions": sum(1 for x in t if x["sessions"] > 1),
                         "crossers": [x for x in t if x["sessions"] > 1]})
    return rows


def selftests() -> dict[str, dict]:
    out = {}
    for s in SCHEMES:
        runs = sorted(RAW.rglob(f"*_e4test_{s}_fw{SELFTEST_FW}*/e4test.json"))
        if not runs:
            continue
        j = json.loads(runs[-1].read_text())
        rows = {(r["case"], r["op"]): r for r in j["rows"]}
        out[s] = {"update_ms": rows[("valid", "update")]["ms"], "verify_ms": rows[("valid", "finish")]["ms"],
                  "reject_ms": rows[("corrupt", "finish")]["ms"],
                  "stack": max(r["stack_bytes"] for r in j["rows"]), "run": runs[-1].parent.name}
    return out


def build_sizes() -> dict:
    """Flash and RAM each verifier adds: images built now (HEAD) with final_e4_main_g2's make arguments (the
    final campaign's file; the same arguments as e4_main_g2's, which a reviewed sizes were built from)."""
    p = cmp.load(ROOT / "campaigns" / "final" / "final_e4_main_g2.yaml").runs[0]
    base = ["make", "-s", "-C", "firmware/e2_client", f"BOARD={p['board']}", f"CELL={p['cell']}", f"CRYPTO={p['crypto']}",
            f"TRIALS={p['trials']}", f"SEED={p['seed']}", f"MTU={p['mtu']}", f"BAUD={p['baud']}",
            f"RTO_MS={p['client_rto_ms']}", f"RETRANS_RN={p['client_retrans_rn']}", f"THROTTLE={p['throttle']}",
            f"APP_TIMEOUT_MS={p['app_timeout_ms']}", "FIRST_TRIAL=0", f"IDLE={p['idle']}"]
    env = {**os.environ, "PATH": f"/opt/arm-gnu-toolchain-13.3.rel1/bin:{os.environ['PATH']}"}
    out = {"commit": subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, capture_output=True,
                                    text=True, check=True).stdout.strip(), "make": base[1:], "sizes": {}}
    for s in ["none"] + SCHEMES:
        args = base + [f"E4={s}"]
        subprocess.run(args, cwd=ROOT, env=env, check=True, capture_output=True)
        elf = subprocess.run(args + ["elf-path"], cwd=ROOT, env=env, check=True, capture_output=True,
                             text=True).stdout.strip()
        txt = subprocess.run(["arm-none-eabi-size", "-A", elf], env=env, check=True, capture_output=True,
                             text=True).stdout
        sec = {m.group(1): int(m.group(2)) for m in re.finditer(r"^(\.\S+)\s+(\d+)\s+\d+", txt, re.M)}
        flash = sum(v for k, v in sec.items() if k in (".isr_vector", ".text", ".rodata", ".ARM.exidx", ".data",
                                                          ".init_array", ".fini_array", ".preinit_array"))
        ram = sec.get(".data", 0) + sec.get(".bss", 0)
        out["sizes"][s] = {"flash": flash, "ram": ram, "sections": sec}
    SIZES.parent.mkdir(parents=True, exist_ok=True)
    SIZES.write_text(json.dumps(out, indent=1) + "\n")
    return out


def link_verify() -> dict[str, tuple[float | None, float | None]]:
    """Per scheme, the median verify time (ms) of the link runs of this block's arms: (valid, the corrupted trial's
    reject). Added 2026-11-14 for a review: the self-tests and the link runs are different builds and differ."""
    by: dict[str, dict[str, list[float]]] = {}
    for camp, _label, keep in ARMS:  # the arms' own run filters (a review, 2026-11-15: superseded runs left out)
        for run in campaign_runs(camp):
            if not keep(run_params(run)):
                continue
            sch = run_params(run).get("e4")
            for t in run_trials(run):
                if t["class"] == "delivered" and t["verify_ms"] is not None:
                    by.setdefault(sch, {}).setdefault(t["result"], []).append(t["verify_ms"])
    return {s: (st.median(v["valid"]) if v.get("valid") else None, st.median(v["invalid"]) if v.get("invalid") else None)
            for s, v in by.items()}


def tables() -> str:
    stt = selftests()
    lv = link_verify()
    sz = json.loads(SIZES.read_text()) if SIZES.exists() else None
    L = ["### Verifiers on the board", ""]
    if stt:
        L += [f"On-target self-tests (fw `{SELFTEST_FW}`, the committed vectors; `e4test.json`). Delivery-time hashing "
              "is the scheme's own work while chunks arrive (every image also streams SHA-256 of the image, ~27 ms, to "
              "record which image it verified; that is in no total except ECDSA's, where it is the scheme's digest). "
              "The last two columns are the same verification in this block's link runs (median over delivered "
              "trials; a different build from the self-tests, so the two differ, LMS most: the cause is not "
              "established).", ""]
    else:  # a tree without the self-test runs (the 1.0 release: they predate the final firmware; ruling 2, 2026-12-12)
        L += ["Verification in this block's link runs (median over delivered trials).", ""]
    head = ["scheme", "signature", "public key", "signature share of image + signature"]
    if stt:
        head += ["hashing during delivery", "verify after delivery", "total board work", "reject", "peak stack"]
    if sz:
        head += ["flash added", "RAM added"]
    head += ["verify in the link runs", "reject in the link runs"]
    L += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in SCHEMES:
        t = stt.get(s)
        if t is None and (stt or s not in lv):
            continue
        cells = [NAMES[s], f"{SIG_B[s]} B", f"{PK_B[s]} B", f"{100 * SIG_B[s] / (IMAGE_B + SIG_B[s]):.1f} %"]
        if stt:
            during = {"ecdsa": t["update_ms"], "mldsa44_extmu": t["update_ms"] - stt["mldsa44"]["update_ms"]}.get(s, 0.0)
            cells += [f"{during:.1f} ms" if during else "— (staged)", f"{t['verify_ms']:.1f} ms",
                      f"**{during + t['verify_ms']:.1f} ms**", f"{t['reject_ms']:.1f} ms", f"{t['stack'] / 1024:.1f} KiB"]
        if sz:
            cells += [f"+{(sz['sizes'][s]['flash'] - sz['sizes']['none']['flash']) / 1024:.1f} KiB",
                      f"+{(sz['sizes'][s]['ram'] - sz['sizes']['none']['ram']) / 1024:.1f} KiB"]
        cells += ["—" if x is None else f"{x:.2f} ms" for x in lv.get(s, (None, None))]
        L.append("| " + " | ".join(cells) + " |")
    if sz:
        L += ["", f"Flash (text + rodata + data) and RAM (data + bss) against the E4=none image, built at "
              f"`{sz['commit']}` with final_e4_main_g2's make arguments (`data/processed/e4/sizes.json`). The staging schemes' "
              "RAM includes the 64 KiB image buffer; external-μ and ECDSA stream and stage nothing."]
    L += ["", "### Delivery and verification per link", "",
          "Delivered = verified (the run's corrupted last trial counts: delivered and rejected). Pass ended = no "
          "progress for the client's 30 s app timeout, the pass over. Medians (range) over delivered trials; energies "
          "at 3.3 V.", "",
          "| link | scheme | delivered | pass ended | delivery time | delivery energy | verify energy | repeated chunks | "
          "corrupted rejected | energy excluded (sample gap) |", "|---|---|---|---|---|---|---|---|---|---|"]
    rows = arm_rows()
    order = {s: i for i, s in enumerate(SCHEMES)}
    for r in sorted(rows, key=lambda r: ([a[1] for a in ARMS].index(r["arm"]), order[r["scheme"]])):
        L.append(f"| {r['arm']} | {NAMES[r['scheme']]} | **{r['delivered']}/{r['trials']}** | {r['pass_ended']} | "
                 f"{r['delivery_s']} s | {r['delivery_mj']} mJ | {r['verify_mj']} mJ | {r['repeats']} | "
                 f"{'yes' if r['corrupt_rejected'] else 'NO'} | {r['sample_gap']} |")
    res = [r for r in rows if "2nd pass" in r["arm"]]
    if res:
        L += ["", "### The resume arms' sessions", "",
              "| gap | scheme | trials past pass 1 | in the same session after the gap | in a new session | "
              "chunks per session (new-session trials) |", "|---|---|---|---|---|---|"]
        for r in sorted(res, key=lambda r: (r["campaign"], order[r["scheme"]])):
            run = next(x for x in campaign_runs(r["campaign"]) if x.name == r["run"])
            t = run_trials(run)
            past = sum(1 for x in t if x["crossed"] or x["sessions"] > 1)
            gap = "40 s" if r["campaign"].endswith("e4_resume40") else "5 s"  # final_e4_resume40 too (2026-11-12)
            L.append(f"| {gap} | {NAMES[r['scheme']]} | {past} | {past - r['new_sessions']} | {r['new_sessions']} | "
                     + ", ".join(f"trial {x['trial']}: " + " + ".join(map(str, x["chunks_per_session"]))
                                 for x in r["crossers"]) + " |")
    return "\n".join(L) + "\n"


REPORT = ROOT / "docs" / "e4_report.md"


def arms_csv(rows: list[dict]) -> str:
    fh = io.StringIO()
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return fh.getvalue()


def has_markers(doc: str, final: bool) -> bool:
    """False only when both markers of the block are absent. The earlier campaigns' block is optional (the 1.0 release
    cuts that half of the report, the decision of 2026-12-12); a lone marker is a broken block, not an absent
    one, and replace_block reports it."""
    tag = "e4_report final" if final else "e4_report"
    return f"<!-- {tag} begin -->" in doc or f"<!-- {tag} end -->" in doc


def replace_block(doc: str, final: bool, t: str) -> str | None:
    tag = "e4_report final" if final else "e4_report"
    b, e = f"<!-- {tag} begin -->\n", f"<!-- {tag} end -->"
    if b not in doc or e not in doc:
        return None
    return doc[:doc.index(b) + len(b)] + t + doc[doc.index(e):]


def verify_csv() -> str:
    """final_e4_verify.csv: scheme, the link runs' median verify and reject ms (this block's arms), the self-tests'."""
    lv, stt = link_verify(), selftests()
    rows = [{"scheme": s, "verify_ms_link": "" if lv.get(s, (None, None))[0] is None else f"{lv[s][0]:.2f}",
             "reject_ms_link": "" if lv.get(s, (None, None))[1] is None else f"{lv[s][1]:.2f}",
             "verify_ms_selftest": f"{stt[s]['verify_ms']:.1f}" if s in stt else "",
             "reject_ms_selftest": f"{stt[s]['reject_ms']:.1f}" if s in stt else ""} for s in SCHEMES]
    if not stt:  # a tree without the self-test runs: no self-test columns (ruling 2 of 2026-12-12)
        rows = [{k: v for k, v in r.items() if not k.endswith("_selftest")} for r in rows]
    return arms_csv(rows)


def check(report: Path) -> int:
    """Regenerate both blocks of `report` (the final campaigns' and the earlier ones') and final_e4_arms.csv in memory;
    write nothing. 0 if all are up to date, 1 if any is stale. sizes.json (built images) is not regenerated."""
    global ARMS
    saved, stale, doc = ARMS, [], report.read_text()
    try:
        for final in (True, False):
            ARMS = FINAL_ARMS if final else saved
            if final:
                text = arms_csv(arm_rows())
                if not FINAL_CSV.exists() or FINAL_CSV.read_text() != text:
                    stale.append(str(FINAL_CSV.relative_to(ROOT)))
                if not FINAL_VERIFY_CSV.exists() or FINAL_VERIFY_CSV.read_text() != verify_csv():
                    stale.append(str(FINAL_VERIFY_CSV.relative_to(ROOT)))
            if not final and not has_markers(doc, final):
                print(f"e4_report: {report.name}: no earlier campaigns' block (optional; a report without that half)")
                continue
            new = replace_block(doc, final, tables())
            if new is None:
                stale.append(f"{report.name}: no {'final ' if final else ''}block")
            elif new != doc:
                stale.append(f"{report.name}: the {'final' if final else 'earlier campaigns'}' block")
    finally:
        ARMS = saved
    for x in stale:
        print(f"e4_report: STALE {x}")
    print(f"e4_report: {report.name}: {'up to date' if not stale else f'{len(stale)} stale'}")
    return 1 if stale else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", action="store_true", help="build the images and write data/processed/e4/sizes.json")
    ap.add_argument("--write", type=Path, help="replace the tables block of this report")
    ap.add_argument("--final", action="store_true",
                    help="the final campaigns' arms (campaigns/final); also writes data/processed/e4/final_e4_arms.csv")
    ap.add_argument("--check", action="store_true", help="regenerate both blocks of the report (--write, default "
                    "docs/e4_report.md) and final_e4_arms.csv in memory; exit 1 if any is stale; writes nothing")
    a = ap.parse_args(argv)
    if a.check:
        return check(a.write or REPORT)
    if a.final:
        global ARMS
        ARMS = FINAL_ARMS
        rows = arm_rows()
        FINAL_CSV.parent.mkdir(parents=True, exist_ok=True)
        with FINAL_CSV.open("w", newline="") as fh:
            fh.write(arms_csv(rows))
        FINAL_VERIFY_CSV.write_text(verify_csv())
        print(f"e4_report: {len(rows)} arm rows -> {FINAL_CSV.relative_to(ROOT)}", file=sys.stderr)
    if a.sizes:
        build_sizes()
    if a.write is not None and not a.final and not has_markers(a.write.read_text(), False):
        print(f"e4_report: {a.write} has no earlier campaigns' block (optional); nothing written", file=sys.stderr)
        return 0
    t = tables()
    if a.write is None:
        sys.stdout.write(t)
        return 0
    tag = "e4_report final" if a.final else "e4_report"
    b, e = f"<!-- {tag} begin -->\n", f"<!-- {tag} end -->"
    doc = a.write.read_text()
    if b not in doc or e not in doc:
        print(f"e4_report: {a.write} has no {b.strip()} ... {e} block", file=sys.stderr)
        return 2
    a.write.write_text(doc[:doc.index(b) + len(b)] + t + doc[doc.index(e):])
    return 0


if __name__ == "__main__":
    sys.exit(main())
