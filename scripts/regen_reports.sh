#!/usr/bin/env bash
# scripts/regen_reports.sh: run every argument-free generator of data/processed and docs/, each logged to
# runs/regen/<module>.log; then list what changed in the tree. Run it before and after any change that must not move a
# number (nothing changes).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PY=.venv/bin/python; mkdir -p runs/regen
FAILED=0
run() { local t0=$SECONDS; if $PY -m "$@" >"runs/regen/$1.log" 2>&1; then echo "ok   $* ($((SECONDS - t0)) s)"; else echo "FAIL $* ($((SECONDS - t0)) s; runs/regen/$1.log)"; FAILED=$((FAILED + 1)); fi; }
run orchestrator.e1_combined
run orchestrator.energy_ab
run orchestrator.e2_late_server
run orchestrator.planned_tags
run orchestrator.e2_final_report
run orchestrator.leo_broad_validation
run orchestrator.paper1_pairs
run orchestrator.e3_report --campaign final_e3_main --report
run orchestrator.e3_report --campaign final_e3b_main --baseline final_e3_main --report
run orchestrator.e3_report --campaign final_e3b_lp --baseline final_e3_main final_e3b_main --report
run orchestrator.e4_report --write docs/e4_report.md
run orchestrator.e4_report --final --write docs/e4_report.md
run orchestrator.paper1_p3
run orchestrator.paper1_finished_cause
run orchestrator.paper1_hrr
run orchestrator.e2_ch2_first_fragment
# paper 1, P-2 (2026-12-02): the fragment-triggered Finished copies of the dedicated run's rate-limit-off arms
run orchestrator.e2_fragment_age --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0000-s00 --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0001-s00 --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0004-s00 --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0006-s00 --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0016-s00 --run data/raw/e2/l552zeq/wolfssl/3c5eead44904/paper1_run-85230a6-0017-s00 --out-dir data/processed/e2 --name paper1_fragment_age --total "paper1_run-85230a6-0016 + 0017=paper1_run-85230a6-0016,paper1_run-85230a6-0017"
echo "--- changed in the committed tree:"
git status --porcelain -- data/processed docs paper
exit $(( FAILED > 0 ))
