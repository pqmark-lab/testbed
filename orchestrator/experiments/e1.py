"""E1, primitive cost: the parameters and their check. Split out of orchestrator/campaign.py at the clean-up (the decision of 2026-11-29); campaign.py imports
every name below under the same name, so `campaign.<name>` still resolves."""

from __future__ import annotations

from typing import Any

from orchestrator.experiments.common import _err
from orchestrator.registry import Registry, lib_algs

E1_KEYS = ("lib", "impl", "algs", "clock", "iterations", "msg_bytes", "energy", "idle_ms")

# The harness Makefile's STACK_REGION per board (stage 15); the first is the default.
STACK_REGIONS = {"l552zeq": ("sram1", "top"), "l552zeq_b": ("sram1", "top"), "l4r5zi": ("sram1", "sram3", "sram2"),
                 "pico2": ("sram0_3", "sram4_7"), "pico2_rv": ("sram0_3", "sram4_7")}  # Pico 2: B1, 2026-11-05
# The harness Makefile's CODE_REGION (where code, data, .bss and the heap go; B1's extra arm on the Pico 2, the project on
#, 2026-11-05); the first is the default. Absent from a run unless its campaign gives it.
CODE_REGIONS = {"pico2": ("sram0_3", "sram4_7"), "pico2_rv": ("sram0_3", "sram4_7")}



def _check_e1(where: str, p: dict[str, Any], reg: Registry) -> None:
    board = reg.boards[p["board"]]
    lib = reg.libraries.get(p["lib"])
    if lib is None or p["lib"] == "wolfssl" or lib.get("role") == "e4_verifier":
        raise _err(where, f"lib {p['lib']!r} is not a harness library ({', '.join(k for k, e in reg.libraries.items() if k != 'wolfssl' and e.get('role') != 'e4_verifier')})")
    if p["impl"] not in lib["impls"]:
        raise _err(where, f"impl {p['impl']!r} not in {p['lib']}'s {sorted(lib['impls'])}")
    algs = p["algs"]
    excl = (lib.get("not_on") or {}).get(p["board"])
    if excl and isinstance(algs, list) and set(algs) & set(excl["algs"]):
        raise _err(where, f"{p['lib']} {sorted(set(algs) & set(excl['algs']))} is not measured on {p['board']}: "
                          f"{excl['reason']} (registry not_on)")
    provided = lib_algs(reg, p["lib"], p["impl"])
    if not isinstance(algs, list) or not algs or any(a not in provided for a in algs):
        raise _err(where, f"algs {algs!r}: a non-empty list from {provided} ({p['lib']}/{p['impl']})")
    if lib.get("one_alg_per_build") and len(algs) != 1:
        raise _err(where, f"{p['lib']} builds one algorithm per image; give one per run (sweep algs)")
    if p["clock"] not in board["clocks_hz"]:
        raise _err(where, f"clock {p['clock']!r} not one of {sorted(board['clocks_hz'])} on {p['board']}")
    if p["energy"] and not board["energy_capable"]:
        raise _err(where, f"energy runs need an energy-capable board; {p['board']} is not")
    sr = p.get("stack_region")
    if sr is not None and sr not in STACK_REGIONS.get(p["board"], ()):
        raise _err(where, f"stack_region {sr!r} on {p['board']}: one of {STACK_REGIONS.get(p['board'], ())}")
    fl = p.get("ground_ftdi_latency_ms")
    if fl is not None and (not isinstance(fl, int) or fl not in (1, 16) or p.get("ground", "laptop") == "laptop"):
        raise _err(where, f"ground_ftdi_latency_ms {fl!r}: 1 or 16, and only with a remote ground (the ground's FTDI)")
    if p.get("uart") is not None and p["uart"] not in ("vcp", "ftdi"):
        raise _err(where, f"uart {p['uart']!r}: vcp or ftdi")
    cr = p.get("code_region")
    if cr is not None and cr not in CODE_REGIONS.get(p["board"], ()):
        raise _err(where, f"code_region {cr!r} on {p['board']}: one of {CODE_REGIONS.get(p['board'], ())}")
    for k in ("iterations", "msg_bytes", "idle_ms"):
        if not isinstance(p[k], int) or p[k] < 0 or (k == "iterations" and p[k] == 0):
            raise _err(where, f"{k} must be a positive integer")


def make_args(p: dict[str, Any]) -> list[str]:
    """The harness's E1 make command for the run, before the implementation's arguments (run.build_image adds
    run.impl_args).
    (moved from orchestrator/run.py at the clean-up, 2026-11-30; run.py calls it with the same arguments)"""
    from orchestrator.registry import load as load_registry
    reg = load_registry()
    b = reg.boards[p["board"]]
    # build_as: a second unit of a board runs the first unit's image (l552zeq_b, 2026-11-06); uart: a campaign
    # may name the data link (absent: the board's e1_uart)
    args = ["make", "-s", "-C", "firmware/harness", f"BOARD={b.get('build_as', p['board'])}", f"LIB={p['lib']}",
            f"CLOCK={p['clock']}", f"ITERATIONS={p['iterations']}", f"SEED={p['seed']}",
            f"MSG_BYTES={p['msg_bytes']}", f"UART={p.get('uart') or b['e1_uart']}",
            f"ALGS={' '.join(p['algs'])}"]
    if p["energy"]:
        args.append(f"IDLE_MS={p['idle_ms']}")
    if p.get("stack_region"):
        args.append(f"STACK_REGION={p['stack_region']}")
    if p.get("code_region"):
        args.append(f"CODE_REGION={p['code_region']}")
    return args


def script_env(p: dict[str, Any], board: dict[str, Any], env: dict[str, str], timeout_s: int) -> None:
    """scripts/e1_harness.sh's environment for the run, into env (run.script_env); timeout_s: run.e1_timeout.
    (moved from orchestrator/run.py at the clean-up, 2026-11-30; run.py calls it with the same arguments)"""
    env.update({"CLOCK": p["clock"], "ITERATIONS": str(p["iterations"]), "MSG_BYTES": str(p["msg_bytes"]),
                "ALGS": " ".join(p["algs"]), "UART": p.get("uart") or board["e1_uart"],
                "ENERGY": "1" if p["energy"] else "0",
                "IDLE_MS": str(p["idle_ms"]), "TIMEOUT": str(timeout_s)})
    if p.get("stack_region"):
        env["STACK_REGION"] = p["stack_region"]
    if p.get("code_region"):
        env["CODE_REGION"] = p["code_region"]
