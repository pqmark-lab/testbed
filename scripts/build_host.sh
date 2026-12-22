#!/usr/bin/env bash
# scripts/build_host.sh
#
# Build and self-test every crypto submodule for the x86-64 Linux host.
# Nothing under libs/ is modified: source trees that only build in-tree
# (mlkem-native, mldsa-native, PQClean) are rsync'd into build/host/<lib>/src/
# first. liboqs is built out-of-tree via CMake.
#
# Expects: gcc, make, cmake >= 3.5, ninja (optional), python3, libssl-dev,
#          rsync, perf-tools (optional, only for PERF-cycle benches).
#
# Invoke from the repo root:  bash scripts/build_host.sh
# Build artifacts and logs land in build/host/.
#
# Exit status: 0 only if every check in the summary table is PASS. Test
# failures are collected and reported at the end (exit 1); a failing build
# step aborts immediately and the summary is still printed (non-zero exit).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/build/host"
LOGS="$BUILD/logs"
mkdir -p "$BUILD" "$LOGS"

JOBS="$(nproc 2>/dev/null || echo 4)"

CURRENT_STEP=""
step() { CURRENT_STEP="$*"; printf '\n==== %s ====\n' "$*"; }

# ---------------------------------------------------------------------------
# Result collection. Every test goes through check / check_sha256 so that a
# failure is recorded instead of aborting the run or being silently ignored.
# ---------------------------------------------------------------------------
RESULTS=()
record() {
  RESULTS+=("$1|$2")
  printf '  %-48s %s\n' "$1" "$2"
}
show_tail() { echo "    --- last lines of $1 ---"; tail -5 "$1" 2>/dev/null | sed 's/^/    /' || true; }

# check NAME LOG CMD...   PASS iff CMD exits 0.
check() {
  local name="$1" log="$2"; shift 2
  if "$@" > "$log" 2>&1; then
    record "$name" PASS
  else
    record "$name" FAIL; show_tail "$log"
  fi
}

# check_sha256 NAME LOG EXPECTED CMD...   PASS iff CMD exits 0 and the
# SHA-256 of its stdout equals EXPECTED (stderr goes to LOG.stderr).
check_sha256() {
  local name="$1" log="$2" want="$3"; shift 3
  local got=""
  if [[ -z "$want" ]]; then
    record "$name" "FAIL (no reference hash)"; return
  fi
  if "$@" > "$log" 2> "$log.stderr"; then
    got="$(sha256sum "$log" | cut -d' ' -f1)"
    if [[ "$got" == "$want" ]]; then
      record "$name" PASS
    else
      record "$name" "FAIL (sha256 $got != $want)"
    fi
  else
    record "$name" "FAIL (exit $?)"; show_tail "$log.stderr"
  fi
}

# Read "<key>: <value>" from a META.yml without needing PyYAML. Some
# upstream META.yml files have CRLF line endings, so strip the \r.
meta_field() { sed -n "s/^$2: *//p" "$1" | tr -d '\r' | head -1; }

# JSON field from a liboqs kats.json: kats_single FILE ALG
kats_single() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]["single"])' "$1" "$2"; }

summary() {
  local rc=$?
  echo
  echo "==== Summary ===="
  local fails=0 r
  for r in "${RESULTS[@]}"; do
    printf '  %-48s %s\n' "${r%%|*}" "${r#*|}"
    [[ "${r#*|}" == PASS ]] || fails=$((fails + 1))
  done
  if (( rc != 0 )) && [[ "${SUMMARY_DONE:-0}" != 1 ]]; then
    printf '  %-48s %s\n' "build step: $CURRENT_STEP" "ABORTED (exit $rc)"
    echo "RESULT: FAIL (aborted during: $CURRENT_STEP)"
    return
  fi
  if (( fails > 0 )); then
    echo "RESULT: FAIL ($fails of ${#RESULTS[@]} checks failed)"
  else
    echo "RESULT: PASS (${#RESULTS[@]} of ${#RESULTS[@]} checks)"
  fi
}
trap summary EXIT

# ---------------------------------------------------------------------------
# Toolchain versions
# ---------------------------------------------------------------------------
step "Toolchain"
{
  gcc --version       | head -1
  cmake --version     | head -1
  make --version      | head -1
  python3 --version
  echo "nproc: $JOBS"
} | tee "$LOGS/toolchain.txt"

# ---------------------------------------------------------------------------
# Submodule commit hashes (for the lab notebook)
# ---------------------------------------------------------------------------
step "Submodule hashes"
{
  for d in pqm4 mlkem-native mldsa-native PQClean liboqs; do
    h="$(cd "$ROOT/libs/$d" && git rev-parse HEAD)"
    printf '%-16s %s\n' "libs/$d" "$h"
  done
} | tee "$LOGS/submodule_hashes.txt"

# ---------------------------------------------------------------------------
# Helper: shadow-copy a submodule into build/host/<lib>/src so we can build
# in-tree without touching libs/.
#
# Workaround: Windows git without developer mode stores symlinks as plain
# text files containing the target path. Materialise them inside the shadow
# tree by replacing any small single-line file whose content resolves to an
# existing sibling file. libs/ itself stays untouched.
# ---------------------------------------------------------------------------
resolve_pseudo_symlinks() {
  local dir="$1"
  find "$dir" -type f -size -400c -print0 | while IFS= read -r -d '' f; do
    [[ -s "$f" ]] || continue
    local content
    content="$(cat "$f")"
    [[ "$content" == *$'\n'* ]] && continue
    [[ "$content" =~ ^(\.\.?/)+[A-Za-z0-9_./-]+$ ]] || continue
    local target="$(dirname "$f")/$content"
    if [[ -f "$target" ]]; then
      cp -f "$target" "$f"
    fi
  done
}

shadow() {
  local name="$1"
  local src="$ROOT/libs/$name"
  local dst="$BUILD/$name/src"
  mkdir -p "$dst"
  rsync -a --delete --exclude='.git' "$src/" "$dst/"
  resolve_pseudo_symlinks "$dst"
  echo "$dst"
}

# ---------------------------------------------------------------------------
# mlkem-native
# ---------------------------------------------------------------------------
step "mlkem-native: build + func + kat"
MLKEM_SRC="$(shadow mlkem-native)"
make -C "$MLKEM_SRC" -j"$JOBS" func kat > "$LOGS/mlkem-native_build.log" 2>&1
# run_kat pipes gen_KAT into META.py, which exits 1 on a kat-sha256 mismatch.
check "mlkem-native run_func (512/768/1024)" "$LOGS/mlkem-native_func.log" make -C "$MLKEM_SRC" run_func
check "mlkem-native run_kat  (512/768/1024)" "$LOGS/mlkem-native_kat.log"  make -C "$MLKEM_SRC" run_kat

step "mlkem-native: ML-KEM-768 bench (CYCLES=PERF, fallback NO)"
(
  cd "$MLKEM_SRC"
  if make -j"$JOBS" bench_768 CYCLES=PERF 2>&1 | tee "$LOGS/mlkem-native_bench_build.log" \
     && BENCH_BIN="$(find test/build -type f -name 'bench_mlkem768' | head -1)" \
     && [[ -n "$BENCH_BIN" ]] && "$BENCH_BIN" > "$LOGS/mlkem-native_bench.log" 2>&1; then
    echo "    (used CYCLES=PERF)"
  else
    echo "    PERF failed; retrying with CYCLES=NO + wall time"
    make -j"$JOBS" bench_768 CYCLES=NO 2>&1 | tee -a "$LOGS/mlkem-native_bench_build.log"
    BENCH_BIN="$(find test/build -type f -name 'bench_mlkem768' | head -1)"
    { time "$BENCH_BIN"; } 2>&1 | tee "$LOGS/mlkem-native_bench.log"
  fi
)

# ---------------------------------------------------------------------------
# mldsa-native
# ---------------------------------------------------------------------------
step "mldsa-native: build + func + kat"
MLDSA_SRC="$(shadow mldsa-native)"
make -C "$MLDSA_SRC" -j"$JOBS" func kat > "$LOGS/mldsa-native_build.log" 2>&1
check "mldsa-native run_func (44/65/87)" "$LOGS/mldsa-native_func.log" make -C "$MLDSA_SRC" run_func
check "mldsa-native run_kat  (44/65/87)" "$LOGS/mldsa-native_kat.log"  make -C "$MLDSA_SRC" run_kat

step "mldsa-native: ML-DSA-65 bench (CYCLES=PERF, fallback NO)"
(
  cd "$MLDSA_SRC"
  if make -j"$JOBS" bench_65 CYCLES=PERF 2>&1 | tee "$LOGS/mldsa-native_bench_build.log" \
     && BENCH_BIN="$(find test/build -type f -name 'bench_mldsa65' | head -1)" \
     && [[ -n "$BENCH_BIN" ]] && "$BENCH_BIN" > "$LOGS/mldsa-native_bench.log" 2>&1; then
    echo "    (used CYCLES=PERF)"
  else
    echo "    PERF failed; retrying with CYCLES=NO + wall time"
    make -j"$JOBS" bench_65 CYCLES=NO 2>&1 | tee -a "$LOGS/mldsa-native_bench_build.log"
    BENCH_BIN="$(find test/build -type f -name 'bench_mldsa65' | head -1)"
    { time "$BENCH_BIN"; } 2>&1 | tee "$LOGS/mldsa-native_bench.log"
  fi
)

# ---------------------------------------------------------------------------
# PQClean  (ml-kem-512/768/1024 and ml-dsa-44/65/87, clean; all six since
# 2026-10-25: PQClean is the reference of the on-target KAT, orchestrator/kat_check.py)
# ---------------------------------------------------------------------------
step "PQClean: ml-kem-512/768/1024 + ml-dsa-44/65/87, clean"
PQCLEAN_SRC="$(shadow PQClean)"
for pair in "kem ml-kem-512" "kem ml-kem-768" "kem ml-kem-1024" "sign ml-dsa-44" "sign ml-dsa-65" "sign ml-dsa-87"; do
  TYPE="${pair% *}"
  SCHEME="${pair#* }"
  META="$PQCLEAN_SRC/crypto_$TYPE/$SCHEME/META.yml"
  make -C "$PQCLEAN_SRC/test" -j"$JOBS" TYPE="$TYPE" SCHEME="$SCHEME" IMPLEMENTATION=clean \
       functest nistkat testvectors > "$LOGS/pqclean_${SCHEME}_build.log" 2>&1
  BIN="$PQCLEAN_SRC/bin"
  check        "PQClean $SCHEME/clean functest" "$LOGS/pqclean_${SCHEME}_functest.log" \
               "$BIN/functest_${SCHEME}_clean"
  check_sha256 "PQClean $SCHEME/clean nistkat"  "$LOGS/pqclean_${SCHEME}_nistkat.log" \
               "$(meta_field "$META" nistkat-sha256)" "$BIN/nistkat_${SCHEME}_clean"
  # Only some schemes publish a testvectors-sha256 in META.yml.
  TV_SHA="$(meta_field "$META" testvectors-sha256)"
  if [[ -n "$TV_SHA" ]]; then
    check_sha256 "PQClean $SCHEME/clean testvectors" "$LOGS/pqclean_${SCHEME}_testvectors.log" \
                 "$TV_SHA" "$BIN/testvectors_${SCHEME}_clean"
  fi
done

# ---------------------------------------------------------------------------
# liboqs  (minimal build: ML-KEM-768, ML-DSA-65, SLH-DSA-SHA2-128s)
# ---------------------------------------------------------------------------
step "liboqs: configure + build (minimal)"
LIBOQS_SRC="$ROOT/libs/liboqs"
LIBOQS_BUILD="$BUILD/liboqs/build"
cmake -S "$LIBOQS_SRC" -B "$LIBOQS_BUILD" \
      -DOQS_MINIMAL_BUILD="KEM_ml_kem_768;SIG_ml_dsa_65;SIG_slh_dsa_pure_sha2_128s" \
      -DOQS_BUILD_ONLY_LIB=OFF \
      -DOQS_USE_OPENSSL=ON \
      -DBUILD_SHARED_LIBS=OFF \
      -DCMAKE_BUILD_TYPE=Release \
      2>&1 | tee "$LOGS/liboqs_cmake.log"
cmake --build "$LIBOQS_BUILD" -j"$JOBS" \
      --target kat_kem kat_sig test_sig speed_kem speed_sig \
      > "$LOGS/liboqs_build.log" 2>&1

# kat_kem / kat_sig only print the KAT transcript; as in upstream
# tests/test_kat.py, the check is SHA-256(stdout) == kats.json "single".
# kat_sig has no SLH-DSA case at the pinned commit (upstream test_kat.py
# skips SLH-DSA too), so SLH-DSA gets the functional test_sig instead.
step "liboqs: KATs (ML-KEM-768, ML-DSA-65) + test_sig (SLH-DSA-SHA2-128s)"
KATS="$LIBOQS_SRC/tests/KATs"
check_sha256 "liboqs kat_kem ML-KEM-768"           "$LOGS/liboqs_kat_mlkem768.log" \
             "$(kats_single "$KATS/kem/kats.json" ML-KEM-768)" "$LIBOQS_BUILD/tests/kat_kem" ML-KEM-768
check_sha256 "liboqs kat_sig ML-DSA-65"            "$LOGS/liboqs_kat_mldsa65.log" \
             "$(kats_single "$KATS/sig/kats.json" ML-DSA-65)"  "$LIBOQS_BUILD/tests/kat_sig" ML-DSA-65
check        "liboqs test_sig SLH_DSA_PURE_SHA2_128S" "$LOGS/liboqs_test_sig_slhdsa128s.log" \
             "$LIBOQS_BUILD/tests/test_sig" SLH_DSA_PURE_SHA2_128S

step "liboqs: speed_kem + speed_sig (~3s each, positional alg)"
"$LIBOQS_BUILD/tests/speed_kem"  --duration 3 ML-KEM-768              2>&1 | tee "$LOGS/liboqs_speed_kem.log"
"$LIBOQS_BUILD/tests/speed_sig"  --duration 3 ML-DSA-65               2>&1 | tee "$LOGS/liboqs_speed_sig_mldsa.log"
"$LIBOQS_BUILD/tests/speed_sig"  --duration 3 SLH_DSA_PURE_SHA2_128S  2>&1 | tee "$LOGS/liboqs_speed_sig_slhdsa.log" || true

# ---------------------------------------------------------------------------
# pqm4 — host-build-skip (Cortex-M4 only); just confirm platform files exist.
# ---------------------------------------------------------------------------
step "pqm4: confirm nucleo-l4r5zi platform files"
check "pqm4 nucleo-l4r5zi platform files" "$LOGS/pqm4_platform.txt" \
      test -f "$ROOT/libs/pqm4/mk/nucleo-l4r5zi.mk" -a -f "$ROOT/libs/pqm4/ldscripts/nucleo-l4r5zi.ld"

# ---------------------------------------------------------------------------
# Verify no file inside libs/ changed. (We check mtimes, not git status, so
# the CRLF/LF normalisation delta between the Windows-side index and WSL git
# does not produce false positives.)
# ---------------------------------------------------------------------------
step "libs/ cleanliness check (mtimes)"
# Any file inside libs/ touched more recently than build/host/logs/toolchain.txt
# (the first file we wrote) would indicate a leak.
changed="$(cd "$ROOT" && find libs -type f -newer "$LOGS/toolchain.txt" | head -5)"
printf '%s\n' "${changed:-clean}" > "$LOGS/libs_dirty.txt"
if [[ -z "$changed" ]]; then
  record "libs/ untouched (mtime check)" PASS
else
  record "libs/ untouched (mtime check)" FAIL
  printf '    %s\n' $changed
fi

echo
echo "All logs: $LOGS"

SUMMARY_DONE=1
for r in "${RESULTS[@]}"; do
  [[ "${r#*|}" == PASS ]] || exit 1
done
exit 0
