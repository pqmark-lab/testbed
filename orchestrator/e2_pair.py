"""Paired comparison of two E2 runs trial by trial (2026-10-23).

Runs of one campaign family draw trial k's handshake seed, link seed and loss
stream from (seed_base, link_seed, k), so two runs that differ in one setting
can be compared trial by trial. Trials pair only when both are ok and their
seed, link_seed and loss_seed agree (otherwise the pair is refused, not
skipped). Per metric (handshake s from e2.csv; Finished copies and server ACKs
down from the link log, orchestrator/e2_link.py):

    n, B lower in (of the non-tied pairs), exact two-sided sign test p,
    median paired difference (B - A), median ratio B / A,
    and, unpaired over all ok trials, the medians and a permutation test on
    their difference (--permutations, seeded with --seed)

    python -m orchestrator.e2_pair --a RUN_A [--a SEG2 ...] --b RUN_B [--b ...] \\
        [--label-a w3 --label-b w16] --out FILE.md

A and B may each be several segments of one run.
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
from math import comb
from pathlib import Path

from orchestrator import e2_link as el
from orchestrator import server_late as sl

METRICS = (("handshake_s", "handshake (s)"), ("finished_up", "Finished copies"), ("ack_down", "server ACKs down"))


def trials(runs: list[Path]) -> dict[int, dict[str, object]]:
    out: dict[int, dict[str, object]] = {}
    for run in runs:
        e2 = {int(r["trial"]): r for r in el.read_csv(run / "e2.csv")}
        link = {int(r["trial"]): r for r in (el.marker_rows(run, 82) or [])}
        late = sl.late_trials(run)
        for t, r in e2.items():
            out[t] = {"result": r["result"], "hs_result": r.get("hs_result", ""), "late": t in late,
                      "seed": (r["seed"], r["link_seed"], r.get("loss_seed", "")),
                      "handshake_s": float(r["handshake_ms"]) / 1e3 if r["handshake_ms"] else None,
                      "finished_up": link[t]["finished_up"] if t in link else None,
                      "ack_down": link[t]["ack_down"] if t in link else None}
    return out


def sign_p(lower: int, n: int) -> float:
    """Exact two-sided sign test: P(a split at least this uneven | p = 1/2)."""
    if n == 0:
        return 1.0
    k = min(lower, n - lower)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


BOOTSTRAP = 10000  # bootstrap resamples for the ratio interval (seeded with --seed)


def mcnemar_p(a_only: int, b_only: int) -> float:
    """Exact McNemar test on paired completion (paper 1, item A5): under H0 the discordant pairs split 1/2 : 1/2, so
    the exact two-sided p is the sign test on the discordant counts."""
    return sign_p(a_only, a_only + b_only)


MEASURES = {"session": "result", "handshake": "hs_result"}  # what "completed" means, by the e2.csv column read


def completion(ta: dict[int, dict], tb: dict[int, dict], measure: str = "session") -> dict[str, object]:
    """Paired completion over the trials present in both runs with the same seeds: both completed, only A, only B,
    neither; and the exact McNemar p on the discordant pairs. A seed mismatch refuses the pair, as compare() does.
    `measure`: "session" (result ok: the handshake, then the application data within its timeout) or "handshake"
    (hs_result ok); an app_timeout trial completed its handshake but not its session (2026-11-16, the paper-1 run)."""
    if measure not in MEASURES:
        raise ValueError(f"e2_pair: measure {measure!r} is not one of {sorted(MEASURES)}")
    col = MEASURES[measure]
    common = sorted(t for t in ta if t in tb)
    bad = [t for t in common if ta[t]["seed"] != tb[t]["seed"]]
    if bad:
        raise SystemExit(f"e2_pair: trials {bad} differ in seed, link_seed or loss_seed: not paired runs")
    ok = lambda v: v[col] == "ok"  # noqa: E731
    both = sum(ok(ta[t]) and ok(tb[t]) for t in common)
    a_only = sum(ok(ta[t]) and not ok(tb[t]) for t in common)
    b_only = sum(ok(tb[t]) and not ok(ta[t]) for t in common)
    # the rule (2026-11-16): a failure on a server_late trial is a knock-on failure, reported apart; the
    # in-step test uses only the pairs where neither trial is server_late
    knock_a = sum((not ok(ta[t])) and bool(ta[t].get("late")) for t in common)
    knock_b = sum((not ok(tb[t])) and bool(tb[t].get("late")) for t in common)
    step = [t for t in common if not (ta[t].get("late") or tb[t].get("late"))]
    sa = sum(ok(ta[t]) and not ok(tb[t]) for t in step)
    sb = sum(ok(tb[t]) and not ok(ta[t]) for t in step)
    return {"measure": measure, "pairs": len(common), "both": both, "a_only": a_only, "b_only": b_only,
            "neither": len(common) - both - a_only - b_only, "mcnemar_p": mcnemar_p(a_only, b_only),
            "knock_on_a": knock_a, "knock_on_b": knock_b, "in_step_pairs": len(step), "in_step_a_only": sa,
            "in_step_b_only": sb, "in_step_mcnemar_p": mcnemar_p(sa, sb)}


def bootstrap_ci(ratios: list[float], n: int, seed: int, level: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap interval of the median of the paired ratios (paper 1, item A5): resample the pairs with
    replacement n times (seeded), take each resample's median, and the (1-level)/2 and (1+level)/2 quantiles."""
    if not ratios:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    meds = sorted(statistics.median(rng.choices(ratios, k=len(ratios))) for _ in range(n))
    lo = meds[int((1 - level) / 2 * (n - 1))]
    hi = meds[int((1 + level) / 2 * (n - 1))]
    return lo, hi


def perm_p(a: list[float], b: list[float], n: int, seed: int) -> float:
    rng, pool = random.Random(seed), a + b
    obs = abs(statistics.median(a) - statistics.median(b))
    hits = 0
    for _ in range(n):
        rng.shuffle(pool)
        hits += abs(statistics.median(pool[:len(a)]) - statistics.median(pool[len(a):])) >= obs
    return (hits + 1) / (n + 1)


def compare(ta: dict[int, dict], tb: dict[int, dict], permutations: int, seed: int,
            exclude_late: bool = True, bootstrap: int = BOOTSTRAP) -> tuple[list[int], list[dict]]:
    """Durations paired over the trials whose sessions completed in both. With `exclude_late` (the default, the
    rule of 2026-11-16; orchestrator/server_late.py) a pair is dropped if either arm's trial is server_late, and the
    unpaired medians leave out server_late trials too; each row says how many pairs were dropped (`late_dropped`).
    exclude_late=False gives the as-measured values reported beside them."""
    ok_both = sorted(t for t in ta if t in tb and ta[t]["result"] == tb[t]["result"] == "ok")
    late = lambda v: exclude_late and bool(v.get("late"))  # noqa: E731
    both = [t for t in ok_both if not (late(ta[t]) or late(tb[t]))]
    bad = [t for t in both if ta[t]["seed"] != tb[t]["seed"]]
    if bad:
        raise SystemExit(f"e2_pair: trials {bad} differ in seed, link_seed or loss_seed: not paired runs")
    rows = []
    for key, label in METRICS:
        pairs = [(float(ta[t][key]), float(tb[t][key])) for t in both if ta[t][key] is not None and tb[t][key] is not None]
        d = [y - x for x, y in pairs]
        lower, nz = sum(v < 0 for v in d), sum(v != 0 for v in d)
        ua = [float(v[key]) for v in ta.values() if v["result"] == "ok" and v[key] is not None and not late(v)]
        ub = [float(v[key]) for v in tb.values() if v["result"] == "ok" and v[key] is not None and not late(v)]
        ratios = [y / x for x, y in pairs if x]
        ci = bootstrap_ci(ratios, bootstrap, seed)
        rows.append({"metric": label, "n": len(pairs), "late_dropped": len(ok_both) - len(both), "lower": lower, "nonzero": nz, "sign_p": sign_p(lower, nz),
                     "median_diff": statistics.median(d), "median_ratio": statistics.median(ratios),
                     "ratio_ci_low": ci[0], "ratio_ci_high": ci[1],
                     "n_a": len(ua), "n_b": len(ub), "median_a": statistics.median(ua), "median_b": statistics.median(ub),
                     "perm_p": perm_p(ua, ub, permutations, seed)})
    return both, rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--a", type=Path, action="append", required=True)
    ap.add_argument("--b", type=Path, action="append", required=True)
    ap.add_argument("--label-a", default="A")
    ap.add_argument("--label-b", default="B")
    ap.add_argument("--permutations", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    ta, tb = trials(args.a), trials(args.b)
    both, rows = compare(ta, tb, args.permutations, args.seed)
    A, B = args.label_a, args.label_b
    lines = [f"{B} ({', '.join(p.name for p in args.b)}) against {A} ({', '.join(p.name for p in args.a)}), "
             f"paired by trial: {len(both)} trials ok in both; unpaired: permutation test on the median difference, "
             f"{args.permutations} permutations, seed {args.seed} (orchestrator/e2_pair.py).", "",
             f"| metric | pairs | {B} lower | sign p | median diff ({B} - {A}) | median ratio (95 % CI) | "
             f"median {A} (n) | median {B} (n) | unpaired p |",
             "| --- | --: | --: | --: | --: | --: | --: | --: | --: |"]
    for r in rows:
        lines.append(f"| {r['metric']} | {r['n']} | {r['lower']} of {r['nonzero']} | {r['sign_p']:.2g} | "
                     f"{r['median_diff']:+.1f} | {r['median_ratio']:.3f} ({r['ratio_ci_low']:.3f}-"
                     f"{r['ratio_ci_high']:.3f}) | {r['median_a']:.1f} ({r['n_a']}) | "
                     f"{r['median_b']:.1f} ({r['n_b']}) | {r['perm_p']:.2g} |")
    lines.append("")
    for measure in ("handshake", "session"):
        c = completion(ta, tb, measure)
        lines.append(f"Completion of the {measure} ({MEASURES[measure]} ok), paired by trial ({c['pairs']} trials in both, "
                     f"same seeds): both completed {c['both']}, only {A} {c['a_only']}, only {B} {c['b_only']}, neither "
                     f"{c['neither']}; exact McNemar test on the {c['a_only'] + c['b_only']} discordant pairs: "
                     f"p = {c['mcnemar_p']:.2g}.")
    lines.append(f"Durations pair the trials whose sessions completed in both runs. Ratio interval: percentile bootstrap "
                 f"of the median paired ratio, {BOOTSTRAP} resamples, seed {args.seed}.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
