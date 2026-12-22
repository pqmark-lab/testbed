"""E2 to E4, the handshake over the link (and E3's and E4's options of the E2 client): the parameters and their check. Split out of orchestrator/campaign.py at the clean-up (the decision of 2026-11-29); campaign.py imports
every name below under the same name, so `campaign.<name>` still resolves."""

from __future__ import annotations

import re
from typing import Any

from emulator import load_profile
from emulator.profile import rto_collapse
from orchestrator.experiments.common import _err
from orchestrator.registry import Registry

# DTLS13_RETRANS_RN_SIZE builds: wolfSSL's 3, and 16 and 255. 255 is the largest the
# byte-wide Dtls13RtxRecord.rnIdx handles as written (at 256 its reset test in
# dtls13.c is always false, which wolfSSL's -Werror build refuses).
RETRANS_RN = (3, 16, 255)
E2_KEYS = ("cell", "crypto", "cookie", "client_rto_ms", "server_rto_ms", "client_retrans_rn", "server_retrans_rn",
           "mtu", "baud", "profile", "pass_phase", "trials", "server", "allow_rto_collapse", "app_timeout_ms")

CELLS = tuple("abcdefgh")

# E3 image parameters (stage 16): in the image key only when not at their defaults, so the keys of the images built
# before them stay as they were (as for throttle)
E2_E3_IMAGE_DEFAULTS = {"idle": None, "session_ms": 0, "echo_ms": 10000, "ku_ms": 0, "e4": None, "e4_resume_gap_s": None}



def _check_e2(where: str, p: dict[str, Any], reg: Registry) -> None:
    if p.get("stack_region") not in (None, "sram1", "top"):
        raise _err(where, f"stack_region {p['stack_region']!r}: the E2 client takes sram1 (default) or top")
    if p.get("idle") not in (None, "busy", "wfi", "stop1", "stop1lp"):
        raise _err(where, f"idle {p['idle']!r}: the E2 client's idle state is busy (default), wfi (E3), stop1 or stop1lp (E3b)")
    if p.get("e4") is not None:  # E4 (stage 17): the verifier scheme; cell g only
        from orchestrator.e2_servers import E4_SCHEMES
        if p["e4"] not in E4_SCHEMES:
            raise _err(where, f"e4 {p['e4']!r}: one of {', '.join(E4_SCHEMES)}")
        if p["cell"] != "g":
            raise _err(where, f"e4 runs on cell g (PSK + pure ML-KEM, stage 17), not cell {p['cell']}")
    if p.get("e4_resume_gap_s") is not None:  # E4 resume (2026-11-03): two passes per trial, the client resumes
        g = p["e4_resume_gap_s"]
        if isinstance(g, bool) or not isinstance(g, (int, float)) or g < 0:
            raise _err(where, f"e4_resume_gap_s {g!r}: seconds between a trial's two passes, >= 0")
        if not p.get("e4"):
            raise _err(where, "e4_resume_gap_s resumes an E4 delivery: give e4")
        if not load_profile(p["profile"]).is_pass:
            raise _err(where, f"e4_resume_gap_s needs a pass profile, not {p['profile']}")
        if p.get("pass_phase") in ("continuous",):
            raise _err(where, "e4_resume_gap_s: each trial starts its own two passes, not a continuous pass")
    if p.get("wake_preamble_ms") is not None and (not isinstance(p["wake_preamble_ms"], int) or p["wake_preamble_ms"] < 0):
        raise _err(where, f"wake_preamble_ms {p['wake_preamble_ms']!r}: ms, a non-negative integer (none: no preamble)")
    for k in ("session_ms", "echo_ms", "ku_ms"):
        if not isinstance(p.get(k, 0), int) or isinstance(p.get(k, 0), bool) or p.get(k, 0) < 0:
            raise _err(where, f"{k} {p.get(k)!r}: milliseconds, a non-negative integer")
    if p.get("session_ms", 0) and p.get("ku_ms", 0) >= p["session_ms"]:
        raise _err(where, f"ku_ms {p['ku_ms']} is not inside the session ({p['session_ms']} ms)")
    if p["cell"] not in CELLS:
        raise _err(where, f"cell {p['cell']!r} not in {CELLS}")
    if not isinstance(p["energy"], bool):
        raise _err(where, f"energy {p['energy']!r}: true or false")
    if p["energy"] and not reg.boards[p["board"]]["energy_capable"]:
        raise _err(where, f"energy runs need an energy-capable board; {p['board']} is not")
    if p["crypto"] not in reg.libraries["wolfssl"]["impls"]:
        raise _err(where, f"crypto {p['crypto']!r} not in {sorted(reg.libraries['wolfssl']['impls'])}")
    for k in ("cookie", "throttle"):
        if p[k] not in ("on", "off"):
            raise _err(where, f"{k} must be \"on\" or \"off\" (quote it: YAML reads on/off as booleans)")
    for k in ("client_rto_ms", "server_rto_ms"):
        if not isinstance(p[k], int) or p[k] < 1000 or p[k] % 1000:
            raise _err(where, f"{k} {p[k]!r}: a multiple of 1000 (wolfSSL counts whole seconds)")
    for k in ("client_retrans_rn", "server_retrans_rn"):
        if p[k] not in RETRANS_RN:
            raise _err(where, f"{k} must be one of {RETRANS_RN}")
    if p["server"] not in reg.servers:
        raise _err(where, f"server {p['server']!r} not in {sorted(reg.servers)}")
    if p["server"] == "example" and (p["server_rto_ms"] != 1000 or p["server_retrans_rn"] != 3):
        raise _err(where, "the example server runs wolfSSL's defaults only: server_rto_ms 1000, server_retrans_rn 3")
    if p["profile"] not in reg.profiles:
        raise _err(where, f"profile {p['profile']!r} not in the registry ({sorted(reg.profiles)})")
    if "ground" in p and p["ground"] not in reg.grounds:
        raise _err(where, f"ground {p['ground']!r} not in the registry ({sorted(reg.grounds)})")
    prof = load_profile(p["profile"])
    if not (p["mtu"] == "auto" or (isinstance(p["mtu"], int) and 64 <= p["mtu"] <= 1400)):
        raise _err(where, f"mtu {p['mtu']!r}: 64..1400 or auto")
    if p["mtu"] == "auto":
        p["mtu"] = min(1400, prof.mtu_bytes)
    if prof.is_pass:
        ph = p["pass_phase"]
        if not (ph == "seeded" or (isinstance(ph, (int, float)) and not isinstance(ph, bool)
                                   and 0 <= ph < prof.pass_duration_s)):
            raise _err(where, f"pass_phase {ph!r}: seconds in [0, {prof.pass_duration_s:g}) or \"seeded\"")
    else:
        p["pass_phase"] = None  # a continuous profile has no phase
    for rto in sorted({p["client_rto_ms"], p["server_rto_ms"]}):
        why = rto_collapse(prof, rto, p["mtu"])
        if why and not p["allow_rto_collapse"]:
            raise _err(where, f"{why}; set allow_rto_collapse: true to run it anyway")
    for k in ("trials", "baud", "app_timeout_ms"):
        if not isinstance(p[k], int) or p[k] <= 0:
            raise _err(where, f"{k} must be a positive integer")
    if not isinstance(p["tags"], str) or not re.fullmatch(r"[A-Za-z0-9_;-]*", p["tags"]):
        raise _err(where, f"tags {p['tags']!r}: letters, digits, _ and -, several separated by ;")
    cap = p["run_cap_h"]
    if cap is not None and (isinstance(cap, bool) or not isinstance(cap, (int, float)) or cap <= 0):
        raise _err(where, f"run_cap_h {cap!r}: a positive number of hours, or leave it out")


def make_args(p: dict[str, Any], first_trial: int) -> list[str]:
    """The E2 client's make command for the run (run.build_image).
    (moved from orchestrator/run.py at the clean-up, 2026-11-30; run.py calls it with the same arguments)"""
    args = ["make", "-s", "-C", "firmware/e2_client", f"BOARD={p['board']}", f"CELL={p['cell']}",
            f"CRYPTO={p['crypto']}", f"TRIALS={p['trials']}", f"SEED={p['seed']}", f"MTU={p['mtu']}",
            f"BAUD={p['baud']}", f"RTO_MS={p['client_rto_ms']}", f"RETRANS_RN={p['client_retrans_rn']}", f"THROTTLE={p['throttle']}",
            f"APP_TIMEOUT_MS={p['app_timeout_ms']}", f"FIRST_TRIAL={first_trial}"]
    if p.get("stack_region"):
        args.append(f"STACK_REGION={p['stack_region']}")
    if p.get("idle"):
        args.append(f"IDLE={p['idle']}")
    if p.get("e4"):
        args.append(f"E4={p['e4']}")
    if p.get("e4_resume_gap_s") is not None:  # as scripts/e2_run.sh (e4_resume 2026-11-03 cached the plain build)
        args.append("E4_RESUME=1")
    if p.get("session_ms"):
        args += [f"SESSION_MS={p['session_ms']}", f"ECHO_MS={p['echo_ms']}", f"KU_MS={p['ku_ms']}"]
    return args


def script_env(p: dict[str, Any], first_trial: int, env: dict[str, str]) -> None:
    """scripts/e2_run.sh's environment for the run, into env (run.script_env).
    (moved from orchestrator/run.py at the clean-up, 2026-11-30; run.py calls it with the same arguments)"""
    env.update({"CRYPTO": p["crypto"], "COOKIE": p["cookie"], "TRIALS": str(p["trials"]),
                "LINK_SEED": str(p["link_seed"]), "BAUD": str(p["baud"]), "MTU": str(p["mtu"]),
                "RTO_MS": str(p["client_rto_ms"]), "RETRANS_RN": str(p["client_retrans_rn"]), "THROTTLE": p["throttle"],
                "SERVER_RTO_MS": str(p["server_rto_ms"]), "SERVER_RETRANS_RN": str(p["server_retrans_rn"]),
                "ALLOW_RTO_COLLAPSE": "1" if p["allow_rto_collapse"] else "0", "SERVER": p["server"],
                "APP_TIMEOUT_MS": str(p["app_timeout_ms"]), "FIRST_TRIAL": str(first_trial),
                "CAMPAIGN_TAGS": p.get("tags") or "", "ENERGY": "1" if p.get("energy") else "0"})
    env["TRIAL_PHASE"] = "restart" if p["pass_phase"] is None else str(p["pass_phase"])
    if p.get("stack_region"):
        env["STACK_REGION"] = p["stack_region"]
    env["GROUND"] = p.get("ground", "laptop")
    if p.get("ground_ftdi_latency_ms") is not None:  # the ground's FTDI timer the run requires (2026-11-07)
        env["FTDI_LATENCY_MS"] = str(p["ground_ftdi_latency_ms"])
    if p.get("idle"):
        env["IDLE"] = p["idle"]
    if p.get("session_ms"):
        env.update(SESSION_MS=str(p["session_ms"]), ECHO_MS=str(p["echo_ms"]), KU_MS=str(p["ku_ms"]))
    if p.get("wake_preamble_ms") is not None:
        env["WAKE_PREAMBLE_MS"] = str(p["wake_preamble_ms"])
    if p.get("e4"):
        env["E4"] = p["e4"]
    if p.get("e4_resume_gap_s") is not None:
        env["E4_RESUME_GAP_S"] = f"{p['e4_resume_gap_s']:g}"
