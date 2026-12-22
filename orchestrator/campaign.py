"""Campaign files: the schema, validation, the expanded run list and the board-time estimate.

A campaign is a YAML file (campaigns/<name>.yaml). A run is a function of that
file and a commit: the runner (orchestrator/run.py) expands the file into a
list of runs with every parameter explicit, numbers them, and names each
`<campaign>-<commit7>-<index>`.

    python -m orchestrator.campaign campaigns/smoke.yaml [--commit abc1234] [--json]

prints the expanded run list and the estimated board time (no hardware needed).

Format (campaigns/README.md has an annotated example):

    name: smoke                       # [a-z0-9_-]+, also the state file's name
    description: free text
    valid_from_commit: 400dd81        # runs are valid only at this commit or a descendant
    seed_base: 1                      # client/server seed of trial 0 (trial t: seed_base + t)
    link_seed: 1                      # emulator --seed (loss reseeded per trial: link_seed:trial)
    summarise: true                   # false: the runs stay out of the committed summaries
                                      # (smoke and test campaigns); default true
    defaults:                         # per-experiment defaults, merged under each block
      e2: {crypto: asm, cookie: "on", ...}
    blocks:
      - experiment: e2                # e1 | e2 | e3
        board: l552zeq
        fixed: {trials: 3, ...}       # scalar parameters of every run of the block
        sweep:                        # lists: the block expands to their product, in this order
          cell: [a, g]
          profile: [ideal, leo_narrow]
          pass_phase: [0, 240]        # applies to pass profiles; a continuous profile gets one run (null)

Parameters (all must end up explicit in each expanded run, from defaults,
fixed or sweep):

  e1  lib, impl, algs (list), clock, iterations, msg_bytes, energy (bool), idle_ms; optional stack_region
      (the harness Makefile's STACK_REGION: l552zeq sram1, the default and the policy, or top, the layout
      before it; l4r5zi sram1, the default from 2026-10-30, sram3, the layout before it and pqm4's, or sram2,
      the placement test; pico2 / pico2_rv sram4_7, the default, or sram0_3, B1 2026-11-05); optional code_region
      (pico2 / pico2_rv: sram0_3, the default, or sram4_7, where code, data, .bss and the heap go); optional uart
      (vcp or ftdi: the data link, instead of the board's registry e1_uart; 2026-11-06, the two L552s paired on vcp)
  e2  cell, crypto, cookie, client_rto_ms, server_rto_ms, client_retrans_rn,
      server_retrans_rn, mtu (int or "auto": min(1400, the profile's)),
      baud, profile, pass_phase (seconds into the pass, "seeded", or null
      for continuous profiles), trials, server (own | example),
      allow_rto_collapse (bool), app_timeout_ms
      optional (2026-10-22): tags (labels added to the run's rows, e.g.
      "rn3_control"; default none) and run_cap_h (board hours after which
      the runner stops the run, its trials so far kept: status "capped";
      default none); throttle (2026-10-25: "on" builds the client with
      wolfSSL's DTLS 1.3 resend throttle, "off" without it as every run
      before; default "off"; firmware/e2_client/user_settings.h)
      energy (2026-10-27, bool, default false): record the PPK2 for the
      whole run, energy per trial and per handshake (orchestrator/e2_energy.py);
      the board must be energy-capable
      ground (2026-10-27): the ground platform that runs the emulator and the
      server (registry grounds.yaml; docs/ground_station.md). Left out, the
      run has no ground key and is the laptop's, as every run before; given,
      it is checked against the registry and its qualification. The runner
      drives only the laptop for now and refuses any other ground

Validation uses the registry (orchestrator/registry): the board exists and
runs the experiment, the library carries the algorithms, the clock is the
board's, energy needs an energy-capable board, the profile exists, RTOs are
whole seconds, windows are 3, 16 or 255, the server runs the requested window
and RTO (the example server only 1000 ms / 3), and a run whose RTO
collapses on its link (emulator.profile.rto_collapse, both RTOs checked)
needs allow_rto_collapse: true. e3 validates but the runner refuses it
(not implemented).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from emulator import load_profile
from emulator.profile import flight_collapse, rto_collapse
from orchestrator.registry import Registry, lib_algs, load as load_registry, unqualified
# Each experiment's parameters, constants and check live in orchestrator/experiments/ (the clean-up, the decision,
# 2026-11-29 05:40Z item 4); imported here under their names, so campaign.<name> resolves as before.
from orchestrator.experiments.common import CampaignError, _err  # noqa: F401
from orchestrator.experiments.e1 import CODE_REGIONS, E1_KEYS, STACK_REGIONS, _check_e1  # noqa: F401
from orchestrator.experiments.e2 import CELLS, E2_E3_IMAGE_DEFAULTS, E2_KEYS, RETRANS_RN, _check_e2  # noqa: F401
from orchestrator.optional import NOT_IN_RELEASE, optional

# R1, V1 and T1 are optional (orchestrator/optional.py; not in the public release, docs/RELEASE_PROCESS.md section 2):
# present, their names resolve here as before; absent, a campaign naming one is refused, the experiment named.
_r1, _t1, _v1 = optional("experiments.r1"), optional("experiments.t1"), optional("experiments.v1")
if _r1 is not None:
    from orchestrator.experiments.r1 import (R1_BAUDS, R1_CONFIGS, R1_KEYS, R1_MIN_ENERGY_US,  # noqa: F401
                                             R1_OP_MIN_US, R1_OPS, R1_RESET_IMAGE_KEY, REMOVED, _check_r1,
                                             r1_energy_ops_passing)
else:
    R1_RESET_IMAGE_KEY, REMOVED = "resets", {}
if _t1 is not None:
    from orchestrator.experiments.t1 import T1_KEYS, T1_TESTS, _check_t1  # noqa: F401
if _v1 is not None:
    from orchestrator.experiments.v1 import V1_KEYS, V1_LIBS, _check_v1  # noqa: F401
# The experiments this tree does not carry, refused by name.
ABSENT = {e for e, m in (("r1", _r1), ("t1", _t1), ("v1", _v1)) if m is None}

ROOT = Path(__file__).resolve().parents[1]
KEYS = {"e1": E1_KEYS, "e2": E2_KEYS, "e3": (),
        **({"r1": R1_KEYS} if _r1 is not None else {}), **({"v1": V1_KEYS} if _v1 is not None else {}),
        **({"t1": T1_KEYS} if _t1 is not None else {})}
OPTIONAL = {"e1": {"stack_region": None}, "e2": {"tags": "", "run_cap_h": None, "throttle": "on", "energy": False, "stack_region": None, "idle": None,
                   "session_ms": 0, "echo_ms": 10000, "ku_ms": 0, "wake_preamble_ms": None, "e4": None,
                   "e4_resume_gap_s": None}, "e3": {}, "r1": {"idle": 0, "idle_ticks": 1, "baud": None, "resets": 0,
                                                       "ack": 0, "row_gap_ms": 0},
            "v1": {"clock": "ref", "make_args": [], "expand_seeds": False},
            "t1": {"clock": "ref", "make_args": [], "rel_gap": 0.05}}
# Optional parameters without a default: absent unless given, so runs of earlier campaign files expand as before.
OPTIONAL_NO_DEFAULT = {"e1": {"code_region", "uart"}, "e2": {"ground", "ground_ftdi_latency_ms"}, "e3": set(),
                       "r1": {"config", "uart", "energy_ops", "sample_cnt1", "ack_drop_every"}, "v1": set(), "t1": set()}
# Parameters that change the flashed image (the rest are host-side): the image cache key.
IMAGE_KEYS = {"e1": ("board", "lib", "impl", "algs", "clock", "iterations", "msg_bytes", "energy", "idle_ms",
                     "seed", "stack_region"),
              "e2": ("board", "cell", "crypto", "mtu", "baud", "client_rto_ms", "client_retrans_rn", "trials",
                     "seed", "app_timeout_ms", "stack_region"),
              "r1": ("board", "clock", "iterations", "startup_samples", "stream_bytes", "energy", "idle", "idle_ticks",
                     "baud", "seed")}
@dataclass
class Campaign:
    name: str
    path: Path
    description: str
    valid_from_commit: str
    seed_base: int
    link_seed: int
    runs: list[dict[str, Any]] = field(default_factory=list)
    file_sha256: str = ""
    summarise: bool = True
    allow_unqualified: bool = False  # docs/ONBOARDING.md: run unqualified impls / stacks, tagged unqualified
    draft: bool = False  # campaigns/final/ (2026-11-05): a draft is planned and estimated (--dry-run), never run


CAMPAIGN_DIRS = ("campaigns", "campaigns/final", "campaigns/ext")  # final matrix: campaigns/final/ (2026-11-07); extension: campaigns/ext/ (2026-11-17)


def file_of(name: str, root: Path | None = None) -> Path:
    """The campaign file <name>.yaml, in campaigns/ or campaigns/final/ (2026-11-11: the report tools built
    campaigns/<name>.yaml and missed every final_* campaign)."""
    base = root or Path(__file__).resolve().parents[1]
    for d in CAMPAIGN_DIRS:
        f = base / d / f"{name}.yaml"
        if f.exists():
            return f
    raise FileNotFoundError(f"campaign {name}: no {name}.yaml in {', '.join(CAMPAIGN_DIRS)}")


def is_qualification_file(camp: Campaign) -> bool:
    """A transport qualification file (the decision of 2026-12-04): its name starts r1_qual_ and it runs
    tagged unqualified. Test hooks (ack_drop_every) are refused in every other campaign."""
    return camp.name.startswith("r1_qual_") and camp.allow_unqualified


def load(path: Path, reg: Registry | None = None) -> Campaign:
    reg = reg or load_registry()
    raw_bytes = path.read_bytes()
    doc = yaml.safe_load(raw_bytes)
    if not isinstance(doc, dict):
        raise _err(str(path), "a campaign is a YAML mapping")
    for k in ("name", "valid_from_commit", "seed_base", "link_seed", "blocks"):
        if k not in doc:
            raise _err(str(path), f"missing {k}")
    if not re.fullmatch(r"[a-z0-9_-]+", str(doc["name"])):
        raise _err(str(path), "name: [a-z0-9_-]+")
    if path.stem != doc["name"]:
        raise _err(str(path), f"name {doc['name']!r} must match the file name")
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(doc["valid_from_commit"])):
        raise _err(str(path), "valid_from_commit: a commit hash (7-40 hex)")
    unknown = set(doc) - {"name", "description", "valid_from_commit", "seed_base", "link_seed", "defaults", "blocks",
                          "summarise", "allow_unqualified", "draft"}
    for k in ("summarise", "allow_unqualified", "draft"):
        if not isinstance(doc.get(k, k == "summarise"), bool):
            raise _err(str(path), f"{k}: true or false")
    if unknown:
        raise _err(str(path), f"unknown keys {sorted(unknown)}")
    defaults = doc.get("defaults") or {}
    camp = Campaign(doc["name"], path, str(doc.get("description", "")).strip(), str(doc["valid_from_commit"]),
                    int(doc["seed_base"]), int(doc["link_seed"]), file_sha256=hashlib.sha256(raw_bytes).hexdigest(),
                    summarise=bool(doc.get("summarise", True)),
                    allow_unqualified=bool(doc.get("allow_unqualified", False)), draft=bool(doc.get("draft", False)))
    seen: set[str] = set()
    for b, block in enumerate(doc["blocks"]):
        where = f"{path.name}: blocks[{b}]"
        exp = block.get("experiment")
        if exp in ABSENT:
            raise _err(where, f"experiment {exp!r} {NOT_IN_RELEASE}")
        if exp not in KEYS:
            raise _err(where, f"experiment {exp!r} not one of {sorted(KEYS)}")
        board = block.get("board")
        if board not in reg.boards:
            raise _err(where, f"board {board!r} not in the registry ({sorted(reg.boards)})")
        if exp not in reg.boards[board]["experiments"]:
            raise _err(where, f"{board} does not run {exp}")
        extra = set(block) - {"experiment", "board", "fixed", "sweep", "seed_base"}
        if extra:
            raise _err(where, f"unknown keys {sorted(extra)}")
        base = {**(defaults.get(exp) or {}), **(block.get("fixed") or {})}
        sweep = block.get("sweep") or {}
        bad = (set(base) | set(sweep)) - set(KEYS[exp]) - set(OPTIONAL[exp]) - OPTIONAL_NO_DEFAULT[exp]
        gone = sorted(bad & set(REMOVED.get(exp, {})))
        if gone:
            raise _err(where, f"{', '.join(gone)}: removed at the clean-up ({REMOVED[exp][gone[0]]}); run this "
                              "campaign at its own commit")
        if bad:
            raise _err(where, f"unknown parameters for {exp}: {sorted(bad)}")
        for k, v in sweep.items():
            if not isinstance(v, list) or not v:
                raise _err(where, f"sweep.{k} must be a non-empty list")
        if "seed" in base or "seed" in sweep:  # it would be overwritten below (2026-11-22: a T1 "seed: 2" ran at 1)
            raise _err(where, "'seed' is set by seed_base (the file's or the block's), not as a parameter")
        keys = list(sweep)
        for combo in itertools.product(*(sweep[k] for k in keys)):
            p = {"experiment": exp, "board": board, **OPTIONAL[exp], **base, **dict(zip(keys, combo)),
                 "seed": int(block.get("seed_base", camp.seed_base)), "link_seed": camp.link_seed}
            missing = [k for k in KEYS[exp] if k not in p]
            if missing:
                raise _err(where, f"{combo}: parameters not given (defaults, fixed or sweep): {missing}")
            if exp == "e1":
                _check_e1(where, p, reg)
            elif exp == "e2":
                _check_e2(where, p, reg)
            elif exp == "r1":
                _check_r1(where, p, reg)
                if p.get("ack_drop_every") is not None and not is_qualification_file(camp):
                    raise _err(where, "ack_drop_every is a test hook of the acknowledged transport (the host withholds "
                                      "acknowledgements): only in a qualification file (name r1_qual_*, "
                                      "allow_unqualified: true), never in a campaign that measures")
            elif exp == "v1":
                _check_v1(where, p, reg)
            elif exp == "t1":
                _check_t1(where, p, reg)
            key = json.dumps({k: p[k] for k in sorted(p)}, sort_keys=True)
            if key in seen:  # e.g. pass phases of a continuous profile collapse into one run
                continue
            seen.add(key)
            p["block"] = b
            p["unqualified"] = unqualified(p, reg)  # the run's impls / stacks without qualified: true
            if camp.allow_unqualified and exp == "e2":
                p["tags"] = ";".join(t for t in (p["tags"], "unqualified") if t)
            camp.runs.append(p)
    for i, p in enumerate(camp.runs):
        p["index"] = i
        if p["experiment"] in IMAGE_KEYS:
            ik = {k: p[k] for k in IMAGE_KEYS[p["experiment"]]}
            if p.get("throttle", "off") != "off":  # keys of images built before the option stay as they were
                ik["throttle"] = p["throttle"]
            if p.get("code_region"):  # likewise (2026-11-05)
                ik["code_region"] = p["code_region"]
            if p.get("uart"):  # likewise (2026-11-06)
                ik["uart"] = p["uart"]
            if p.get("config"):  # R1: the L552's RNG configuration
                ik["config"] = p["config"]
            if p.get(R1_RESET_IMAGE_KEY):  # R1: the reset group's image (RNG_RESET=1)
                ik[R1_RESET_IMAGE_KEY] = True
            if p.get("sample_cnt1") is not None:  # R1, the Pico: its SAMPLE_CNT1 (the sweep, 2026-11-23)
                ik["sample_cnt1"] = p["sample_cnt1"]
            if p.get("ack"):  # R1
                ik["ack"] = p["ack"]
            if p.get("energy_ops"):  # R1: the operations that raise the trigger (RNG_TRIGGER_OPS)
                ik["energy_ops"] = "+".join(p["energy_ops"])
            if p["experiment"] == "e2":
                ik.update({k: p[k] for k, v in E2_E3_IMAGE_DEFAULTS.items() if p.get(k, v) not in (v, "busy")})
            p["image_key"] = hashlib.sha256(json.dumps(ik, sort_keys=True).encode()).hexdigest()[:16]
    return camp


def head_commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def commit_is_valid(camp: Campaign, commit: str) -> bool:
    """True if `commit` is valid_from_commit or a descendant of it."""
    r = subprocess.run(["git", "merge-base", "--is-ancestor", camp.valid_from_commit, commit], cwd=ROOT,
                       capture_output=True)
    return r.returncode == 0


def run_id(camp: Campaign, commit: str, index: int) -> str:
    return f"{camp.name}-{commit[:7]}-{index:04d}"


# ---------------------------------------------------------------- estimate --

# Calibration (LAB_NOTEBOOK 2026-10-21: E2 spike 4 at fw 8af87fc, smoke campaign at e6b39b1):
# per E2 run: ~16 s of flash, boot, ground start and manifest, START_MS 3 s;
# per trial: GAP_MS 1 s plus the trial, which over a link without loss is
# the handshake's compute (ideal-link median) plus its bytes serialised at
# the link rate (cell f, leo_narrow phase 0: model 5.26 s, measured 5.22 s;
# phase 240, cells a and g: measured / model 0.95-0.97). Loss inflates the
# link time by a factor that scales with the profile's mean loss at the
# trial's phase: f(phase) = 1 + (f0 - 1) * loss(phase) / loss(0). f0 at
# leo_narrow phase 0 (8 % loss) with a non-collapsing RTO: a 1.47, g 1.05
# (smoke, RTO 2 s, 3 trials each), f 1.0 (spike 4, RTO 5 s); other cells
# take their mean. The upper bound uses spike 4's RTO-5 s factors unscaled
# (a 1.69, g 1.12, f 1.0, mean 1.27), or the collapse factors when the RTO
# collapses (a 2.0, f 4.7, g 2.1, mean 2.9).
# A longer RTO waits longer for each lost flight. With RTO 5 s (either side)
# on a lossy link, the measured trial (total_ms + GAP) over this model's
# trial, spike 4 at leo_narrow phase 0, 10 trials per cell: a 1.39, f 1.22,
# g 1.28 (stage 10b). The expected time takes their mean, the upper bound
# the largest, scaled by loss(phase) / loss(0) like f0; RTOs between 2 s
# (the smoke calibration, factor 1) and 5 s interpolate linearly.
RTO_SLOW = {"rto_ms": 5000, "factor": 1.30, "upper": 1.39}
# Residual (2026-10-22): e2_main at a5837dd, measured trial (mean total_ms
# + GAP) over the model above, per profile and server flight size. Cells
# b, c and h send 8-11 kB down (ML-DSA certificates); the others 1-2 kB.
# With window 3 a large flight on a slow lossy link sets off the
# Finished/ACK loop (docs/wolfssl_ack_loop.md; run 0051: median 3135
# Finished copies per trial): ot_serial b 2.57, c 2.93, h 2.14; leo_narrow
# b phase 0 6.41, phase 120 10.45. nb_iot runs over the model in every cell
# (a 1.34, d 1.60, e 1.84, f 2.49, g 1.66; b 1.92, c 1.82, h 1.66): its
# delay is not in the model. Expected: the median ratio; upper: the
# largest. leo_broad and ideal stay within 0.8-1.5: no residual.
# Recalibrated 2026-10-25 on leo_narrow's large flights by the client's
# record-number window (the smaller of the two sides' windows; sizes between
# take the next smaller measured one) and pass phase 0 or later, over the
# window-3 controls (e2_main 0051-0052, e2_main_mldsa 0007-0013), window 16
# (e2_variants 0009-0010) and window 255 (e2_main_mldsa 0000-0006 and 0014,
# e2_rn255, e2_rto_flight_c, e2_rto_client): window 3, phase 0: 5.92-6.66,
# later 9.56-12.15 (the loop runs at a fixed rate, the model's link time
# falls with the rate); window 16, phase 0: 5.40-5.77; window 255, phase 0:
# 2.11-2.49, later 2.35-3.07. Window 16 after phase 0 and window 255 on
# other profiles are not measured: they take window 3's values (an upper
# bound). The third value, longest, is the longest single trial over the
# model's trial, for the capture allowance (capture_allowance_s); LONGEST
# has it for the other groups (e2_main, the same runs as RESIDUAL).
LARGE_FLIGHT_B = 8000
WINDOWS = (3, 16, 255)
RESIDUAL = {  # (profile, large server flight): (expected, upper), window 3
    ("ot_serial", False): (1.13, 1.26), ("ot_serial", True): (2.57, 2.93),
    ("nb_iot", False): (1.66, 2.49), ("nb_iot", True): (1.82, 1.92),
    ("leo_narrow", False): (1.135, 1.75),
}
RESIDUAL_WINDOW = {  # (profile, large flight, window, phase 0): (expected, upper, longest)
    ("leo_narrow", True, 3, True): (6.41, 6.66, 14.24), ("leo_narrow", True, 3, False): (10.93, 12.15, 34.33),
    ("leo_narrow", True, 16, True): (5.59, 5.77, 10.31),
    ("leo_narrow", True, 255, True): (2.37, 2.49, 3.56), ("leo_narrow", True, 255, False): (2.54, 3.07, 7.51),
}
LONGEST = {  # (profile, large server flight): longest trial over the model's
    ("ideal", False): 2.01, ("ideal", True): 1.91, ("leo_broad", False): 3.91, ("leo_broad", True): 5.01,
    ("leo_narrow", False): 14.15, ("nb_iot", False): 5.19, ("nb_iot", True): 3.94,
    ("ot_serial", False): 4.6, ("ot_serial", True): 17.0,
}
# Capture allowance (2026-10-25): a trial ends at its longest measured
# length, or once wolfSSL gives up: after the last datagram that moves the
# handshake it waits its timer chain: the RTO, doubled while below
# DTLS_TIMEOUT_MAX (64 s), so the last wait may pass it (give_up_s: 127 s
# from 1 s, 155 s from 5 s: 5 + 10 + 20 + 40 + 80); then the echo, up to the
# app timeout. On a pass profile no trial outlasts the pass left (pass end
# minus phase) by more than that: the window-3 failures end at 395, 515 and
# 635 s at phases 240, 120 and 0, the pass end plus 155 s (the loop runs to
# the pass end, then the client's chain). The allowance per trial is the smaller
# of the two, plus the gap, at least 10 s (the old fixed-link value).
DTLS_TIMEOUT_MAX_S = 64
CAPTURE_BASE_S = 120.0
CAPTURE_MIN_TRIAL_S = 10.0
E2_RUN_OVERHEAD_S = 16.0 + 3.0
E2_GAP_S = 1.0
# E1 calibration (2026-10-25, orchestrator/estimate_check.py over e1_9e, 14 runs on both boards,
# data/processed/qualification/estimate_e1_9e_*.md): a run's board time follows the mean cycles of
# its operations, not the median (ML-DSA signing's rejection loop is right-skewed: by the median the
# estimate was 1.26-1.33x short), plus about 10 % for row printing, host-side checks and USB latency
# that the cycle counts do not see, and 40 s for build, flash and manifest.
E1_RUN_OVERHEAD_S = 40.0
E1_ROW_PRINT_S = 0.013   # one CSV row at 115200 baud
E1_TIME_FACTOR = 1.10
CLOCKCHECK_S = 20.0
IMAGE_BUILD_S = 30.0     # a new board image (its own wolfSSL build directory), smoke campaign
INDEX_S = 5.0            # orchestrator.index --summaries after each run
LOSS_FACTOR = {"a": 1.47, "f": 1.0, "g": 1.05}       # f0, scaled by loss(phase) / loss(0)
LOSS_FACTOR_DEFAULT = 1.17          # mean of the three, for cells not measured
LOSS_FACTOR_UPPER = {"a": 1.69, "f": 1.0, "g": 1.12}  # unscaled
LOSS_FACTOR_UPPER_DEFAULT = 1.27
LOSS_FACTOR_COLLAPSE = {"a": 2.0, "f": 4.7, "g": 2.1}
LOSS_FACTOR_COLLAPSE_DEFAULT = 2.9
# Handshake bytes per cell (up, down) with the cookie on, ideal link, MTU 1400
# (data/processed/e2/e2_summary.csv, asm), and the compute time (ms).
E2_CELL = {  # cell: (up_on, down_on, up_off, hs_ms_on)
    "a": (2866, 2139, 1417, 222.0), "b": (2866, 8190, 1417, 336.2), "c": (2866, 10710, 1417, 409.4),
    "d": (2777, 2107, 1385, 208.5), "e": (1804, 1531, 1713, 190.1), "f": (473, 1081, 233, 158.0),
    "g": (2958, 1491, 1463, 173.2), "h": (2777, 8158, 1385, 322.7),
}


def e2_bytes(cell: str, mtu: int, cookie: str) -> int:
    """Handshake bytes on the link. At MTU <= 256 an ML-KEM key share no longer
    fits CH1, so it goes up once (CH2) with fragment overhead: up_off + 434 B,
    down x1.072 (calibrated on cell g's lossless trials); cell f is unchanged."""
    up_on, down_on, up_off, _ = E2_CELL[cell]
    if mtu <= 256 and cell != "f":
        return int(up_off + 434 + down_on * 1.072)
    return (up_on if cookie == "on" else up_off) + down_on


# CCSDS framing (stage 18; calibrated 2026-11-04 on e2_ccsds and e2_ccsds_cfg, onboarding item 7): what a framed
# trial adds to the plain profile's estimate. Mechanistic part (framing_extra_s): the client's flights (CH1, CH2,
# Finished, the echo; 3 without the cookie) each wait for a TM frame boundary and occupy whole TM frames instead of
# their bytes; a server flight of more datagrams than FOP-1's window K waits for a CLCW (two TM frames) per window
# beyond the first. Scaled by FRAMING_FACTOR, the measured extra over the mechanistic part (the spurious DTLS
# retransmissions the latency causes, COP-1's own, the session's close): narrow runs 1.24-1.75, mean 1.45; upper
# FRAMING_FACTOR_UPPER covers the largest (cell a, 1.64) with a margin.
FRAMING_FACTOR = 1.45
FRAMING_FACTOR_UPPER = 2.2


def framing_extra_s(p: dict[str, Any]) -> float:
    """Seconds a framed trial adds to the plain one (FRAMING_FACTOR not applied); 0 for a profile without framing."""
    prof = load_profile(p["profile"])
    f = prof.framing
    if f is None:
        return 0.0
    ph = p["pass_phase"] if isinstance(p.get("pass_phase"), (int, float)) else 0.0
    st = prof.state_at(ph)
    tf = f.tm_frame_bytes / st.rate_bytes_per_s
    _, down_on, _, _ = E2_CELL[p["cell"]]
    mtu = p["mtu"] if isinstance(p.get("mtu"), int) else min(prof.mtu_bytes, 1400)
    up = max(e2_bytes(p["cell"], mtu, p["cookie"]) - down_on, 0)
    flights_up = 4 if p.get("cookie", "on") == "on" else 3
    tm = (math.ceil((up + f.space_packet_header_bytes * math.ceil(up / mtu)) / f.tm_data_bytes) + flights_up) * tf
    stall = (max(0, math.ceil(math.ceil(down_on / mtu) / f.fop_window) - 1) * 2 * tf) if f.cop1 else 0.0
    return max(tm - up / st.rate_bytes_per_s + stall, 0.0)


def link_seconds(profile_name: str, phase: float | None, nbytes: int) -> float:
    """Time to serialise nbytes on the profile from pass time `phase` (the rate varies in a pass)."""
    prof = load_profile(profile_name)
    t, left, dt = (phase or 0.0), float(nbytes), 0.05
    start = t
    while left > 0:
        rate = prof.state_at(t).rate_bytes_per_s
        left -= rate * dt
        t += dt
        if t - start > 3600:
            break
    return t - start


E4_SIG_BYTES = {"mldsa44": 2420, "mldsa44_extmu": 2420, "slhdsa128s": 7856, "lms": 1456, "ecdsa": 64}
E4_IMAGE_BYTES = 65536
E4_VERIFY_S = {"mldsa44": 0.096, "mldsa44_extmu": 0.022, "slhdsa128s": 0.440, "lms": 0.151, "ecdsa": 0.014}
E4_FRAME_OVERHEAD_B = 27   # a chunk's frame on the link beyond its chunk bytes (link.csv: 214 B for 187, e4_main_g2)
E4_ACK_B = 27              # an E4A ack's frame on the link (link.csv, e4_main_g2)
E4_FTDI_S = 0.032          # two FTDI latency-timer waits per chunk round trip (16 ms each, the reference ground)
UART_BAUD = 921600
# Calibration of the E4 estimate (2026-11-03, onboarding item 7; orchestrator/estimate_check.py on e4_smoke,
# e4_main_g1/g1b/g2, e4_resume, e4_resume40):
E4_RUN_EXTRA_S = 12.6      # per run beyond E2_RUN_OVERHEAD_S (ground_check --e4 on the ground, vector checks)
E4_TRIAL_EXTRA_S = 0.4     # per trial beyond the delivery (the e4 marks, the session's close)
E4_HS_S = 16.0             # the cell-g handshake before a delivery on leo_narrow (e4_main_g2: ~16 s)
E4_BURST_K = 6.5           # variance / mean of a delivery's resends (bursty loss; e4_resume's delivery times)


def e4_chunks(p: dict[str, Any], mtu: int) -> int:
    return -(-(E4_IMAGE_BYTES + E4_SIG_BYTES[p["e4"]]) // max(64, mtu - 69))


def e4_sim(p: dict[str, Any], mtu: int, start: float | None = None, chunks: int | None = None) -> tuple[float, float, list[float]]:
    """An E4 delivery chunk by chunk along the profile's schedule from phase `start` (default the run's phase):
    each chunk and its ack cross the UART and the link at the rate then in force, with the delay both ways and the
    FTDI waits; a round whose chunk or ack is lost (the profile's stationary loss then) costs one RTO. The RTO waits
    move the later chunks along the pass, which a single link-time integral from the start did not (it overestimated
    phase 0 by ~45 %). Returns (expected seconds, expected resends, the time at which each chunk is done)."""
    prof = load_profile(p["profile"])
    ph = (p["pass_phase"] if isinstance(p.get("pass_phase"), (int, float)) else 0.0) if start is None else start
    rto = max(p.get("client_rto_ms", 1000), p.get("server_rto_ms", 1000)) / 1e3
    chunk = max(64, mtu - 69)
    frame, ack = chunk + E4_FRAME_OVERHEAD_B, E4_ACK_B
    t = res = 0.0
    done = []
    for _ in range(e4_chunks(p, mtu) if chunks is None else chunks):
        st = prof.state_at(ph + t)
        per = (frame + ack) / st.rate_bytes_per_s + (frame + ack) * 10 / UART_BAUD + 2 * st.delay_s + E4_FTDI_S
        loss = prof.loss.stationary_loss(st.p_loss_good, st.p_loss_bad) if p["profile"] != "ideal" else 0.0
        fails = (1 - (1 - loss) ** 2) / (1 - loss) ** 2  # expected failed rounds before the one that gets through
        t += per + fails * rto
        res += fails
        done.append(t)
    return t, res, done


def e4_delivery_s(p: dict[str, Any], mtu: int) -> float:
    """Expected seconds of an E4 delivery and its verification, the pass end aside (e4_sim)."""
    return e4_sim(p, mtu)[0] + E4_VERIFY_S[p["e4"]]


def e4_trial_s(p: dict[str, Any], mtu: int) -> dict[str, float]:
    """Seconds the E4 part of a trial takes: expected and upper. Off a pass profile: the delivery, upper 3 sigma
    (sigma = RTO x sqrt(E4_BURST_K x resends)). On a pass: a delivery not done by the pass end (the pass left after
    the handshake) ends at the pass end plus the client's app timeout, with the probability of a normal delivery time
    beyond it; with e4_resume_gap_s it goes on after the gap (plus the client's detection when the gap is longer than
    the app timeout less one RTO, which ends the session), a new handshake, and the chunks left from pass 2's
    phase 0. Upper: the pass left plus the app timeout (one pass), or through the second pass (resume), when 3 sigma
    of delivery reaches the pass end; otherwise the delivery's 3 sigma. Calibrated on board time (onboarding item 7:
    board / expected 0.92-1.08 over the E4 campaigns), not on completion: the pass-end probability it uses is high
    (leo_narrow at phase 240: 65 % for ecdsa and 91 % for slhdsa128s, against 35 % and 75 % measured), the mean
    delivery from the peak long, and the two partly cancel in the trial's time."""
    t, res, done = e4_sim(p, mtu)
    v = E4_VERIFY_S[p["e4"]] + E4_TRIAL_EXTRA_S
    rto = max(p.get("client_rto_ms", 1000), p.get("server_rto_ms", 1000)) / 1e3
    sigma = rto * math.sqrt(E4_BURST_K * max(res, 1.0))
    prof = load_profile(p["profile"])
    if not prof.is_pass:
        return {"expected": t + v, "upper": t + 3 * sigma + v}
    ph = p["pass_phase"] if isinstance(p.get("pass_phase"), (int, float)) else 0.0
    left = max(prof.pass_duration_s - ph - E4_HS_S, 0.0)
    app = p.get("app_timeout_ms", 30000) / 1e3
    pf = 0.5 * math.erfc((left - t) / (sigma * math.sqrt(2)))  # P(delivery time > left)
    ok = min(t, left)
    gap = p.get("e4_resume_gap_s")
    if t + 3 * sigma < left:  # the delivery cannot reach the pass end (leo_broad's 4 s at phase 240): no pass-end bound
        return {"expected": (1 - pf) * ok + pf * (left + app) + v, "upper": t + 3 * sigma + v}
    if gap is None:
        return {"expected": (1 - pf) * ok + pf * (left + app) + v, "upper": left + app + v}
    srv_rto = p.get("server_rto_ms", 1000) / 1e3
    detect = app if gap >= app - srv_rto else 0.0
    rest = max(1, len(done) - sum(1 for x in done if x <= left))
    t2 = e4_sim(p, mtu, start=0.0, chunks=rest)[0]
    cross = left + gap + max(detect - gap, 0.0) + (E4_HS_S if detect else 0.0) + t2
    return {"expected": (1 - pf) * ok + pf * cross + v,
            "upper": left + gap + prof.pass_duration_s + app + v}


def window_of(p: dict[str, Any]) -> int:
    """The record-number window that sets the residual: the smaller side's, down to the next measured size."""
    rn = min(p.get("client_retrans_rn", 3), p.get("server_retrans_rn", 3))
    return max(w for w in WINDOWS if w <= rn)


def residual(p: dict[str, Any]) -> tuple[float, float, float]:
    """(expected, upper, longest) measured trial over the model's, for an E2 run."""
    large = E2_CELL[p["cell"]][1] >= LARGE_FLIGHT_B
    phase0 = not isinstance(p.get("pass_phase"), (int, float)) or p["pass_phase"] == 0
    for w in (window_of(p), 3):
        got = RESIDUAL_WINDOW.get((p["profile"], large, w, phase0))
        if got is not None:
            return got
    exp, up = RESIDUAL.get((p["profile"], large), (1.0, 1.0))
    return exp, up, max(LONGEST.get((p["profile"], large), up), up)


def give_up_s(rto_ms: float) -> float:
    """How long wolfSSL keeps retransmitting after the last progress: it doubles the timer while it is below
    DTLS_TIMEOUT_MAX (DtlsMsgPoolTimeout, src/internal.c), so the last wait may exceed it (5 s: 5 ... 40, 80)."""
    t, total = rto_ms / 1000.0, 0.0
    while True:
        total += t
        if t >= DTLS_TIMEOUT_MAX_S:
            return total
        t *= 2


def capture_allowance_s(p: dict[str, Any], trials: int | None = None) -> int:
    """Seconds the capture of an E2 run (or of its remaining `trials`) may take (scripts/e2_run.sh TIMEOUT)."""
    est = estimate_run(p)
    prof = load_profile(p["profile"])
    lossy = p["profile"] != "ideal"
    tail = max(give_up_s(p["client_rto_ms"]), give_up_s(p["server_rto_ms"])) + p.get("app_timeout_ms", 30000) / 1e3
    per = est["model_trial_s"] * residual(p)[2] + (tail if lossy else 0.0)
    if prof.is_pass:
        ph = p["pass_phase"] if isinstance(p.get("pass_phase"), (int, float)) else 0.0
        left = max(prof.pass_duration_s - ph, 0.0)
        if p.get("e4_resume_gap_s") is not None:  # E4 resume: the second pass, and one more give-up at its end
            left += p["e4_resume_gap_s"] + prof.pass_duration_s + tail
        per = min(per, left + tail + p.get("session_ms", 0) / 1e3) if p.get("e4_resume_gap_s") is None else left + tail
    per = max(per + E2_GAP_S, CAPTURE_MIN_TRIAL_S)
    return int(round(CAPTURE_BASE_S + (p["trials"] if trials is None else trials) * per))


R1_STARTUP_S = (0.01, 0.2)   # per rng_startup sample: expected, upper (the RP2350's long tail: 12.12.4)
R1_READ_S = (0.005, 0.5)     # per timed read (rng_24 .. rng_1024 average): expected, upper
R1_SYSTICK_CYCLES = 1 << 24  # bench_platform_idle WFI: one SysTick period (platform.c, reload 2^24 - 1)
R1_LSE_HZ = 32768            # bench_platform_idle Stop 1 / stop1lp: LPTIM1 ticks on the LSE


def r1_idle_s(p: dict[str, Any]) -> float:
    """Seconds one idle sample lasts: WFI, idle_ticks SysTick periods at the run's clock; Stop, idle_ticks LSE ticks."""
    if not p["idle"]:
        return 0.0
    if p["idle"] == 1:
        hz = load_registry().boards[p["board"]]["clocks_hz"][p["clock"]]
        return p["idle_ticks"] * R1_SYSTICK_CYCLES / hz
    return p["idle_ticks"] / R1_LSE_HZ


def estimate_run(p: dict[str, Any], e1_ops: dict | None = None) -> dict[str, float]:
    """Seconds of board time: expected and with collapse-level loss (upper)."""
    if p["experiment"] == "t1":  # build and flash, then the capture, which its own timeout bounds
        return {"expected_s": 120.0 + p["timeout_s"] / 3, "upper_s": 180.0 + p["timeout_s"]}
    if p["experiment"] == "v1":  # builds and flashes per image; the qualification image hangs once (the timeout)
        if p["qual"]:
            return {"expected_s": 3 * 60.0 + p["per_test_timeout_s"], "upper_s": 6 * 60.0 + p["per_test_timeout_s"]}
        return {"expected_s": 10 * 60.0, "upper_s": 30 * 60.0}
    if p["experiment"] == "r1":
        base = CAPTURE_BASE_S + (8.0 if p["energy"] else 0.0)
        if p["resets"]:  # one reset, boot and capture per sample
            return {"expected_s": base + 8.0 * p["resets"], "upper_s": base + 20.0 * p["resets"]}
        if p["stream_bytes"]:  # hex text: 2 characters per byte, 10 bits per character on the line, ~4 % line overhead
            s = p["stream_bytes"] * 2 * 10 / (p["baud"] or 115200) * 1.04
            return {"expected_s": base + s, "upper_s": base + 1.5 * s}
        series = 2 if p["idle"] else 1
        exp = series * p["startup_samples"] * R1_STARTUP_S[0] + 4 * p["iterations"] * R1_READ_S[0]
        up = series * p["startup_samples"] * R1_STARTUP_S[1] + 4 * p["iterations"] * R1_READ_S[1]
        idle = p["startup_samples"] * r1_idle_s(p)
        return {"expected_s": base + exp + idle, "upper_s": base + up + idle}
    if p["experiment"] == "e2":
        nbytes = e2_bytes(p["cell"], p["mtu"], p["cookie"])
        link = link_seconds(p["profile"], p["pass_phase"] if isinstance(p["pass_phase"], (int, float)) else 0.0,
                            nbytes + 2 * 110)
        compute = E2_CELL[p["cell"]][3] / 1e3
        prof = load_profile(p["profile"])
        lossy = p["profile"] != "ideal"
        ph = p["pass_phase"] if isinstance(p["pass_phase"], (int, float)) else 0.0
        loss = lambda t: prof.loss.stationary_loss(prof.state_at(t).p_loss_good, prof.state_at(t).p_loss_bad)  # noqa: E731
        scale = loss(ph) / loss(0.0) if lossy and loss(0.0) > 0 else 0.0
        f0 = LOSS_FACTOR.get(p["cell"], LOSS_FACTOR_DEFAULT) if lossy else 1.0
        f = 1.0 + (f0 - 1.0) * scale
        fu = LOSS_FACTOR_UPPER.get(p["cell"], LOSS_FACTOR_UPPER_DEFAULT) if lossy else 1.0
        fc = LOSS_FACTOR_COLLAPSE.get(p["cell"], LOSS_FACTOR_COLLAPSE_DEFAULT) if lossy else 1.0
        collapse = any(rto_collapse(prof, r, p["mtu"]) for r in {p["client_rto_ms"], p["server_rto_ms"]})
        exp_f = fc if collapse else f
        session = p.get("session_ms", 0) / 1e3  # E3: the session phase is fixed-length wall time, not link time
        e4_up = 0.0
        overhead = E2_RUN_OVERHEAD_S + (E4_RUN_EXTRA_S if p.get("e4") else 0.0)
        if p.get("e4"):  # E4: the delivery and the verification take the echo's place
            mtu = p["mtu"] if isinstance(p.get("mtu"), int) else min(load_profile(p["profile"]).mtu_bytes, 1400)
            e4 = e4_trial_s(p, mtu)
            session += e4["expected"]
            e4_up = e4["upper"] - e4["expected"]
        trial = E2_GAP_S + compute + link * exp_f
        upper = E2_GAP_S + compute + link * max(fc if collapse else fu, exp_f)
        if lossy and not collapse:
            w = min(max((max(p["client_rto_ms"], p["server_rto_ms"]) - 2000) / (RTO_SLOW["rto_ms"] - 2000), 0.0), 1.0)
            trial *= 1.0 + (RTO_SLOW["factor"] - 1.0) * w * scale
            upper *= 1.0 + (RTO_SLOW["upper"] - 1.0) * w * scale
        base = trial
        if not collapse:  # the residual was measured without collapse; collapse has its own factors
            r_exp, r_up, _ = residual(p)
            trial, upper = trial * r_exp, max(upper * r_up, trial * r_exp)
        cap = p["run_cap_h"] * 3600 if p.get("run_cap_h") else float("inf")
        fx = framing_extra_s(p)  # CCSDS framing (stage 18): on top of the plain profile's trial
        trial, upper = trial + session + FRAMING_FACTOR * fx, upper + session + e4_up + FRAMING_FACTOR_UPPER * fx
        return {"expected_s": min(overhead + p["trials"] * trial, cap),
                "upper_s": min(overhead + p["trials"] * upper, cap), "per_trial_s": trial,
                "uncapped_s": overhead + p["trials"] * trial, "model_trial_s": base + session}
    if p["experiment"] == "e1":
        per_iter = 0.0
        hz = load_registry().boards[p["board"]]["clocks_hz"][p["clock"]]
        rows = 0
        for alg in p["algs"]:
            for (b, lib, impl, a, op), cyc in (e1_ops or {}).items():
                # by impl too: two impls of one library (pqclean_c / _m4keccak)
                # would otherwise be added together (fixed 2026-10-26)
                if (b, lib, impl, a) == (p["board"], p["lib"], p["impl"], alg):
                    per_iter += cyc / hz
                    rows += 1
        t = E1_RUN_OVERHEAD_S + (p["idle_ms"] / 1e3 if p["energy"] else 0) + \
            E1_TIME_FACTOR * p["iterations"] * (per_iter + max(rows, 3) * E1_ROW_PRINT_S)
        return {"expected_s": t, "upper_s": t * 1.2, "per_trial_s": per_iter}
    return {"expected_s": 0.0, "upper_s": 0.0, "per_trial_s": 0.0}


def e1_op_cycles() -> dict:
    """Mean cycles per (board, lib, impl, alg, op) from the committed E1 summary (the mean: a run's
    length is the sum of its operations, E1 calibration above). A key the summary lacks comes from a
    calibration file, data/processed/qualification/e1_ops_<campaign>.json (orchestrator/estimate_check.py
    --write-ops: the means of a smoke campaign, docs/ONBOARDING.md item 7), newest file first."""
    out: dict = {}
    for f in sorted((ROOT / "data" / "processed" / "qualification").glob("e1_ops_*.json")):
        for r in json.loads(f.read_text())["ops"]:
            out[(r["board"], r["lib"], r["impl"], r["alg"], r["op"])] = float(r["mean"])
    path = ROOT / "data" / "processed" / "e1" / "e1_summary.json"
    if path.exists():
        for g in json.loads(path.read_text())["groups"]:
            if g.get("mean") is not None:
                out[(g["board"], g["lib"], g["impl"], g["alg"], g["op"])] = float(g["mean"])
    return out


def estimate(camp: Campaign) -> dict[str, Any]:
    ops = e1_op_cycles()
    per = [estimate_run(p, ops) for p in camp.runs]
    clockchecks = len({(p["board"], p.get("clock", "nominal" if p["experiment"] == "e2" else "ref"))
                       for p in camp.runs})
    images = len({p.get("image_key") for p in camp.runs})
    fixed = clockchecks * CLOCKCHECK_S + images * IMAGE_BUILD_S + len(camp.runs) * INDEX_S
    exp = sum(x["expected_s"] for x in per) + fixed
    up = sum(x["upper_s"] for x in per) + fixed
    return {"runs": len(camp.runs), "trials": sum(p.get("trials", 1) for p in camp.runs),
            "unique_images": images, "clock_checks": clockchecks, "expected_s": exp, "upper_s": up,
            "per_run": per}


# Raw footprint of a run on each disk (WSL ext4 and D:), for orchestrator.run's disk preflight (2026-10-27,
# after a run group stopped on a full D:). An energy run records the PPK2 for its whole length, 4 B per sample at
# 100 kHz (orchestrator/energy.py). From 2026-11-01 to 2026-11-06 the capture existed twice on D: (the run's
# ppk2_raw.bin inside the WSL disk image, which lives on D:, and its tar in the raw archive on D:). Since 2026-11-07
# the raw archive is on the external drive F:, so each disk holds one copy: the WSL file system, D: (the image) and F:
# (the archive's tar). PPK2_COPIES is that per-disk count. The allowance covers the rest of a run: ELF and map (~7 MB
# for E2), logs and link.csv (up to ~3 MB on a long pass) and their git objects.
PPK2_BYTES_PER_S = 100_000 * 4
PPK2_COPIES = 1  # one copy per disk since the archive left D: for F: (2026-11-07; it was 2, both on D:)
RUN_ALLOWANCE_BYTES = 40_000_000


def raw_footprint(camp: Campaign, indices: list[int] | None = None, est: dict | None = None) -> dict[str, Any]:
    """Estimated bytes the selected runs add to each disk: per run the allowance, plus for an energy run its
    upper board time x PPK2 bytes per second x copies (the estimator's upper time: trials x the per-trial
    upper, plus the run overhead, all of which is recorded)."""
    est = est or estimate(camp)
    idx = range(len(camp.runs)) if indices is None else indices
    per = []
    for i in idx:
        p, e = camp.runs[i], est["per_run"][i]
        ppk = PPK2_COPIES * e["upper_s"] * PPK2_BYTES_PER_S if p.get("energy") else 0.0
        per.append(RUN_ALLOWANCE_BYTES + ppk)
    return {"bytes": int(sum(per)), "per_run": [int(x) for x in per], "runs": len(per)}


def _fmt_s(s: float) -> str:
    h, r = divmod(int(round(s)), 3600)
    m, sec = divmod(r, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m{sec:02d}s"


def flight_flags(p: dict[str, Any]) -> list[str]:
    """Sides whose largest flight (orchestrator/e2_flight_size.py, when measured for this cell, cookie
    and MTU) takes more than their RTO on the profile: reported, not refused (emulator.profile.flight_collapse)."""
    from orchestrator import e2_flight_size

    prof = load_profile(p["profile"])
    out = []
    for side, rto in (("client", p["client_rto_ms"]), ("server", p["server_rto_ms"])):
        b = e2_flight_size.lookup(p["cell"], p["cookie"], p["mtu"], side)
        if b is not None and flight_collapse(prof, rto, b, side):
            out.append(side)
    return out


def describe(p: dict[str, Any]) -> str:
    if p["experiment"] == "t1":
        return (f"t1 {p['board']} {p['lib']}{(" " + " ".join(p["make_args"])) if p["make_args"] else ""} {p['alg']} {p['test']} n={p['n']}/class seed={p['seed']} "
                f"timeout={p['timeout_s']} s")
    if p["experiment"] == "v1":
        return (f"v1 {p['board']} {p['lib']} {p['alg']} {'qualification' if p['qual'] else 'vectors'} "
                f"budget={p['budget']} timeout={p['per_test_timeout_s']} s")
    if p["experiment"] == "r1" and p.get("resets"):
        return (f"r1 {p['board']}{' config ' + p['config'] if p.get('config') else ''} clock={p['clock']} "
                f"reset group: {p['resets']} boots, one start-up sample each")
    if p["experiment"] == "r1":
        kind = f"stream {p['stream_bytes']:,} B at {p['baud'] or 115200} Bd" if p["stream_bytes"] else (
            f"timing iter={p['iterations']} startup={p['startup_samples']}"
            + (f" idle {p['idle']} x{p['idle_ticks']}" if p["idle"] else ""))
        return (f"r1 {p['board']}{' config ' + p['config'] if p.get('config') else ''} clock={p['clock']} {kind}"
                f" energy={'yes' if p['energy'] else 'no'}")
    if p["experiment"] == "e1":
        return (f"e1 {p['board']} {p['lib']}/{p['impl']} {'+'.join(p['algs'])} clock={p['clock']} "
                f"iter={p['iterations']} energy={'yes' if p['energy'] else 'no'}")
    if p["experiment"] == "e2":
        ph = "-" if p["pass_phase"] is None else p["pass_phase"]
        return (f"e2 {p['board']} cell {p['cell']} {p['crypto']} cookie {p['cookie']} {p['profile']} phase {ph} "
                f"mtu {p['mtu']} rto {p['client_rto_ms']}/{p['server_rto_ms']} rn {p['client_retrans_rn']}/"
                f"{p['server_retrans_rn']}{' throttle off' if p.get('throttle') == 'off' else ''} {p['server']} trials {p['trials']}"
                + (f" tags {p['tags']}" if p.get("tags") else "")
                + (f" ground {p['ground']}" if "ground" in p else "")
                + (f" idle {p['idle']}" if p.get("idle") else "")
                + (f" session {p['session_ms'] / 1e3:g} s echo {p['echo_ms'] / 1e3:g} s"
                   + (f" key update {p['ku_ms'] / 1e3:g} s" if p.get("ku_ms") else "") if p.get("session_ms") else "")
                + (f" wake preamble {p['wake_preamble_ms']} ms" if p.get("wake_preamble_ms") is not None else "")
                + (f" e4 {p['e4']}" if p.get("e4") else "")
                + (f" resume (2 passes, gap {p['e4_resume_gap_s']:g} s)" if p.get("e4_resume_gap_s") is not None else "")
                + (f" energy" if p.get("energy") else "")
                + (f" cap {p['run_cap_h']:g} h" if p.get("run_cap_h") else "")
                + (f" flight>RTO {'+'.join(f)}" if (f := flight_flags(p)) else ""))
    return f"{p['experiment']} {p['board']} (not implemented)"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("campaign", type=Path)
    ap.add_argument("--commit", help="commit to name the runs with (default: HEAD)")
    ap.add_argument("--json", action="store_true", help="print the expanded runs as JSON")
    args = ap.parse_args(argv)
    try:
        camp = load(args.campaign)
    except CampaignError as e:
        print(f"campaign: {e}", file=sys.stderr)
        return 2
    commit = args.commit or head_commit()
    est = estimate(camp)
    if args.json:
        print(json.dumps([{**p, "run_id": run_id(camp, commit, p["index"])} for p in camp.runs], indent=1))
        return 0
    print(f"campaign {camp.name} at {commit[:7]} (valid from {camp.valid_from_commit}: "
          f"{'yes' if commit_is_valid(camp, commit) else 'NO'}); file sha256 {camp.file_sha256[:12]}")
    for p, e in zip(camp.runs, est["per_run"]):
        print(f"  {run_id(camp, commit, p['index'])}  {describe(p)}  ~{_fmt_s(e['expected_s'])}")
    print(f"{est['runs']} runs, {est['trials']} trials, {est['unique_images']} images, {est['clock_checks']} clock "
          f"checks; board time ~{_fmt_s(est['expected_s'])} expected, ~{_fmt_s(est['upper_s'])} upper")
    return 0


if __name__ == "__main__":
    sys.exit(main())
