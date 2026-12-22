#!/usr/bin/env bash
# scripts/e1_l4r5zi.sh
#
# E1 reference runs on the NUCLEO-L4R5ZI-P (ST-LINK attached to WSL,
# /dev/ttyACM0). Raw output goes to data/raw/e1/l4r5zi/<library>/<commit>/<run>/
# with a manifest.json; nothing there is edited afterwards.
#
#   bash scripts/e1_l4r5zi.sh harness [pqclean|pqm4]   our harness, LIB=pqclean,
#                                                     FIPS202 variant (default pqclean);
#                                                     = scripts/e1_harness.sh run l4r5zi pqclean
#   bash scripts/e1_l4r5zi.sh pqm4 <scheme> <iterations>
#                                                     pqm4's benchmarks.py (speed, stack, size)
#
# Environment: ITERATIONS (harness, default 1000), SEED (default 1),
# MSG_BYTES (default 59, pqm4's MLEN), TIMEOUT (seconds, default 7200).
#
# pqm4 is built in build/pqm4-work/, a copy of libs/pqm4 (its build writes
# into the tree, and libs/ is never modified).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv/bin/python"
export PATH="/opt/arm-gnu-toolchain-13.3.rel1/bin:$PATH"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CLOCK_NOTE="HSI16 -> PLL M=1 N=10 R=/8, range 1, 0 WS, I/D-cache + prefetch (pqm4 CLOCK_BENCHMARK)"
TIMEOUT="${TIMEOUT:-7200}"

case "${1:-}" in
harness)
  # Kept for the commands in the notebook; scripts/e1_harness.sh does the work.
  exec bash "$ROOT/scripts/e1_harness.sh" run l4r5zi pqclean "${2:-pqclean}"
  ;;
pqm4)
  SCHEME="${2:?scheme}"; ITER="${3:?iterations}"
  WORK="build/pqm4-work"
  rsync -a --delete --exclude='.git' --exclude='benchmarks/' libs/pqm4/ "$WORK/"
  PQM4C="$(git -C libs/pqm4 rev-parse --short=12 HEAD)"
  OUT="data/raw/e1/l4r5zi/pqm4/$PQM4C/${STAMP}_benchmarks_${SCHEME}_i${ITER}"
  mkdir -p "$OUT"
  # A failed run keeps whatever pqm4 wrote (benchmarks/ holds the board output,
  # including any ERROR line; mupq.log the exceptions), and its manifest records
  # the exit status.
  RC=0
  ( cd "$WORK" && { make clean PLATFORM=nucleo-l4r5zi >/dev/null 2>&1 || true; } && rm -rf benchmarks
    "$PY" benchmarks.py -p nucleo-l4r5zi -u /dev/ttyACM0 -i "$ITER" --nohashing "$SCHEME" ) \
    > "$OUT/benchmarks_stdout.log" 2>&1 || RC=$?
  [[ -d "$WORK/benchmarks" ]] && cp -r "$WORK/benchmarks" "$OUT/benchmarks"
  [[ -f "$WORK/mupq.log" ]] && cp "$WORK/mupq.log" "$OUT/"
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board l4r5zi --clock-hz 20000000 \
      --clock-note "$CLOCK_NOTE" --lib pqm4=libs/pqm4 --lib mupq=libs/pqm4/mupq \
      --lib libopencm3=libs/pqm4/libopencm3 --lib pqm4-pqclean=libs/pqm4/mupq/pqclean \
      --flags "pqm4 defaults: -O3 -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16, AIO=1, LTO off, nosys.specs" \
      --command "cd $WORK && python benchmarks.py -p nucleo-l4r5zi -u /dev/ttyACM0 -i $ITER --nohashing $SCHEME" \
      --seed "none: pqm4 randombytes() reads the STM32 hardware TRNG" --iterations "$ITER (speed); stack and size once" \
      --note "pqm4 in-tree build in $WORK (rsync of libs/pqm4 without .git)" \
      --note "benchmarks.py exit status $RC$([[ $RC -ne 0 ]] && echo ': FAILED, see benchmarks_stdout.log')"
  echo "e1: $OUT"
  exit "$RC"
  ;;
*)
  sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
  ;;
esac
