"""E1 summary: per-operation statistics, per-algorithm tables, reference comparisons.

Inputs are schema v2 or v3 CSVs: pqm4 runs converted by parse_pqm4.py (v2), and
raw harness captures (data/raw/.../serial.csv; '#' trailer lines are skipped).
Energy runs (--energy data/raw/.../energy.csv, schema v3 with energy_mj, from
orchestrator/energy.py) feed only the energy figures, never the cycle
statistics, so a short energy pilot is not pooled with a long cycle run.
Harness captures at a clock other than CLOCK=ref (--harness-clock; orchestrator/index.py
sorts them by the manifest's clock.sysclk_hz) feed only the "cycles by clock"
section, never the CLOCK=ref statistics.
Each harness capture's run directory supplies, when present:
  manifest.json      `impl_label_map` (impl values renamed through it; raw
                     files are never edited, see orchestrator/schema.md),
                     `clock.measured_hz`
  harness_<b>.map    the linker map, for the flash footprint (flash_size.py)
Harness captures are also copied, rows only and renamed, to data/processed/e1/.

    python -m orchestrator.e1_summary \\
        --pqm4 data/processed/e1/l4r5zi_pqm4_<c>.csv --pqm4-size data/processed/e1/l4r5zi_pqm4_<c>_size.csv \\
        --harness data/raw/e1/<board>/<lib>/<c>/<run>/serial.csv [...] \\
        --clock-check l4r5zi=data/raw/e1/l4r5zi/clockcheck/<run>/clockcheck.json \\
        --published libs/pqm4/benchmarks.md --out-dir data/processed/e1 --name e1_summary

Outputs <name>.csv (one row per group), <name>.md (the tables below) and
<name>.json (the same groups and tables as data: every section is computed
once and rendered to both markdown and JSON).

Groups are (board, lib, impl, alg, op); two input files feeding the same
(board, lib, impl, alg) is an error, so runs are never pooled silently.

Tables:
  per algorithm      rows (board, lib, impl): median cycles, ms at the
                     board's measured clock, ratio to pqm4's optimized
                     implementation on the L4R5ZI (m4f; m4fspeed for ML-KEM,
                     which has no m4f), stack_mode, stack_max, flash.
  pqm4 vs published  our mean vs the published AVG (benchmarks.md gives
                     AVG/MIN/MAX only, no median), and our MIN vs its MIN.
  harness vs pqm4    LIB=pqclean medians and means vs pqm4 `clean` on the
                     L4R5ZI (same PQClean scheme code).
  across boards      the same build on each board vs the L4R5ZI.
  same core, other   native library vs pqclean_c on the same board, by
  library            median.
  external mu        ML-DSA sign vs sign_mu (same message, same randomness,
                     so the same rejection path): the paired per-iteration
                     difference is the cost of computing mu.
  ML-DSA signing     sign and sign_mu: mean and p99 cycles, and the mean
                     signing attempts from the run's attempts.csv
                     (orchestrator/e1_attempts.py: host replay, counted only
                     where the replayed signature matches the board's) vs
                     ATTEMPTS_REF.
  measured peak      stack_max of every operation per (board, lib, impl,
  stack              alg), with the secret key's seed / expanded size.
  Keccak share       (pqclean_c - pqclean_m4keccak) / pqclean_c by median:
                     the share of PQClean-as-shipped time that moves with
                     the Keccak backend.
  cycles by clock    per (board, lib, impl, alg, op) with a capture at a
                     non-ref clock: median cycles there / at CLOCK=ref
                     (cycle counts move with the clock only through flash
                     wait states, cache and bus), sign mean, p99, attempts.
  RAM                the stack's mode plus the library's static work buffer or heap peak
                     (registry membuf_bytes; ST's ML-DSA), per operation.
  energy             per (board, lib, impl, alg, op, clock): median energy
                     per operation, total (sum I*V*dt over the trigger
                     pulse) and dynamic (total - idle_ma * V * width), the
                     idle current, and nominal vs ref clock. The summary CSV's
                     energy_mj_ref / energy_mj_nominal columns are the median
                     *total* energy at CLOCK=ref (20 MHz) / nominal (110 MHz),
                     where an energy run exists; dynamic energy only in the
                     energy section.

Algorithms are any ML-KEM-<n> / ML-DSA-<n> / FrodoKEM-<n>-SHAKE / eFrodoKEM-<n>-SHAKE present in the
inputs; the family is the name before its first numeric field.
"""

from __future__ import annotations

from orchestrator import rows as rows_check
import argparse
import functools
import csv
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from orchestrator import qualified_at as qualification  # the rule, or its table where the rule is absent
from orchestrator.flash_size import flash_by_alg
from orchestrator.optional import optional as _optional

OPS_ORDER = ["keypair", "encaps", "decaps", "decaps_invalid", "sign", "verify", "sign_mu"]
_SPEED_COLS = {"kem": ["keypair", "encaps", "decaps"], "sig": ["keypair", "sign", "verify"]}
_KEM_OPS = ["keypair", "encaps", "decaps", "decaps_invalid"]
FAMILY_OPS = {"ML-KEM": _KEM_OPS, "FrodoKEM": _KEM_OPS, "eFrodoKEM": _KEM_OPS, "ML-DSA": ["keypair", "sign", "verify"]}
REF_BOARD = "l4r5zi"
# pqm4's optimized reference per family (pqm4's ML-KEM has no plain m4f).
FAMILY_REF_IMPL = {"ML-KEM": "m4fspeed", "ML-DSA": "m4f"}
NATIVE_LIB = {"ML-KEM": "mlkem_native", "ML-DSA": "mldsa_native"}
# Mean ML-DSA signing attempts to compare the replayed counts with (reference
# values of stage 9e).
ATTEMPTS_REF = {"ML-DSA-44": 4.361, "ML-DSA-65": 5.137, "ML-DSA-87": 3.905}
# Seed form of the secret key (FIPS 203 d||z, FIPS 204 xi), bytes; the harness stores the expanded key.
SEED_SK_BYTES = {"ML-KEM": 64, "ML-DSA": 32}
NOMINAL_HZ = 20_000_000  # CLOCK=ref; used only where no clock check exists
ROOT = Path(__file__).resolve().parents[1]
# attempts.csv recomputed after its run (e1_attempts --out-dir), for a run whose own replay failed
ATTEMPTS_RECOVERED = ROOT / "data" / "processed" / "e1" / "attempts"
# Summary energy columns: CLOCK= label -> nominal SYSCLK (the energy section has every clock).
ENERGY_CLOCKS = {"ref": 20_000_000, "nominal": 110_000_000}
# The Keccak behind each (lib, impl); the long form is in manifest.KECCAK.
KECCAK = {
    ("pqclean", "pqclean_c"): "C, malloc'd ctx (PQClean)",
    ("pqclean", "pqclean_m4keccak"): "asm (pqm4)",
    ("mlkem_native", "c"): "C, same permutation, stack ctx",
    ("mldsa_native", "c"): "C, same permutation, stack ctx",
    ("wolfcrypt", "wolfcrypt_asm"): "Thumb-2 asm (wolfSSL)",
    ("wolfcrypt", "wolfcrypt_generic"): "C (wolfSSL sha3.c)",
    ("libcrux", "libcrux"): "C (libcrux_sha3, generated)",
    ("libcrux", "libcrux_os"): "C (libcrux_sha3, generated)",
    ("frodokem", "fast_generic"): "C (FrodoKEM common/sha3)",
}
_V = _optional("vendor")  # the vendor tables (ruling 2(a), 2026-12-12); absent from a public tree
KECCAK.update(getattr(_V, "E1_KECCAK", {}))
MEMBUF_NOTE = getattr(_V, "E1_MEMBUF_NOTE", "membuf: the library works in a static caller buffer (registry `membuf_bytes`). ")
BOARD_NAME = {"l4r5zi": "L4R5ZI (M4)", "l552zeq": "L552ZE-Q (M33)", "l552zeq_b": "L552ZE-Q #2 (M33)", "pico2": "Pico 2 (M33)",
              "pico2_rv": "Pico 2 (Hazard3)"}

Key = tuple[str, str, str, str, str]  # board, lib, impl, alg, op


def _split(alg: str) -> tuple[str, int]:
    """(family, parameter set): the name before its first numeric field, and that field
    (ML-KEM-768 -> ML-KEM, 768; FrodoKEM-976-SHAKE -> FrodoKEM, 976)."""
    parts = alg.split("-")
    for i, x in enumerate(parts):
        if x.isdigit():
            return "-".join(parts[:i]), int(x)
    return alg.rsplit("-", 1)[0], 0


def family(alg: str) -> str:
    return _split(alg)[0]


def alg_order(alg: str) -> tuple:
    """KEMs first, then signatures (FAMILY_OPS order); parameter sets in increasing size."""
    fam, n = _split(alg)
    return (list(FAMILY_OPS).index(fam) if fam in FAMILY_OPS else len(FAMILY_OPS), fam, n)


def alg_ops(alg: str) -> list[str]:
    return FAMILY_OPS.get(family(alg), [])


def ref_impl(alg: str) -> str:
    return FAMILY_REF_IMPL.get(family(alg), "")


HEADER = "schema,board,"


def from_header(lines: list[str]) -> list[str] | None:
    """A raw capture's lines from its last harness header on, or None if it has
    none. What comes before was printed by the previous image before the reset
    and can end without a newline, so the header may start mid-line
    (e1_9e-0ae2f5b-0001: "...,768schema,board,...")."""
    starts = [i for i, l in enumerate(lines) if HEADER in l]
    if not starts:
        return None
    i = starts[-1]
    return [lines[i][lines[i].index(HEADER):]] + lines[i + 1:]


# rows refused by their CRC per raw capture read (read_rows), for the summary
ROWS_REFUSED: dict[str, int] = {}


def read_rows(path: Path) -> list[dict[str, str]]:
    """Rows of a schema v2 CSV. In a raw board capture, anything before the
    header (from_header) and '#' trailer lines are skipped. Undecodable bytes (reset noise before the
    header, 0xfc) are replaced, never fatal. A row holding a NUL or a replaced byte,
    which the firmware never sends, was hit by line noise (e1_wc-8c86814-0004: ML\\0-DSA-65) and is
    dropped, with a count on stderr; the rows carry no checksum to repair it from."""
    with path.open(newline="", errors="replace") as f:
        lines = f.readlines()
    body = [l for l in from_header(lines) or lines if l.strip() and not l.startswith("#")]
    # schema 5+: a row whose CRC does not match is refused, and counted (rows.py)
    body, refused = rows_check.check_lines(body)
    ROWS_REFUSED[str(path)] = refused
    if refused:
        print(f"e1_summary: {path}: {refused} row(s) refused by their CRC", file=sys.stderr)
    noisy = [l for l in body[1:] if "\0" in l or "�" in l]
    if noisy:
        print(f"e1_summary: {path}: {len(noisy)} row(s) with line noise dropped", file=sys.stderr)
        body = [body[0]] + [l for l in body[1:] if "\0" not in l and "�" not in l]
    rows = list(csv.DictReader(body))
    # a row whose algorithm is not among its run's manifest algorithms was hit by line noise that kept the field count
    # (final_e1_pico2_rv-c7fe62e-0005: ML-KEM-52): dropped and listed by orchestrator.dropped_rows (kind alg).
    # Runs whose manifest records no algs are not checked.
    algs = set(_manifest(path).get("algs") or [])
    if algs:
        off = [r for r in rows if r.get("alg") and r["alg"] not in algs]
        if off:
            print(f"e1_summary: {path}: {len(off)} row(s) with an algorithm not in the manifest dropped", file=sys.stderr)
            rows = [r for r in rows if not (r.get("alg") and r["alg"] not in algs)]
    # A second unit of a board (registry unit_of, 2026-11-06: l552zeq_b) runs the identical image, whose own board
    # string names the first unit: its rows take the board id its manifest records, so no table pools the two.
    board = _manifest(path).get("board") or {}
    if board.get("unit_of") and board.get("id"):
        for r in rows:
            if r.get("board") == board["unit_of"]:
                r["board"] = board["id"]
    return rows


def _manifest(path: Path) -> dict:
    manifest = path.parent / "manifest.json"
    return json.loads(manifest.read_text()) if manifest.exists() else {}


def impl_label_map(path: Path) -> dict[str, str]:
    """`impl_label_map` from the manifest.json next to a raw capture, or {}."""
    return _manifest(path).get("impl_label_map", {})


def relabel(rows: list[dict[str, str]], label_map: dict[str, str]) -> list[dict[str, str]]:
    return [{**r, "impl": label_map.get(r["impl"], r["impl"])} for r in rows]


def _sort_key(k: Key) -> tuple:
    board, lib, impl, alg, op = k
    return (alg_order(alg), board != REF_BOARD, board, lib != "pqm4", lib, impl, OPS_ORDER.index(op))


def group_stats(rows: list[dict[str, str]]) -> dict[Key, dict[str, float]]:
    """(board, lib, impl, alg, op) -> n, median, mean, sem, min, max, p99, stack_mode, stack_max."""
    cyc: dict[Key, list[int]] = defaultdict(list)
    stk: dict[Key, list[int]] = defaultdict(list)
    for r in rows:
        if r["status"] != "ok" or r["op"] == "setup":
            continue
        key = (r["board"], r["lib"], r["impl"], r["alg"], r["op"])
        if r["elapsed"] != "":
            cyc[key].append(int(r["elapsed"]))
        if r["stack_bytes"] != "":
            stk[key].append(int(r["stack_bytes"]))
    out = {}
    for key in sorted(set(cyc) | set(stk), key=_sort_key):
        c = cyc.get(key, [])
        s = stk.get(key, [])
        d: dict[str, float] = {"n": len(c)}
        if c:
            d.update(median=statistics.median(c), mean=statistics.fmean(c), min=min(c), max=max(c),
                     sem=(statistics.stdev(c) / math.sqrt(len(c))) if len(c) > 1 else 0.0, p99=p99(c))
        if s:
            # Mode: the operation's own depth, comparable with pqm4. Max: what
            # a stack is sized from, since a SysTick interrupt landing at the
            # deepest point adds its exception frame (up to 104 B with FP
            # context) to a few iterations.
            d["stack_mode"] = statistics.mode(s)
            d["stack_max"] = max(s)
        out[key] = d
    return out


def p99(c: list[int]) -> int:
    """99th percentile, nearest rank: the smallest value with at least 99 % of the samples at or below it."""
    return sorted(c)[math.ceil(0.99 * len(c)) - 1]


def parse_published(md: Path) -> tuple[dict[tuple[str, str, str], dict[str, int]], dict[tuple[str, str, str], int]]:
    """benchmarks.md -> speed[(scheme, impl, op)] = {avg,min,max,n}, stack[(scheme, impl, op)]."""
    speed: dict[tuple[str, str, str], dict[str, int]] = {}
    stack: dict[tuple[str, str, str], int] = {}
    section = sub = ""
    for line in md.read_text().splitlines():
        if line.startswith("# "):
            section = line[2:].strip()
        elif line.startswith("## "):
            sub = "kem" if "Encapsulation" in line else "sig"
        elif line.startswith("| ") and not line.startswith("| scheme") and not line.startswith("| Scheme") \
                and not line.startswith("| ---"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            m = re.match(r"(\S+)(?: \((\d+) executions?\))?", cells[0])
            if not m:
                continue
            scheme, n = m.group(1), int(m.group(2) or 0)
            impl = cells[1]
            for op, cell in zip(_SPEED_COLS[sub], cells[2:5]):
                if section == "Speed Evaluation":
                    vals = dict(re.findall(r"(AVG|MIN|MAX): ([\d,]+)", cell))
                    if vals:
                        speed[(scheme, impl, op)] = {k.lower(): int(v.replace(",", "")) for k, v in vals.items()}
                        speed[(scheme, impl, op)]["n"] = n
                elif section == "Memory Evaluation" and re.fullmatch(r"[\d,]+", cell):
                    stack[(scheme, impl, op)] = int(cell.replace(",", ""))
    return speed, stack


def pct(a: float, b: float) -> float:
    return 100.0 * (a - b) / b


def fmt(v: float) -> str:
    return f"{v:,.0f}"


@functools.cache
def _registry():
    from orchestrator.registry import load
    return load()


class Meta:
    """Per (board, lib, impl): measured clock and flash per algorithm."""

    def __init__(self) -> None:
        self.clock: dict[str, float] = {}                              # board -> Hz
        self.run_clock: dict[tuple[str, str, str, str], float] = {}    # (board, lib, impl, alg) -> Hz
        self.flash: dict[tuple[str, str, str, str], dict[str, int]] = {}  # (board, lib, impl, alg)
        # (board, lib, impl, alg) -> attempts.csv rows (orchestrator/e1_attempts.py), and its path
        self.attempts: dict[tuple[str, str, str, str], tuple[list[dict[str, str]], Path]] = {}
        self.sk_bytes: dict[tuple[str, str, str, str], int] = {}       # expanded secret key, from the rows
        # (board, lib, impl, alg) -> the firmware commits of the harness runs that supply it (manifest campaign.commit)
        self.run_commits: dict[tuple[str, str, str, str], set[str]] = {}
        # (board, lib, impl, alg) -> {op: heap peak bytes}, from a capture's "#heap" trailer lines (wolfcrypt)
        self.heap: dict[tuple[str, str, str, str], dict[str, int]] = {}

    def qualified(self, board: str, lib: str, impl: str, alg: str) -> str:
        """yes / no, by orchestrator/qualification.py's one rule (a review): the implementation and the board
        qualified in the registry at the commit of every harness run that supplies the group. A group with no harness
        run (pqm4's own benchmark rows) takes the implementation's flag in today's registry. The manifests'
        campaign-level `qualified` (false for every run of an allow_unqualified file) is not used."""
        commits = self.run_commits.get((board, lib, impl, alg))
        if commits:
            parts = qualification.e1_parts(board, lib, impl)
            return "yes" if all(not qualification.unqualified_at(c, parts) for c in sorted(commits)) else "no"
        q = (_registry().libraries.get(lib) or {}).get("impls", {}).get(impl, {}).get("qualified", False)
        return "yes" if q else "no"

    def clock_hz(self, board: str, run: tuple[str, str, str, str] | None = None) -> tuple[float, bool]:
        """(Hz, measured?): the run's own clock check if it has one, else the board's."""
        if run in self.run_clock:
            return self.run_clock[run], True
        return (self.clock[board], True) if board in self.clock else (float(NOMINAL_HZ), False)


def _fmt_or(v: float | None, spec: str = ",.0f") -> str:
    return "–" if v is None else format(v, spec)


def keccak_share_data(stats: dict[Key, dict[str, float]]) -> list[dict]:
    """(pqclean_c - pqclean_m4keccak) / pqclean_c by median, per (board, alg, op)."""
    out = []
    for board, alg in sorted({(k[0], k[3]) for k in stats if k[1] == "pqclean"}, key=lambda t: (t[0], alg_order(t[1]))):
        for op in OPS_ORDER:
            c = stats.get((board, "pqclean", "pqclean_c", alg, op))
            a = stats.get((board, "pqclean", "pqclean_m4keccak", alg, op))
            if c and a and c["n"] and a["n"]:
                out.append({"board": board, "alg": alg, "op": op,
                            "share_pct": 100.0 * (c["median"] - a["median"]) / c["median"]})
    return out


def keccak_share(stats: dict[Key, dict[str, float]]) -> list[str]:
    """One markdown line per (board, algorithm)."""
    data = keccak_share_data(stats)
    lines = ["\n**Keccak share: (pqclean_c − pqclean_m4keccak) / pqclean_c, by median**\n"]
    seen: dict[tuple[str, str], list[str]] = {}
    for d in data:
        seen.setdefault((d["board"], d["alg"]), []).append(f"{d['op']} {d['share_pct']:.1f}%")
    lines += [f"- {b} {a}: " + " / ".join(parts) for (b, a), parts in seen.items()]
    return lines if len(lines) > 1 else []


def ratio_ref(stats: dict[Key, dict[str, float]], key: Key) -> float | None:
    board, lib, impl, alg, op = key
    ref = stats.get((REF_BOARD, "pqm4", ref_impl(alg), alg, op))
    d = stats.get(key)
    if not ref or not ref.get("n") or not d or not d.get("n"):
        return None
    return d["median"] / ref["median"]


def alg_table_data(stats: dict[Key, dict[str, float]], meta: Meta) -> list[dict]:
    """Per algorithm: one row per (board, lib, impl) with per-op medians, ms, ratio, stack; flash."""
    tables = []
    for alg in sorted({k[3] for k in stats}, key=alg_order):
        ops = alg_ops(alg)
        impls = [k[:3] for k in stats if k[3] == alg and ops and k[4] == ops[0]]
        if not impls:
            continue
        rows = []
        for board, lib, impl in impls:
            ds = {op: stats.get((board, lib, impl, alg, op), {}) for op in ops}
            hz, measured = meta.clock_hz(board, (board, lib, impl, alg))
            fl = meta.flash.get((board, lib, impl, alg))
            rows.append({
                "board": board, "lib": lib, "impl": impl,
                "keccak": "asm (pqm4)" if lib == "pqm4" else KECCAK.get((lib, impl), "?"),
                "clock_hz": hz, "clock_measured": measured,
                "median": {op: d["median"] if d.get("n") else None for op, d in ds.items()},
                "ms": {op: 1e3 * d["median"] / hz if d.get("n") else None for op, d in ds.items()},
                "ratio_ref": {op: ratio_ref(stats, (board, lib, impl, alg, op)) for op in ops},
                "stack_mode": {op: d.get("stack_mode") for op, d in ds.items()},
                "stack_max": {op: d.get("stack_max") for op, d in ds.items()},
                "flash": fl, "qualified": meta.qualified(board, lib, impl, alg),
            })
        tables.append({"alg": alg, "ops": ops, "ref_impl": ref_impl(alg), "rows": rows})
    return tables


def alg_tables(stats: dict[Key, dict[str, float]], meta: Meta) -> list[str]:
    md: list[str] = []
    for t in alg_table_data(stats, meta):
        alg, ops, ref = t["alg"], t["ops"], t["ref_impl"]
        md.append(f"\n**{alg}** — {' / '.join(ops)}; median cycles, ms at the board's measured clock, "
                  f"× = median / pqm4 `{ref}` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, "
                  f"max is for sizing); flash = scheme + FIPS202 bytes\n")
        md.append(f"| board | lib | impl | Keccak | cycles | ms | × pqm4 {ref} | stack_mode | stack_max | flash | qualified |")
        md.append("| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |")
        for r in t["rows"]:
            cyc = " / ".join(_fmt_or(r["median"][op]) for op in ops)
            ms = " / ".join(_fmt_or(r["ms"][op], ",.1f") for op in ops)
            rat_s = " / ".join(_fmt_or(r["ratio_ref"][op], ".2f") for op in ops)
            sm = " / ".join(_fmt_or(r["stack_mode"][op]) for op in ops)
            sx = " / ".join(_fmt_or(r["stack_max"][op]) for op in ops)
            fl = r["flash"]
            fl_s = (f"{fmt(fl['scheme'])} + {fmt(fl['fips202'])}" if fl and "fips202" in fl
                    else f"{fmt(fl['scheme'])} + n/a" if fl else "–")
            md.append(f"| {BOARD_NAME.get(r['board'], r['board'])} | {r['lib']} | {r['impl']} | {r['keccak']} | "
                      f"{cyc} | {ms}{'' if r['clock_measured'] else ' (nominal clock)'} | {rat_s} | {sm} | {sx} | "
                      f"{fl_s} | {r['qualified']} |")
    return md


def native_vs_pqclean_data(stats: dict[Key, dict[str, float]]) -> list[dict]:
    """Same board, other library: native c vs pqclean_c, by median."""
    out = []
    for (board, lib, impl, alg, op), d in stats.items():
        if lib != NATIVE_LIB.get(family(alg)) or not d["n"]:
            continue
        ref = stats.get((board, "pqclean", "pqclean_c", alg, op))
        if ref and ref["n"]:
            out.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "op": op, "median": d["median"],
                        "pqclean_c_median": ref["median"], "delta_pct": pct(d["median"], ref["median"])})
    return out


def external_mu_data(rows: list[dict[str, str]], stats: dict[Key, dict[str, float]]) -> list[dict]:
    """sign vs sign_mu per (board, lib, impl, alg): medians and the paired per-iteration difference."""
    by_iter: dict[tuple, dict[str, int]] = defaultdict(dict)
    for r in rows:
        if r["op"] in ("sign", "sign_mu") and r["status"] == "ok" and r["elapsed"] != "":
            by_iter[(r["board"], r["lib"], r["impl"], r["alg"], r["iter"])][r["op"]] = int(r["elapsed"])
    diffs: dict[tuple, list[int]] = defaultdict(list)
    for (board, lib, impl, alg, _), ops in by_iter.items():
        if "sign" in ops and "sign_mu" in ops:
            diffs[(board, lib, impl, alg)].append(ops["sign"] - ops["sign_mu"])
    out = []
    for k in sorted(diffs, key=lambda k: (alg_order(k[3]), k[0], k[1])):
        s, m = stats[(*k, "sign")], stats[(*k, "sign_mu")]
        dd = diffs[k]
        out.append({"board": k[0], "lib": k[1], "impl": k[2], "alg": k[3], "n_pairs": len(dd),
                    "sign_median": s["median"], "sign_mu_median": m["median"],
                    "sign_mu_stack_mode": m.get("stack_mode"), "sign_stack_mode": s.get("stack_mode"),
                    "mu_cost_median": statistics.median(dd), "mu_cost_min": min(dd), "mu_cost_max": max(dd)})
    return out


def sign_attempts_data(stats: dict[Key, dict[str, float]], meta: Meta) -> list[dict]:
    """ML-DSA sign and sign_mu: mean and p99 cycles, and the mean signing attempts of the iterations whose
    replayed signature matched the board's (attempts.csv), against ATTEMPTS_REF."""
    out = []
    for (board, lib, impl, alg, op), d in stats.items():
        if family(alg) != "ML-DSA" or op not in ("sign", "sign_mu") or not d["n"]:
            continue
        att, src = meta.attempts.get((board, lib, impl, alg), ([], None))
        ok = [int(a["attempts"]) for a in att if a["match"] == "yes"]
        mean_att = statistics.fmean(ok) if ok else None
        ref = ATTEMPTS_REF.get(alg)
        out.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "op": op, "n": d["n"],
                    "mean": d["mean"], "p99": d["p99"], "median": d["median"],
                    "attempts_mean": mean_att, "attempts_matched": len(ok), "attempts_rows": len(att),
                    "attempts_mismatched": sum(a["match"] == "no" for a in att),
                    "attempts_sem": statistics.stdev(ok) / math.sqrt(len(ok)) if len(ok) > 1 else None,
                    "attempts_ref": ref,
                    "attempts_delta_pct": pct(mean_att, ref) if mean_att is not None and ref else None,
                    "attempts_source": str(src) if src else None})
    return out


def peak_stack_data(stats: dict[Key, dict[str, float]], meta: Meta) -> list[dict]:
    """Per (board, lib, impl, alg): the measured peak stack (stack_max) of each operation, and the secret key
    in seed form and as stored (expanded)."""
    out = []
    runs = sorted({k[:4] for k in stats}, key=lambda k: (alg_order(k[3]), k[0] != REF_BOARD, k[0], k[1], k[2]))
    for board, lib, impl, alg in runs:
        ops = alg_ops(alg) + (["sign_mu"] if (board, lib, impl, alg, "sign_mu") in stats else [])
        peak = {op: stats.get((board, lib, impl, alg, op), {}).get("stack_max") for op in ops}
        mode = {op: stats.get((board, lib, impl, alg, op), {}).get("stack_mode") for op in ops}
        if all(v is None for v in peak.values()):
            continue
        out.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "ops": ops, "peak": peak, "mode": mode,
                    "sk_seed_bytes": SEED_SK_BYTES.get(family(alg)),
                    "sk_expanded_bytes": meta.sk_bytes.get((board, lib, impl, alg))})
    return out


def attempts_path(run_dir: Path) -> Path | None:
    """The run's attempts.csv, or its recovered copy under ATTEMPTS_RECOVERED/<run>/, or None."""
    for p in (run_dir / "attempts.csv", ATTEMPTS_RECOVERED / run_dir.name / "attempts.csv"):
        if p.exists():
            return p
    return None


def read_attempts(run_dir: Path) -> tuple[dict[str, list[dict[str, str]]], Path | None]:
    """attempts.csv rows by alg (attempts_path), and the path read."""
    att = attempts_path(run_dir)
    by: dict[str, list[dict[str, str]]] = defaultdict(list)
    if att is not None:
        for a in csv.DictReader(att.open(newline="")):
            by[a["alg"]].append(a)
        if att.is_absolute() and att.is_relative_to(ROOT):  # recorded repo-relative, as every other source:
            att = att.relative_to(ROOT)                      # the summary must not depend on the checkout's path
    return by, att


def membuf_bytes(lib: str, impl: str, alg: str) -> int | None:
    """The library's static work buffer for one set (registry impls.<impl>.membuf_bytes), or None."""
    impls = (_registry().libraries.get(lib) or {}).get("impls", {})
    return ((impls.get(impl) or {}).get("membuf_bytes") or {}).get(alg)


def read_heap(path: Path) -> dict[str, dict[str, int]]:
    """{alg: {op: peak}} from a raw capture's "#heap,<alg>,<impl>,<op>,<peak>,<allocs>" trailer lines (the
    adapter's heap peak per operation; adapter_wolfcrypt.c). decaps covers decaps_invalid (same call)."""
    out: dict[str, dict[str, int]] = defaultdict(dict)
    with path.open(errors="replace") as f:
        for line in f:
            if line.startswith("#heap,"):
                _, alg, _impl, op, peak, _allocs = line.strip().split(",")[:6]
                out[alg][op] = int(peak)
                if op == "decaps":
                    out[alg]["decaps_invalid"] = int(peak)
    return dict(out)


def ram_data(peak: list[dict], meta: "Meta | None" = None) -> list[dict]:
    """Per measured-peak-stack row of a library with working memory off the stack: stack + that memory per
    operation. `kind` membuf: a static caller buffer (registry membuf_bytes); heap: the run's heap peak
    per operation (#heap lines, wolfcrypt)."""
    out = []
    for s in peak:
        base = {k: s[k] for k in ("board", "lib", "impl", "alg", "ops")}
        mb = membuf_bytes(s["lib"], s["impl"], s["alg"])
        heap = (meta.heap.get((s["board"], s["lib"], s["impl"], s["alg"])) if meta else None) or {}
        if mb is not None:
            extra = {op: mb for op in s["ops"]}
            kind = "membuf"
        elif heap:
            extra = {op: heap.get(op) for op in s["ops"]}
            kind = "heap"
        else:
            continue
        # RAM is the stack's mode plus that memory: one measure under one name in the report, the summary and the
        # bundle (the project, 2026-11-15); the maximum stays as measured_peak_stack, its own measure
        stack = s.get("mode") or s["peak"]
        out.append({**base, "kind": kind, "membuf_bytes": mb, "extra": extra, "stack": stack,
                    "ram": {op: None if v is None or extra.get(op) is None else v + extra[op]
                            for op, v in stack.items()}})
    return out


def clock_cycles_data(paths: list[Path], stats: dict[Key, dict[str, float]], meta: Meta,
                      out_dir: Path | None = None) -> list[dict]:
    """Harness captures at a non-ref clock: per (board, lib, impl, alg, op, sysclk) median cycles vs the same
    build's CLOCK=ref median; sign mean, p99 and mean attempts (matched replays)."""
    seen: dict[tuple, Path] = {}
    out = []
    for p in paths:
        hr = relabel(read_rows(p), impl_label_map(p))
        meas = [r for r in hr if r["op"] != "setup"]
        if not meas:
            continue
        man = _manifest(p)
        clock = man.get("clock", {})
        sysclk = int(clock["sysclk_hz"])
        hz = float(clock.get("measured_hz") or sysclk)
        for r in meas:
            k = (r["board"], r["lib"], r["impl"], r["alg"], sysclk)
            if seen.setdefault(k, p) != p:
                raise SystemExit(f"e1_summary: {k[:4]} at {sysclk} Hz comes from both {seen[k]} and {p}; pass one run")
        att, att_src = read_attempts(p.parent)
        for key, d in group_stats(hr).items():
            board, lib, impl, alg, op = key
            ref = stats.get(key)
            ref_hz = meta.clock_hz(board, key[:4])[0]
            ok = [int(a["attempts"]) for a in att.get(alg, []) if a["match"] == "yes"] if op == "sign" else []
            out.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "op": op, "sysclk_hz": sysclk,
                        "clock_hz": hz, "n": d["n"], "median": d.get("median"), "mean": d.get("mean"),
                        "p99": d.get("p99"), "stack_max": d.get("stack_max"),
                        "median_ms": 1e3 * d["median"] / hz if d["n"] else None,
                        "ref_median": ref["median"] if ref and ref.get("n") else None,
                        "ref_ms": 1e3 * ref["median"] / ref_hz if ref and ref.get("n") else None,
                        "cycle_ratio": d["median"] / ref["median"] if ref and ref.get("n") and d["n"] else None,
                        "attempts_mean": statistics.fmean(ok) if ok else None,
                        "attempts_matched": len(ok), "attempts_rows": len(att.get(alg, [])) if op == "sign" else 0,
                        "attempts_source": str(att_src) if att_src and op == "sign" else None, "source": str(p)})
        if out_dir is not None:
            first = meas[0]
            algs = man.get("algs") or []
            tag = "_" + "+".join(a.lower() for a in algs) if algs else ""
            dest = out_dir / (f"{first['board']}_harness_{first['lib']}_{first['impl']}{tag}_{sysclk // 1_000_000}mhz"
                              f"_fw{first['fw']}.csv")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(first), lineterminator="\n")
                w.writeheader()
                w.writerows(hr)
            print(f"e1_summary: {len(hr)} harness rows at {sysclk // 1_000_000} MHz -> {dest}")
    out.sort(key=lambda c: (alg_order(c["alg"]), c["board"], c["lib"], c["impl"], c["sysclk_hz"],
                            OPS_ORDER.index(c["op"])))
    return out


def v_source(energy_csv: Path) -> str:
    """vrefint when the run's V is the MCU's own boot measurement (ppk2.json
    v_supply_source), else setpoint: runs before the measurement existed used
    the PPK2 setpoint, 3.300 V, while the ST-LINK read 3.258-3.261 V on the
    L552 energy runs, so their energies may read up to 1.2 % high."""
    meta = energy_csv.parent / "ppk2.json"
    if meta.exists():
        return json.loads(meta.read_text()).get("v_supply_source", "setpoint")
    return "setpoint"


def energy_data(paths: list[Path], out_dir: Path | None = None) -> list[dict]:
    """Energy groups from orchestrator.energy runs: energy.csv rows (energy_mj),
    energy_segments.csv (dynamic energy, pulse width, same order as the
    measured rows) and the manifest (idle_ma, clock)."""
    seen: dict[tuple, Path] = {}
    acc: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    info: dict[tuple, dict] = {}
    for p in paths:
        rows = [r for r in read_rows(p) if r["op"] != "setup"]
        man = _manifest(p)
        clock = man.get("clock", {})
        sysclk = int(clock.get("sysclk_hz", NOMINAL_HZ))
        hz = float(clock.get("measured_hz") or sysclk)
        en = man.get("energy", {})
        seg_path = p.parent / "energy_segments.csv"
        segs = list(csv.DictReader(seg_path.open())) if seg_path.exists() else []
        if segs and len(segs) != len(rows):
            raise SystemExit(f"e1_summary: {p}: {len(segs)} segments for {len(rows)} rows")
        for i, r in enumerate(rows):
            if r["status"] != "ok" or r.get("energy_mj", "") == "":
                continue
            key = (r["board"], r["lib"], r["impl"], r["alg"], r["op"], sysclk)
            if seen.setdefault(key[:4] + (sysclk,), p) != p:
                raise SystemExit(f"e1_summary: energy for {key[:4]} at {sysclk} Hz from both {seen[key[:4] + (sysclk,)]} "
                                 f"and {p}; pass one run")
            a = acc[key]
            a["e"].append(float(r["energy_mj"]))
            a["cyc"].append(int(r["elapsed"]))
            if segs and segs[i]["energy_dyn_mj"] != "":
                a["dyn"].append(float(segs[i]["energy_dyn_mj"]))
                a["width"].append(float(segs[i]["width_us"]))
            info[key] = {"hz": hz, "idle_ma": en.get("idle_ma"), "v_supply": float(r["v_supply"]),
                         "v_supply_source": v_source(p), "trigger_edges": en.get("trigger_edges"), "source": str(p)}
        if out_dir is not None and rows:
            first = rows[0]
            algs = man.get("algs") or []
            tag = "_" + "+".join(a.lower() for a in algs) if algs else ""
            out = out_dir / (f"{first['board']}_energy_{first['lib']}_{first['impl']}{tag}_{sysclk // 1_000_000}mhz"
                             f"_fw{first['fw']}.csv")
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(first), lineterminator="\n")
                w.writeheader()
                w.writerows(read_rows(p))
            print(f"e1_summary: energy rows -> {out}")
    out_rows = []
    for key in sorted(acc, key=lambda k: (alg_order(k[3]), k[0], k[1], k[2], OPS_ORDER.index(k[4]), k[5])):
        a, inf = acc[key], info[key]
        med_cyc = statistics.median(a["cyc"])
        out_rows.append({
            "board": key[0], "lib": key[1], "impl": key[2], "alg": key[3], "op": key[4], "sysclk_hz": key[5],
            "clock_hz": inf["hz"], "n": len(a["e"]), "median_cycles": med_cyc,
            "median_ms": 1e3 * med_cyc / inf["hz"],
            "energy_mj_median": statistics.median(a["e"]), "energy_mj_mean": statistics.fmean(a["e"]),
            "energy_mj_min": min(a["e"]), "energy_mj_max": max(a["e"]),
            "energy_dyn_mj_median": statistics.median(a["dyn"]) if a["dyn"] else None,
            "nj_per_cycle": 1e6 * statistics.median(a["e"]) / med_cyc,
            "idle_ma": inf["idle_ma"], "v_supply": inf["v_supply"], "v_supply_source": inf["v_supply_source"],
            "trigger_edges": inf["trigger_edges"],
            "source": inf["source"]})
    return out_rows


def energy_clock_ratio(en: list[dict]) -> list[dict]:
    """Per (board, lib, impl, alg, op) with energy at two clocks: highest / lowest."""
    by: dict[tuple, dict[int, dict]] = defaultdict(dict)
    for e in en:
        by[(e["board"], e["lib"], e["impl"], e["alg"], e["op"])][e["sysclk_hz"]] = e
    out = []
    for k, d in by.items():
        if len(d) < 2:
            continue
        lo, hi = d[min(d)], d[max(d)]
        out.append({"board": k[0], "lib": k[1], "impl": k[2], "alg": k[3], "op": k[4],
                    "low_hz": min(d), "high_hz": max(d),
                    "total_ratio": hi["energy_mj_median"] / lo["energy_mj_median"],
                    "dyn_ratio": (hi["energy_dyn_mj_median"] / lo["energy_dyn_mj_median"]
                                  if hi["energy_dyn_mj_median"] and lo["energy_dyn_mj_median"] else None),
                    "time_ratio": hi["median_ms"] / lo["median_ms"]})
    return out


def main(argv: list[str] | None = None) -> int:
    ROWS_REFUSED.clear()  # this summary's counts only (a module-level dict: not those of an earlier call)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pqm4", type=Path, action="append", default=[])
    ap.add_argument("--pqm4-size", type=Path, action="append", default=[], help="parse_pqm4 size sidecar CSV")
    ap.add_argument("--harness", type=Path, action="append", default=[])
    ap.add_argument("--harness-clock", type=Path, action="append", default=[],
                    help="harness capture at a clock other than CLOCK=ref (cycles by clock section only)")
    ap.add_argument("--energy", type=Path, action="append", default=[],
                    help="energy.csv of an orchestrator.energy run (schema v3)")
    ap.add_argument("--clock-check", action="append", default=[], metavar="BOARD=PATH",
                    help="clockcheck.json for rows without a measured clock in their manifest (pqm4 data)")
    ap.add_argument("--published", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("data/processed/e1"))
    ap.add_argument("--name", default="e1_summary", help="output basename (<name>.csv, <name>.md)")
    ap.add_argument("--tolerance", type=float, default=5.0, help="pqm4 vs published, percent")
    args = ap.parse_args(argv)

    meta = Meta()
    for spec in args.clock_check:
        board, path = spec.split("=", 1)
        meta.clock[board] = json.loads(Path(path).read_text())["measured_hz"]

    rows: list[dict[str, str]] = []
    source: dict[tuple[str, str, str, str], Path] = {}

    def add(rs: list[dict[str, str]], path: Path) -> None:
        for r in rs:
            if r["op"] == "setup":
                continue
            k = (r["board"], r["lib"], r["impl"], r["alg"])
            if source.setdefault(k, path) != path:
                raise SystemExit(f"e1_summary: {k} comes from both {source[k]} and {path}; pass one run")
        rows.extend(rs)

    for p in args.pqm4:
        add(read_rows(p), p)
    for p in args.pqm4_size:
        for r in read_rows(p):
            meta.flash[(r["board"], r["lib"], r["impl"], r["alg"])] = {"scheme": int(r["text"])}
    for p in args.harness:
        hr = relabel(read_rows(p), impl_label_map(p))
        add(hr, p)
        if not hr:
            continue
        # The run's identity comes from a measured row: a library that lacks one of
        # the algorithms emits a setup row with status "unsupported" and no impl.
        first = next((r for r in hr if r["op"] != "setup"), hr[0])
        board, lib, impl = first["board"], first["lib"], first["impl"]
        commit = (_manifest(p).get("campaign") or {}).get("commit")
        if commit:
            for r in hr:
                if r["op"] != "setup":
                    meta.run_commits.setdefault((board, lib, impl, r["alg"]), set()).add(commit)
        measured = _manifest(p).get("clock", {}).get("measured_hz")
        if measured:
            # The board-level clock is for rows without their own (pqm4): a --clock-check holds; else the
            # first harness run's, not whichever is read last.
            meta.clock.setdefault(board, float(measured))
            for alg in {r["alg"] for r in hr if r["op"] != "setup"}:
                meta.run_clock[(board, lib, impl, alg)] = float(measured)
        by, att = read_attempts(p.parent)
        for alg, a in by.items():
            meta.attempts[(board, lib, impl, alg)] = (a, att)
        for alg, h in read_heap(p).items():
            meta.heap[(board, lib, impl, alg)] = h
        # A run restricted to some parameter sets (Makefile ALGS=) is tagged as its run directory is.
        algs = _manifest(p).get("algs") or []
        for m in sorted(p.parent.glob("*.map")):
            for alg, f in flash_by_alg(m.read_text(), vendor_alg=algs[0] if len(algs) == 1 else None).items():
                meta.flash[(board, lib, impl, alg)] = f
        tag = "_" + "+".join(a.lower() for a in algs) if algs else ""
        out = args.out_dir / f"{board}_harness_{lib}_{impl}{tag}_fw{first['fw']}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(first), lineterminator="\n")
            w.writeheader()
            w.writerows(hr)
        print(f"e1_summary: {len(hr)} harness rows -> {out}")

    stats = group_stats(rows)
    for r in rows:
        if r["op"] == "keypair" and r.get("sk_bytes"):
            meta.sk_bytes.setdefault((r["board"], r["lib"], r["impl"], r["alg"]), int(r["sk_bytes"]))
    pub_speed, pub_stack = parse_published(args.published)
    energy = energy_data(args.energy, args.out_dir)
    energy_at = {(e["board"], e["lib"], e["impl"], e["alg"], e["op"], e["sysclk_hz"]): e["energy_mj_median"]
                 for e in energy}

    groups = []
    for key, d in stats.items():
        board, lib, impl, alg, op = key
        hz, measured = meta.clock_hz(board, (board, lib, impl, alg))
        r = ratio_ref(stats, key)
        fl = meta.flash.get((board, lib, impl, alg), {})
        groups.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "op": op, "n": d["n"],
                       **{k: d.get(k) for k in ("median", "mean", "sem", "min", "max", "p99", "stack_mode", "stack_max")},
                       "clock_hz": hz, "clock_measured": measured,
                       "median_ms": 1e3 * d["median"] / hz if d["n"] else None, "ratio_ref": r,
                       "flash_scheme": fl.get("scheme"), "flash_fips202": fl.get("fips202"),
                       "keccak": "asm (pqm4)" if lib == "pqm4" else KECCAK.get((lib, impl), ""),
                       **{f"energy_mj_{c}": energy_at.get((*key, hz_c)) for c, hz_c in ENERGY_CLOCKS.items()},
                       "qualified": meta.qualified(board, lib, impl, alg)})

    summary_path = args.out_dir / f"{args.name}.csv"
    with summary_path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["board", "lib", "impl", "alg", "op", "n", "median", "mean", "sem", "min", "max",
                    "stack_mode", "stack_max", "clock_hz", "clock_measured", "median_ms", "ratio_ref",
                    "flash_scheme", "flash_fips202", "keccak", *(f"energy_mj_{c}" for c in ENERGY_CLOCKS), "p99",
                    "qualified"])
        for g in groups:
            w.writerow([g["board"], g["lib"], g["impl"], g["alg"], g["op"], g["n"],
                        *(f"{g[k]:.1f}" if g[k] is not None else "" for k in ("median", "mean", "sem", "min", "max")),
                        "" if g["stack_mode"] is None else g["stack_mode"],
                        "" if g["stack_max"] is None else g["stack_max"],
                        f"{g['clock_hz']:.0f}", int(g["clock_measured"]),
                        "" if g["median_ms"] is None else f"{g['median_ms']:.3f}",
                        "" if g["ratio_ref"] is None else f"{g['ratio_ref']:.4f}",
                        "" if g["flash_scheme"] is None else g["flash_scheme"],
                        "" if g["flash_fips202"] is None else g["flash_fips202"], g["keccak"],
                        *("" if g[f"energy_mj_{c}"] is None else f"{g[f'energy_mj_{c}']:.4f}" for c in ENERGY_CLOCKS),
                        "" if g["p99"] is None else g["p99"], g["qualified"]])
    print(f"e1_summary: {len(stats)} groups -> {summary_path}")

    published = []
    for (board, lib, impl, alg, op), d in stats.items():
        pub = pub_speed.get((alg.lower(), impl, op))
        if lib != "pqm4" or not d["n"] or pub is None:
            continue
        dm = pct(d["mean"], pub["avg"])
        published.append({"impl": impl, "alg": alg, "op": op, "mean": d["mean"], "published_avg": pub["avg"],
                          "published_n": pub["n"], "delta_mean_pct": dm, "min": d["min"],
                          "published_min": pub["min"], "delta_min_pct": pct(d["min"], pub["min"]),
                          "median": d["median"], "stack_mode": d.get("stack_mode"),
                          "published_stack": pub_stack.get((alg.lower(), impl, op)),
                          "within_tolerance": abs(dm) <= args.tolerance})
    vs_clean = []
    for (board, lib, impl, alg, op), d in stats.items():
        ref = stats.get((REF_BOARD, "pqm4", "clean", alg, op))
        if lib != "pqclean" or not d["n"] or not ref or not ref["n"]:
            continue
        vs_clean.append({"board": board, "impl": impl, "alg": alg, "op": op, "median": d["median"],
                         "pqm4_clean_median": ref["median"], "delta_median_pct": pct(d["median"], ref["median"]),
                         "mean": d["mean"], "pqm4_clean_mean": ref["mean"],
                         "delta_mean_pct": pct(d["mean"], ref["mean"])})
    cross = []
    for (board, lib, impl, alg, op), d in stats.items():
        ref = stats.get((REF_BOARD, lib, impl, alg, op))
        if board == REF_BOARD or not d["n"] or not ref or not ref.get("n"):
            continue
        cross.append({"board": board, "lib": lib, "impl": impl, "alg": alg, "op": op, "median": d["median"],
                      "ref_median": ref["median"], "delta_median_pct": pct(d["median"], ref["median"]),
                      "stack_mode_delta": (d["stack_mode"] - ref["stack_mode"]
                                           if "stack_mode" in d and "stack_mode" in ref else None)})
    native = native_vs_pqclean_data(stats)
    ext_mu = external_mu_data(rows, stats)
    sign_att = sign_attempts_data(stats, meta)
    peak = peak_stack_data(stats, meta)
    ram = ram_data(peak, meta)
    by_clock = clock_cycles_data(args.harness_clock, stats, meta, args.out_dir)

    md: list[str] = ["**E1 per algorithm**"]
    md += alg_tables(stats, meta)

    md.append("\n**pqm4 (ours) vs published `benchmarks.md`**\n")
    md.append(f"| impl | alg | op | ours mean | published AVG (n) | Δ mean | ours min | published MIN | Δ min | "
              f"ours median | stack ours / published | within {args.tolerance:g}% |")
    md.append("| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | :-: |")
    for p in published:
        st, pst = p["stack_mode"], p["published_stack"]
        md.append(f"| {p['impl']} | {p['alg']} | {p['op']} | {fmt(p['mean'])} | {fmt(p['published_avg'])} "
                  f"({p['published_n']}) | {p['delta_mean_pct']:+.2f}% | {fmt(p['min'])} | {fmt(p['published_min'])} | "
                  f"{p['delta_min_pct']:+.2f}% | {fmt(p['median'])} | {fmt(st) if st else '?'} / "
                  f"{fmt(pst) if pst else '?'} | {'yes' if p['within_tolerance'] else 'NO'} |")
    worst = max((abs(p["delta_mean_pct"]) for p in published), default=0.0)
    md.append(f"\nLargest |Δ mean|: {worst:.2f}%.")

    md.append("\n**LIB=pqclean vs pqm4 `clean` on the L4R5ZI (same PQClean scheme code)**\n")
    md.append("| board | impl | alg | op | harness median | pqm4 clean median | Δ median | harness mean | "
              "pqm4 clean mean | Δ mean |")
    md.append("| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: |")
    for v in vs_clean:
        md.append(f"| {v['board']} | {v['impl']} | {v['alg']} | {v['op']} | {fmt(v['median'])} | "
                  f"{fmt(v['pqm4_clean_median'])} | {v['delta_median_pct']:+.2f}% | {fmt(v['mean'])} | "
                  f"{fmt(v['pqm4_clean_mean'])} | {v['delta_mean_pct']:+.2f}% |")

    if cross:
        md.append("\n**Same build across boards: Δ median vs the L4R5ZI (cycles, CLOCK=ref)**\n")
        md.append("| board | lib | impl | alg | op | median | L4R5ZI median | Δ median | stack_mode Δ (B) |")
        md.append("| --- | --- | --- | --- | --- | --: | --: | --: | --: |")
        for c in cross:
            ds = "" if c["stack_mode_delta"] is None else f"{c['stack_mode_delta']:+,.0f}"
            md.append(f"| {c['board']} | {c['lib']} | {c['impl']} | {c['alg']} | {c['op']} | {fmt(c['median'])} | "
                      f"{fmt(c['ref_median'])} | {c['delta_median_pct']:+.2f}% | {ds} |")

    if native:
        md.append("\n**Same core, other library: native c vs pqclean_c, Δ median**\n")
        md.append("| board | lib | alg | op | native median | pqclean_c median | Δ median |")
        md.append("| --- | --- | --- | --- | --: | --: | --: |")
        for n in native:
            md.append(f"| {n['board']} | {n['lib']} | {n['alg']} | {n['op']} | {fmt(n['median'])} | "
                      f"{fmt(n['pqclean_c_median'])} | {n['delta_pct']:+.2f}% |")

    if ext_mu:
        md.append("\n**External μ: sign vs sign_mu (same message and randomness, identical signatures)**\n")
        md.append("| board | lib | impl | alg | sign median | sign_mu median | μ cost, paired median (min–max) | "
                  "stack_mode sign / sign_mu | pairs |")
        md.append("| --- | --- | --- | --- | --: | --: | --: | --: | --: |")
        for e in ext_mu:
            md.append(f"| {e['board']} | {e['lib']} | {e['impl']} | {e['alg']} | {fmt(e['sign_median'])} | "
                      f"{fmt(e['sign_mu_median'])} | {fmt(e['mu_cost_median'])} ({fmt(e['mu_cost_min'])}–"
                      f"{fmt(e['mu_cost_max'])}) | {_fmt_or(e['sign_stack_mode'])} / {_fmt_or(e['sign_mu_stack_mode'])} | "
                      f"{e['n_pairs']} |")

    if sign_att:
        md.append("\n**ML-DSA signing: mean and p99 cycles, mean signing attempts**\n")
        md.append("Attempts: rejection-loop iterations per signature, by host replay of the run's seed "
                  "(orchestrator/e1_attempts.py); an iteration counts only if the replayed signature's digest "
                  "equals the board's (matched / rows). Reference: stage 9e.\n")
        md.append("| board | lib | impl | alg | op | n | mean cycles | p99 cycles | mean attempts (± sem) | "
                  "matched / rows | reference | Δ |")
        md.append("| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: |")
        for s in sign_att:
            am = "–" if s["attempts_mean"] is None else (
                f"{s['attempts_mean']:.3f}" + (f" ± {s['attempts_sem']:.3f}" if s["attempts_sem"] else ""))
            dl = "–" if s["attempts_delta_pct"] is None else f"{s['attempts_delta_pct']:+.1f}%"
            md.append(f"| {s['board']} | {s['lib']} | {s['impl']} | {s['alg']} | {s['op']} | {s['n']} | "
                      f"{fmt(s['mean'])} | {fmt(s['p99'])} | {am} | {s['attempts_matched']} / {s['attempts_rows']} | "
                      f"{_fmt_or(s['attempts_ref'], '.3f')} | {dl} |")

    if peak:
        md.append("\n**Measured peak stack (bytes; stack_max, the deepest iteration) and secret-key size**\n")
        md.append("Peak: the deepest painted-stack reading over all iterations (a SysTick frame may add up to "
                  "104 B). Secret key: seed form (FIPS 203 d‖z, FIPS 204 ξ) / expanded, as the harness stores it.\n")
        md.append("| board | lib | impl | alg | ops | measured peak stack | secret key seed / expanded (B) |")
        md.append("| --- | --- | --- | --- | --- | --: | --: |")
        for s in peak:
            md.append(f"| {BOARD_NAME.get(s['board'], s['board'])} | {s['lib']} | {s['impl']} | {s['alg']} | "
                      f"{' / '.join(s['ops'])} | {' / '.join(_fmt_or(s['peak'][op]) for op in s['ops'])} | "
                      f"{_fmt_or(s['sk_seed_bytes'])} / {_fmt_or(s['sk_expanded_bytes'])} |")

    if ram:
        md.append("\n**RAM: the stack's mode + working memory off the stack (bytes)**\n")
        md.append(MEMBUF_NOTE + "heap: the operation's heap "
                  "peak, bytes the library requested (`#heap` trailer lines; wolfCrypt with WOLFSSL_SMALL_STACK, "
                  "counted by the E2 client's allocator hooks).\n")
        md.append("| board | lib | impl | alg | ops | stack (mode) | kind | buffer / heap peak | stack + that |")
        md.append("| --- | --- | --- | --- | --- | --: | --- | --: | --: |")
        for r in ram:
            md.append(f"| {BOARD_NAME.get(r['board'], r['board'])} | {r['lib']} | {r['impl']} | {r['alg']} | "
                      f"{' / '.join(r['ops'])} | {' / '.join(_fmt_or(r['stack'][op]) for op in r['ops'])} | "
                      f"{r['kind']} | {' / '.join(_fmt_or(r['extra'][op]) for op in r['ops'])} | "
                      f"{' / '.join(_fmt_or(r['ram'][op]) for op in r['ops'])} |")

    if by_clock:
        md.append("\n**Cycles by clock: same build at a non-ref clock vs CLOCK=ref (median)**\n")
        md.append("A ratio above 1 is the cost of flash wait states (and what the cache does not hide) at the "
                  "higher clock; ms at each run's measured clock. Attempts for sign rows as in the signing table.\n")
        md.append("| board | lib | impl | alg | op | clock | n | median | ref median | ratio | ms | ref ms | "
                  "mean | p99 | mean attempts (matched / rows) |")
        md.append("| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |")
        for c in by_clock:
            at = "" if c["op"] != "sign" else (
                f"{_fmt_or(c['attempts_mean'], '.3f')} ({c['attempts_matched']} / {c['attempts_rows']})")
            md.append(f"| {c['board']} | {c['lib']} | {c['impl']} | {c['alg']} | {c['op']} | "
                      f"{c['sysclk_hz'] / 1e6:g} MHz | {c['n']} | {_fmt_or(c['median'])} | {_fmt_or(c['ref_median'])} | "
                      f"{_fmt_or(c['cycle_ratio'], '.3f')} | {_fmt_or(c['median_ms'], ',.2f')} | "
                      f"{_fmt_or(c['ref_ms'], ',.2f')} | {_fmt_or(c['mean'])} | {_fmt_or(c['p99'])} | {at} |")

    md += keccak_share(stats)

    ratios = energy_clock_ratio(energy)
    if energy:
        md.append("\n**Energy per operation (PPK2 source meter, MCU supply only; median)**\n")
        md.append("Total = sum of I·V·dt over the trigger pulse; dynamic = total − idle current × V × pulse width. "
                  "The summary CSV's `energy_mj_ref` / `energy_mj_nominal` are the totals at 20 / 110 MHz.\n")
        md.append("V is the supply used for I·V·dt: `vrefint` = the MCU's own boot measurement, `setpoint` = the "
                  "PPK2's 3.300 V (runs before the measurement existed; the ST-LINK read 3.258-3.261 V, so these "
                  "energies may read up to 1.2 % high).\n")
        md.append("| board | lib | impl | alg | op | clock | n | median ms | total mJ (min–max) | dynamic mJ | "
                  "nJ/cycle | idle mA | V | V source |")
        md.append("| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --- |")
        for e in energy:
            md.append(f"| {e['board']} | {e['lib']} | {e['impl']} | {e['alg']} | {e['op']} | "
                      f"{e['sysclk_hz'] / 1e6:g} MHz | {e['n']} | {e['median_ms']:.3f} | {e['energy_mj_median']:.4f} "
                      f"({e['energy_mj_min']:.4f}–{e['energy_mj_max']:.4f}) | {_fmt_or(e['energy_dyn_mj_median'], '.4f')} | "
                      f"{e['nj_per_cycle']:.3f} | {_fmt_or(e['idle_ma'], '.3f')} | {e['v_supply']:.3f} | "
                      f"{e['v_supply_source']} |")
    if ratios:
        md.append("\n**Energy at the high clock / the low clock (same operation, median)**\n")
        md.append("| board | lib | alg | op | clocks | time ratio | total energy ratio | dynamic energy ratio |")
        md.append("| --- | --- | --- | --- | --- | --: | --: | --: |")
        for r in ratios:
            md.append(f"| {r['board']} | {r['lib']} | {r['alg']} | {r['op']} | {r['high_hz'] / 1e6:g} / "
                      f"{r['low_hz'] / 1e6:g} MHz | {r['time_ratio']:.3f} | {r['total_ratio']:.3f} | "
                      f"{_fmt_or(r['dyn_ratio'], '.3f')} |")
    text = "\n".join(md) + "\n"
    print(text)
    (args.out_dir / f"{args.name}.md").write_text(text)

    doc = {
        "generated_by": "orchestrator/e1_summary.py",
        "inputs": {"pqm4": [str(p) for p in args.pqm4], "pqm4_size": [str(p) for p in args.pqm4_size],
                   "harness": [str(p) for p in args.harness],
                   "harness_clock": [str(p) for p in args.harness_clock], "energy": [str(p) for p in args.energy],
                   "published": str(args.published),
                   "clock_check": args.clock_check},
        "reference": {"board": REF_BOARD, "impl": FAMILY_REF_IMPL},
        "clock": {b: {"hz": meta.clock_hz(b)[0], "measured": meta.clock_hz(b)[1]}
                  for b in sorted({g["board"] for g in groups})},
        "groups": groups,
        "per_algorithm": alg_table_data(stats, meta),
        "pqm4_vs_published": {"tolerance_pct": args.tolerance, "largest_abs_delta_mean_pct": worst,
                              "rows": published},
        "pqclean_vs_pqm4_clean": vs_clean,
        "across_boards": cross,
        "native_vs_pqclean_c": native,
        "external_mu": ext_mu,
        "sign_attempts": sign_att,
        "measured_peak_stack": peak,
        "ram_stack_plus_buffer": ram,
        "cycles_by_clock": by_clock,
        "keccak_share": keccak_share_data(stats),
        "energy": energy,
        "energy_clock_ratio": ratios,
        # per raw capture: rows refused by their CRC (schema 5+; none can be refused before schema 5)
        "rows_refused": {k: v for k, v in sorted(ROWS_REFUSED.items()) if v},
        "rows_refused_total": sum(ROWS_REFUSED.values()),
    }
    json_path = args.out_dir / f"{args.name}.json"
    json_path.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"e1_summary: {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
