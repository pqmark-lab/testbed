#!/usr/bin/env bash
# scripts/e1_harness.sh
#
# E1 harness runs on an STM32 Nucleo (ST-LINK attached to WSL), or on the Raspberry Pi Pico 2 (Debug Probe and
# FTDI #2 attached to WSL; BOARD pico2: a Cortex-M33 core, pico2_rv: a Hazard3 core). Raw output
# goes to data/raw/e1/<board>/... with a manifest.json and the flashed ELF;
# nothing there is edited afterwards.
#
#   bash scripts/e1_harness.sh clockcheck <board>
#        measure the core clock (CLOCK=...) against the host clock
#        -> data/raw/e1/<board>/clockcheck/<stamp>_<clock>_fw<fw>/
#   bash scripts/e1_harness.sh run <board> <lib> [pqclean|pqm4]
#        build, flash and capture one run of LIB=<lib> (FIPS202 variant for
#        LIB=pqclean, default pqclean)
#        -> data/raw/e1/<board>/<lib>/<lib commit>/<stamp>_harness_<impl>[_<algs>]_fw<fw>/
#        If the image does not fit the board (link-time RAM check, or the linker's
#        FLASH region overflowing) or an operation's stack exceeds the painted
#        region, the manifest records the algorithm under "unsupported" with the reason.
#   bash scripts/e1_harness.sh kat <board> <lib> [pqclean|pqm4]
#        known-answer self-test image (KAT=1), checked by orchestrator/kat_check.py
#        -> data/raw/e1/<board>/<lib>/<lib commit>/<stamp>_kat_<impl>[_<algs>]_fw<fw>/
#   LIB=wolfcrypt: the fourth argument is asm|generic (the E2 client's CRYPTO=; impl wolfcrypt_<it>);
#        <lib commit> is libs/wolfssl's. A set whose heap does not fit beside the stack reserve (the
#        adapter's bounded _sbrk; wolfCrypt returns MEMORY_E, -125) is recorded under "unsupported".
#   LIB=libcrux: the fourth argument is o3|os (impl libcrux, or libcrux_os: the library objects at -Os,
#        Makefile LCX_OPT=Os); ALGS one family (ML-KEM-768/1024, or ML-DSA-65: the sets the release
#        ships as C).
#
#        With ENERGY=1 the PPK2 powers the MCU and measures it
#        (orchestrator/energy.py): the image idles IDLE_MS (8000) after its
#        header, and the run directory also gets energy.csv (schema v3, the
#        rows with energy_mj), energy_segments.csv and ppk2.json; idle_ma goes
#        into the manifest. Run directory suffix _energy.
#
# Whenever a PPK2 is attached, it supplies the MCU (docs/wiring_l552zeq.md):
# outside energy.py, `orchestrator.energy hold` keeps its VOUT on, since the
# PPK2 switches it off when its port closes.
#
# Pico 2 (2026-11-05): flashed through the Raspberry Pi Debug Probe with Raspberry Pi's OpenOCD (registry toolchains
# openocd_rpi; $OPENOCD and $OPENOCD_SCRIPTS are set here), PROBE_SERIAL and FTDI_SERIAL from the registry's pico2
# entry; its only link is the FTDI (UART=ftdi), so the clock check reads it too, and refuses to run unless the FTDI's
# latency_timer is 1 ms (at the default 16 ms the line jitter exceeds clockcheck's 4 ms limit, derived on the ST-LINK
# VCP; docs/pico2_bringup.md check 0). No PPK2 (ENERGY=1 refused until the 3V3 injection, D5, is wired).
#
# Boards: l4r5zi, l552zeq, l552zeq_b (the second L552, built as l552zeq), pico2, pico2_rv. Environment: CLOCK (ref|nominal, default ref),
# ITERATIONS (default 1000), SEED (1), MSG_BYTES (59, pqm4's MLEN),
# TIMEOUT (s, 7200), ALGS (Makefile ALGS, e.g. "ML-DSA-87"; default the
# Makefile's ML-KEM-768 ML-DSA-65), STLINK_SERIAL (pick one ST-LINK when several are
# attached; also selects its /dev/serial/by-id port), UART (vcp|ftdi; default ftdi on
# l552zeq, vcp on l4r5zi:
# vcp reads the ST-LINK VCP, ftdi the FTDI Friend's port, FTDI_SERIAL picks one;
# run suffix _ftdi), TTY (override), ENERGY (0|1), IDLE_MS, PPK2_PORT (default:
# the PPK2's first interface under /dev/serial/by-id),
# CLOCKCHECK (clockcheck.json recorded in the manifest; default: the newest
# accepted one for this board, clock and fw), OUT_DIR (run mode: the run directory,
# instead of the stamped name; must not exist or be empty), CAMPAIGN_JSON
# (orchestrator/run.py: campaign, run_id, ... recorded in the manifest).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv/bin/python"
export PATH="/opt/arm-gnu-toolchain-13.3.rel1/bin:$PATH"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TIMEOUT="${TIMEOUT:-7200}"
CLOCK="${CLOCK:-ref}"
STLINK_SERIAL="${STLINK_SERIAL:-}"
# L552 cycle and energy runs use the UART=ftdi image (fixed code layout; since
# 2026-10-19, LAB_NOTEBOOK). Bring-up can still ask for UART=vcp.
DEFAULT_UART=vcp; [[ "${2:-}" == l552zeq || "${2:-}" == pico2 || "${2:-}" == pico2_rv ]] && DEFAULT_UART=ftdi
UART="${UART:-$DEFAULT_UART}"
ENERGY="${ENERGY:-0}"

usage() { awk 'NR > 1 && !/^#/ {exit} NR > 1' "$0" | sed 's/^# \{0,1\}//'; exit 2; }  # the whole header comment

MODE="${1:-}"; BOARD="${2:-}"
case "$BOARD" in
l4r5zi)
  TARGET_CFG=target/stm32l4x.cfg
  CPU="-mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16"
  declare -A HZ=([ref]=20000000)
  declare -A CLOCK_NOTE=([ref]="HSI16 -> PLL M=1 N=10 R=/8, range 1, 0 WS, I/D-cache + prefetch (pqm4 CLOCK_BENCHMARK)")
  ;;
l552zeq|l552zeq_b)
  TARGET_CFG=target/stm32l5x.cfg
  CPU="-mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16"
  declare -A HZ=([ref]=20000000 [nominal]=110000000 [hsi16]=16000000)
  declare -A CLOCK_NOTE=([ref]="HSI16 -> PLL M=1 N=10 R=/8, range 1, 0 WS, ICACHE on (same SYSCLK and WS as the L4R5ZI)"
                         [nominal]="HSI16 -> PLL M=4 N=55 R=/2, range 0, 5 WS, ICACHE on"
                         [hsi16]="HSI16 direct, PLL off, range 1, 0 WS, ICACHE on (idle-floor check)")
  ;;
pico2|pico2_rv)
  TARGET_CFG=target/rp2350.cfg
  CPU="-mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16"
  if [[ "$BOARD" == pico2_rv ]]; then
    TARGET_CFG=target/rp2350-riscv.cfg
    CPU="-march=rv32imac_zicsr_zifencei_zba_zbb_zbs_zbkb -mabi=ilp32"
  fi
  declare -A HZ=([ref]=20000000 [nominal]=150000000)
  declare -A CLOCK_NOTE=([ref]="XOSC 12 MHz -> PLL_SYS VCO 1200 MHz (FBDIV 100), POSTDIV 6 x 5 = 40 MHz, clk_sys /2 = 20 MHz; code in SRAM (pico2.ld), clk_peri = clk_sys"
                         [nominal]="XOSC 12 MHz -> PLL_SYS VCO 1500 MHz (FBDIV 125), POSTDIV 5 x 2 = 150 MHz (the board's default); code in SRAM (pico2.ld), clk_peri = clk_sys")
  ;;
*) usage ;;
esac
IFACE_CFG=interface/stlink.cfg
PICO=0
# BUILD_BOARD: the firmware the image is built for. A second unit of a board (registry unit_of; l552zeq_b, 2026-11-06)
# runs the identical image as the first: built and named as l552zeq; its run directories, manifests and clock checks
# are its own (data/raw/e1/l552zeq_b/), and e1_summary labels its rows from the manifest.
BUILD_BOARD="$BOARD"
if [[ "$BOARD" == l552zeq_b ]]; then
  BUILD_BOARD=l552zeq
  [[ "$ENERGY" == 1 ]] && { echo "e1: ENERGY=1 on l552zeq_b: no PPK2 on it (registry energy_capable: false)" >&2; exit 2; }
fi
# Several ST-LINKs attached (the two L552s and the L4R5, 2026-11-06): the runner refuses to guess which one.
if [[ "$BOARD" != pico2 && "$BOARD" != pico2_rv && -z "$STLINK_SERIAL" ]] && \
   [[ "$( { ls /dev/serial/by-id/*STLink* 2>/dev/null || true; } | wc -l)" -gt 1 ]]; then
  echo "e1: several ST-LINKs attached; set STLINK_SERIAL (orchestrator/run.py does it from the registry)" >&2; exit 2
fi
if [[ "$BOARD" == pico2 || "$BOARD" == pico2_rv ]]; then
  PICO=1
  IFACE_CFG=interface/cmsis-dap.cfg
  read -r REG_PROBE REG_FTDI REG_OCD REG_DATA_PORT < <("$PY" -c "
import os
from orchestrator import registry
r = registry.load(); u = r.boards['pico2']['usb']
print(u['probe']['serial'], u['ftdi']['serial'], os.path.expanduser(r.toolchains['openocd_rpi']['path']),
      r.boards['pico2'].get('data_port', 'ftdi'))")
  PROBE_SERIAL="${PROBE_SERIAL:-$REG_PROBE}"; FTDI_SERIAL="${FTDI_SERIAL:-$REG_FTDI}"
  # The host side of the data link (registry pico2 data_port): ftdi =
  # FTDI #2 on GP0/GP1; probe = the Debug Probe's UART port U on the same pins. The image is the same (UART0).
  DATA_PORT="${DATA_PORT:-$REG_DATA_PORT}"
  export OPENOCD="${OPENOCD:-$REG_OCD/openocd}" OPENOCD_SCRIPTS="${OPENOCD_SCRIPTS:-$REG_OCD/scripts}"
  [[ -x "$OPENOCD" ]] || { echo "e1: $OPENOCD missing (registry toolchains openocd_rpi; README Toolchains)" >&2; exit 1; }
  [[ "$UART" == ftdi ]] || { echo "e1: $BOARD has only the FTDI link (UART=ftdi)" >&2; exit 2; }
fi
[[ -n "${HZ[$CLOCK]:-}" ]] || { echo "e1: CLOCK=$CLOCK not supported on $BOARD" >&2; exit 2; }

VCP_TTY=/dev/ttyACM0
if [[ -n "$STLINK_SERIAL" ]]; then
  VCP_TTY="$(ls /dev/serial/by-id/*"$STLINK_SERIAL"* 2>/dev/null | head -1)"
else
  VCP_TTY="$(ls /dev/serial/by-id/*STLink* 2>/dev/null | head -1)"; VCP_TTY="${VCP_TTY:-/dev/ttyACM0}"
fi
if [[ "$UART" == ftdi && ( "$MODE" != clockcheck || "$PICO" == 1 ) ]]; then
  # The data link: prefer the FTDI Friend's port. The clock check reads the VCP only, so it runs with the FTDI
  # elsewhere (on a remote ground, docs/ground_station.md); `|| true`: under pipefail an ls with no match (exit 2)
  # would end the script silently.
  if [[ "$PICO" == 1 && "${DATA_PORT:-ftdi}" == probe ]]; then  # the Debug Probe's UART (port U), interface 1
    TTY="${TTY:-$( { ls /dev/serial/by-id/usb-Raspberry_Pi_Debug_Probe*"${PROBE_SERIAL}"*-if01 2>/dev/null || true; } | head -1)}"
    [[ -n "$TTY" ]] || { echo "e1: data_port probe but no Debug Probe UART port under /dev/serial/by-id" >&2; exit 1; }
  else
    TTY="${TTY:-$( { ls /dev/serial/by-id/usb-FTDI_*"${FTDI_SERIAL:-}"* 2>/dev/null || true; } | head -1)}"
    [[ -n "$TTY" ]] || { echo "e1: UART=ftdi but no FTDI port under /dev/serial/by-id" >&2; exit 1; }
  fi
else
  TTY="${TTY:-$VCP_TTY}"
fi
PPK2_PORT="${PPK2_PORT:-$(ls /dev/serial/by-id/*PPK2*-if01 2>/dev/null | head -1)}"
# The PPK2 supplies the board whose registry entry says powered_by: ppk2 (the Pico 2 since D5, 2026-11-06; L552 #1 before):
# for any other board it is neither held on nor used, since its VOUT feeds another board.
POWERED_BY="$("$PY" -c "from orchestrator import registry; print(registry.load().boards['$BOARD'].get('powered_by', ''))")"
[[ "$POWERED_BY" == ppk2 ]] || PPK2_PORT=""
[[ "$ENERGY" == 1 && -z "$PPK2_PORT" ]] && { echo "e1: ENERGY=1 needs the PPK2 attached and powering $BOARD (registry powered_by: ppk2)" >&2; exit 1; }
HOLD_PID=""
# Every option of firmware/harness/options.tsv that reaches make from the environment goes on the command line too, so
# the manifest's recorded command names every make argument that reached the build (the decision of 2026-11-30
# item 6; a review: the RP2350 options of 2026-11-24/25 came through the environment and no manifest shows them).
# Exported variables only (a variable this script sets but does not export never reached make); the value is the
# environment's, so the image is the same.
add_env_options() {
  local n a have
  for n in $(awk -F'\t' '!/^#/ && NF == 4 {print $1}' "$ROOT/firmware/harness/options.tsv"); do
    printenv "$n" >/dev/null || continue
    have=0; for a in "${MAKEARGS[@]}"; do [[ "$a" == "$n="* ]] && have=1; done
    [[ $have == 1 ]] || MAKEARGS+=("$n=$(printenv "$n")")
  done
}
hold_on() {  # keep the PPK2's VOUT on (the MCU's supply) while OpenOCD or a capture needs it
  [[ -z "$PPK2_PORT" || -n "$HOLD_PID" ]] && return 0
  "$PY" -m orchestrator.energy hold --ppk2 "$PPK2_PORT" >/dev/null & HOLD_PID=$!
  sleep 1.5
}
hold_off() { [[ -n "$HOLD_PID" ]] && { kill "$HOLD_PID" 2>/dev/null; wait "$HOLD_PID" 2>/dev/null || true; HOLD_PID=""; }; return 0; }
trap hold_off EXIT
OCD=(--cfg "$IFACE_CFG" --cfg "$TARGET_CFG")
SER=(); [[ -n "$STLINK_SERIAL" ]] && SER=(--adapter-serial "$STLINK_SERIAL")
[[ "$PICO" == 1 ]] && SER=(--adapter-serial "$PROBE_SERIAL")
MAKE_COMMON=(BOARD="$BUILD_BOARD" CLOCK="$CLOCK")
# STACK_REGION (stage 15): the harness Makefile's stack placement (l552zeq sram1, the default, or top);
# the manifest records where the image's stack reserve lies (stack_region) either way.
[[ -n "${STACK_REGION:-}" ]] && MAKE_COMMON+=(STACK_REGION="$STACK_REGION")
# CODE_REGION (Pico 2, 2026-11-05): where code, data, .bss and the heap go (sram0_3, the default, or sram4_7).
[[ -n "${CODE_REGION:-}" ]] && MAKE_COMMON+=(CODE_REGION="$CODE_REGION")

# Derived data and ledgers (data/processed, data/*.csv ledgers) do not change the code fw names.
if [[ -n "$(git status --porcelain --untracked-files=no -- . ':(exclude)data/processed' ':(exclude)data/run_validity.csv' ':(exclude)data/archive_index.csv')" ]]; then
  echo "e1: working tree has uncommitted changes; commit first so fw identifies the code" >&2
  exit 1
fi
FW="$(git rev-parse --short=12 HEAD)"

VEND=(); VEND_MAKE=(); VENDOR_FLAGS_NOTE=""
# LIB=wolfcrypt: $1 asm|generic, the E2 client's CRYPTO= (registry wolfcrypt.impls.<impl>.crypto).
wc_setup() {
  [[ "$1" == asm || "$1" == generic ]] || { echo "e1: LIB=wolfcrypt takes asm|generic, not $1" >&2; exit 2; }
  LIBPATH=libs/wolfssl; IMPL="wolfcrypt_$1"; KECCAK_KEY="$IMPL"; VEND_MAKE=(CRYPTO="$1")
}
# LIB=libcrux: $1 o3|os (registry libcrux.impls.<impl>.lcx_opt).
lcx_setup() {
  [[ "$1" == o3 || "$1" == os ]] || { echo "e1: LIB=libcrux takes o3|os, not $1" >&2; exit 2; }
  LIBPATH=libs/libcrux; IMPL=libcrux; [[ "$1" == os ]] && IMPL=libcrux_os
  KECCAK_KEY="$IMPL"; VEND_MAKE=(LCX_OPT="${1^}")
}

case "$MODE" in
clockcheck)
  make -s -C firmware/harness "${MAKE_COMMON[@]}" LIB=pqclean CLOCK_CHECK=1 >/dev/null 2>&1
  # the Makefile's own path: it carries the stack-placement suffix (-stk<region>, stage 15) the old literal lacked
  ELF="$(make -s -C firmware/harness "${MAKE_COMMON[@]}" LIB=pqclean CLOCK_CHECK=1 elf-path)"; ELF="${ELF#"$ROOT"/}"
  [[ -f "$ELF" ]] || { echo "e1: the clock-check image did not build ($ELF); run: make -C firmware/harness ${MAKE_COMMON[*]} LIB=pqclean CLOCK_CHECK=1" >&2; exit 1; }
  CC_TTY="$VCP_TTY"
  if [[ "$PICO" == 1 ]]; then
    # The Pico's clock check reads the FTDI: only at latency_timer 1 ms (docs/pico2_bringup.md check 0).
    CC_TTY="$TTY"
    # the probe's UART is a CDC ACM port, like the ST-LINK VCPs: no latency_timer (the clock check's 4 ms limit was
    # derived on a CDC VCP)
    [[ "${DATA_PORT:-ftdi}" == probe ]] || {
    LT="$(cat "/sys/bus/usb-serial/devices/$(basename "$(readlink -f "$TTY")")/latency_timer" 2>/dev/null || echo "?")"
    [[ "$LT" == 1 ]] || { echo "e1: $TTY latency_timer is $LT ms, the Pico's clock check needs 1 ms: echo 1 | sudo tee /sys/bus/usb-serial/devices/$(basename "$(readlink -f "$TTY")")/latency_timer" >&2; exit 1; }
    }
  fi
  OUT="data/raw/e1/$BOARD/clockcheck/${STAMP}_${CLOCK}_fw${FW}"
  mkdir -p "$OUT"
  cp "$ELF" "$OUT/"
  hold_on
  # Exit 5: every attempt's fit was rejected; the result is clockcheck_rejected.json
  # (which no run picks up), still archived with its manifest, and the check fails.
  CC_RC=0
  "$PY" -m orchestrator.clockcheck "${OCD[@]}" "${SER[@]}" --tty "$CC_TTY" --image "$ELF" \
      --nominal-hz "${HZ[$CLOCK]}" --out-dir "$OUT" || CC_RC=$?
  [[ "$CC_RC" == 0 || "$CC_RC" == 5 ]] || exit "$CC_RC"
  CC_JSON="$OUT/clockcheck.json"; [[ "$CC_RC" == 5 ]] && CC_JSON="$OUT/clockcheck_rejected.json"
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz "${HZ[$CLOCK]}" \
      --clock-note "${CLOCK_NOTE[$CLOCK]}" --clock-check "$CC_JSON" --image "$ELF" "${SER[@]}" \
      --command "make -C firmware/harness ${MAKE_COMMON[*]} LIB=pqclean CLOCK_CHECK=1" \
      --command "python -m orchestrator.clockcheck --cfg $IFACE_CFG --cfg $TARGET_CFG --image $ELF --nominal-hz ${HZ[$CLOCK]}" \
      --note "clock check: #clk,k every ${HZ[$CLOCK]} cycles, host-timestamped on arrival, fit over k = 1..10; fits with residual above the limit rejected and retried; read on $CC_TTY$([[ $PICO == 1 ]] && { [[ "${DATA_PORT:-ftdi}" == probe ]] && echo " (the Debug Probe's UART, a CDC ACM port)" || echo " (FTDI, latency_timer ${LT:-?} ms)"; })"
  echo "e1: $OUT"
  [[ "$CC_RC" == 0 ]] || { echo "e1: clock check REJECTED (every attempt over the residual limit): $CC_JSON" >&2; exit 5; }
  ;;
run)
  LIB="${3:?lib}"; FIPS202="${4:-pqclean}"
  ITERATIONS="${ITERATIONS:-1000}" SEED="${SEED:-1}" MSG_BYTES="${MSG_BYTES:-59}"
  case "$LIB" in
  pqclean)      LIBPATH=libs/PQClean;      IMPL=pqclean_c; [[ "$FIPS202" == pqm4 ]] && IMPL=pqclean_m4keccak ;;
  mlkem_native) LIBPATH=libs/mlkem-native; IMPL=c ;;
  mldsa_native) LIBPATH=libs/mldsa-native; IMPL=c ;;
  wolfcrypt)    wc_setup "${4:-asm}" ;;
  libcrux)      lcx_setup "${4:-o3}" ;;
  *) usage ;;
  esac
  if [[ "$LIB" != wolfcrypt && "$LIB" != libcrux ]]; then
    KECCAK_KEY="$IMPL"; [[ "$LIB" != pqclean ]] && KECCAK_KEY="${LIB}_$IMPL"
  fi
  if [[ -z "${CLOCKCHECK:-}" ]]; then
    CLOCKCHECK="$(ls data/raw/e1/"$BOARD"/clockcheck/*_"${CLOCK}"_fw"$FW"/clockcheck.json 2>/dev/null | tail -1)"
  fi
  [[ -f "$CLOCKCHECK" ]] || { echo "e1: no clock check for $BOARD CLOCK=$CLOCK fw $FW; run: $0 clockcheck $BOARD" >&2; exit 1; }
  MAKEARGS=("${MAKE_COMMON[@]}" LIB="$LIB" ITERATIONS="$ITERATIONS" SEED="$SEED" MSG_BYTES="$MSG_BYTES" UART="$UART"
            "${VEND_MAKE[@]}")
  [[ "$ENERGY" == 1 ]] && MAKEARGS+=(IDLE_MS="${IDLE_MS:-8000}")
  [[ "$LIB" == pqclean ]] && MAKEARGS+=(FIPS202="$FIPS202")
  ALGTAG=""
  if [[ -n "${ALGS:-}" ]]; then
    MAKEARGS+=(ALGS="$ALGS")
    ALGTAG="_$(echo "$ALGS" | tr A-Z a-z | tr ' ' +)"
  fi
  add_env_options
  ELF="$(make -s -C firmware/harness "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
  BDIR="$(dirname "$ELF")"
  [[ -n "$LIBPATH" ]] && LIBC="$(git -C "$LIBPATH" rev-parse --short=12 HEAD)"
  SUFFIX=""; [[ "$CLOCK" != ref ]] && SUFFIX="_$CLOCK"
  [[ "$UART" != vcp ]] && SUFFIX="${SUFFIX}_$UART"
  [[ "$ENERGY" == 1 ]] && SUFFIX="${SUFFIX}_energy"
  OUT="${OUT_DIR:-data/raw/e1/$BOARD/$LIB/$LIBC/${STAMP}_harness_${IMPL}${ALGTAG}${SUFFIX}_fw${FW}}"
  # (segment.json: written by orchestrator/run.py before it calls this script)
  [[ -z "$(ls -A "$OUT" 2>/dev/null | grep -vx segment.json)" ]] || { echo "e1: $OUT exists and is not empty; never overwrite raw data" >&2; exit 2; }
  CAMP=(); [[ -n "${CAMPAIGN_JSON:-}" ]] && CAMP=(--campaign-json "$CAMPAIGN_JSON")
  LIBS=(--lib "$LIB=$LIBPATH")
  [[ "$FIPS202" == pqm4 ]] && LIBS+=(--lib pqm4=libs/pqm4)
  BUILD_LOG="$(mktemp)"
  if ! make -s -C firmware/harness "${MAKEARGS[@]}" >"$BUILD_LOG" 2>&1; then
    FIT="$(grep -m1 -oE "not enough RAM.*|region .FLASH. overflowed by [0-9]+ bytes" "$BUILD_LOG" || true)"
    if [[ -n "$FIT" ]]; then
      # Does not fit this board: record it, shrink nothing, flash nothing.
      mkdir -p "$OUT"
      UNS=(); for a in ${ALGS:-ML-KEM-768 ML-DSA-65}; do UNS+=(--unsupported "$a=link: $FIT"); done
      NOTE="build failed the link-time RAM check; not run"
      [[ "$FIT" == region* ]] && NOTE="image larger than the board's flash (linker: $FIT); not run"
      "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz "${HZ[$CLOCK]}" \
          --clock-note "${CLOCK_NOTE[$CLOCK]}" "${LIBS[@]}" "${SER[@]}" --algs "${ALGS:-}" "${UNS[@]}" \
          --command "make -C firmware/harness ${MAKEARGS[*]}" --note "$NOTE"
      echo "e1: $OUT (unsupported: does not fit)"; rm -f "$BUILD_LOG"; exit 0
    fi
    cat "$BUILD_LOG" >&2; rm -f "$BUILD_LOG"; exit 1
  fi
  grep -v -E "warning: _|note: the message|in function \`_" "$BUILD_LOG" || true
  rm -f "$BUILD_LOG"
  mkdir -p "$OUT"
  cp "$ELF" "$BDIR/harness_$BUILD_BOARD.map" "$OUT/"
  RC=0; ENERGY_ARGS=(); CAPTURE_CMD="python -m orchestrator.capture --cfg $IFACE_CFG --cfg $TARGET_CFG --image $ELF --tty $TTY --baud 115200 --after '#end,' --until '\\n'"
  if [[ "$ENERGY" == 1 ]]; then
    CLK_HZ="$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['measured_hz'])" "$CLOCKCHECK")"
    "$PY" -m orchestrator.energy --ppk2 "$PPK2_PORT" --vdd-mv 3300 "${OCD[@]}" --adapter-serial "$STLINK_SERIAL" \
        --image "$ELF" --tty "$TTY" --baud 115200 --after '#end,' --until $'\n' --timeout "$TIMEOUT" \
        --clock-hz "$CLK_HZ" --out-dir "$OUT" || RC=$?
    CAPTURE_CMD="python -m orchestrator.energy --ppk2 $PPK2_PORT --vdd-mv 3300 --cfg interface/stlink.cfg --cfg $TARGET_CFG --image $ELF --tty $TTY --baud 115200 --after '#end,' --until '\\n' --clock-hz $CLK_HZ"
    ENERGY_ARGS=(--energy "$OUT/ppk2.json")
    # ppk2_raw.bin is git-ignored: archive it now so the manifest names the archive.
    if read -r ARCH_SHA ARCH_LOCS < <(bash scripts/archive_raw.sh "$OUT" | tail -1); then
      ENERGY_ARGS+=(--archive-sha256 "$ARCH_SHA")
      IFS=';' read -r -a ARCH_L <<<"$ARCH_LOCS"; for l in "${ARCH_L[@]}"; do ENERGY_ARGS+=(--archive-location "$l"); done
    fi
    # Energy figures (overview + iteration 10) into data/processed/e1/figures/ (SVG committed, PNG ignored).
    if [[ $RC -eq 0 ]]; then
      "$PY" -m orchestrator.energy_plot --run "$OUT" || echo "e1: energy_plot failed (the run itself is complete)" >&2
    fi
    hold_on  # the manifest probes the board through OpenOCD
  else
    hold_on
    "$PY" -m orchestrator.capture "${OCD[@]}" "${SER[@]}" --tty "$TTY" \
        --image "$ELF" --baud 115200 --after '#end,' --until $'\n' --timeout "$TIMEOUT" \
        --out "$OUT/serial.csv" --flash-log "$OUT/openocd.log" || RC=$?
  fi
  # An operation deeper than the painted stack is not measurable here.
  UNS=(); for a in $(awk -F, '$22=="stack_saturated"{print $7}' "$OUT/serial.csv" 2>/dev/null | sort -u); do
    UNS+=(--unsupported "$a=stack exceeds the painted region ($(make -s -C firmware/harness "${MAKEARGS[@]}" -p 2>/dev/null | sed -n "s/^BOARD_${BUILD_BOARD}_STACK := \([0-9]*\)u*$/\1/p") B)"); done
  # wolfcrypt: an operation whose heap does not fit below the stack reserve fails with MEMORY_E (-125).
  if [[ "$LIB" == wolfcrypt ]]; then
    for a in $(awk -F, '$22=="fail" && $21=="-125"{print $7}' "$OUT/serial.csv" 2>/dev/null | sort -u); do
      UNS+=(--unsupported "$a=heap: wolfCrypt MEMORY_E, the heap does not fit beside the board's stack reserve (linker _min_stack)"); done
  fi
  # ML-DSA signing attempts by host replay, each iteration checked against the
  # board's signature digest (orchestrator/e1_attempts.py); before the manifest,
  # so attempts.csv / attempts.json are hashed in it.
  ATT_NOTE=()
  if grep -qE '^[0-9]+,([^,]*,){5}ML-DSA-[0-9]+,[0-9]+,sign,' "$OUT/serial.csv" 2>/dev/null; then
    ATT_RC=0; "$PY" -m orchestrator.e1_attempts --run-dir "$OUT" || ATT_RC=$?
    ATT_NOTE=(--note "e1_attempts exit $ATT_RC: attempts.csv/attempts.json, ML-DSA signing attempts by host replay, signature digest checked per iteration")
  fi
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz "${HZ[$CLOCK]}" \
      --clock-note "${CLOCK_NOTE[$CLOCK]}" --clock-check "$CLOCKCHECK" --impl "$KECCAK_KEY" \
      --image "$ELF" "${LIBS[@]}" "${SER[@]}" \
      --flags "-O3 $CPU -ffreestanding -fno-common -ffunction-sections -fdata-sections; libs -std=gnu99; link nosys.specs (full newlib)$VENDOR_FLAGS_NOTE" \
      --command "make -C firmware/harness ${MAKEARGS[*]}" \
      --command "$CAPTURE_CMD" "${ENERGY_ARGS[@]}" \
      --seed "$SEED" --iterations "$ITERATIONS" --algs "${ALGS:-}" "${UNS[@]}" "${CAMP[@]}" \
      --note "harness LIB=$LIB impl=$IMPL CLOCK=$CLOCK ALGS=${ALGS:-default} UART=$UART; serial: $(if [[ $PICO == 1 ]]; then echo "UART0 GP0/GP1 via FTDI Friend #2"; elif [[ $UART == ftdi ]]; then echo "USART2 PD5/PD6 via FTDI Friend"; else echo "LPUART1 via ST-LINK VCP"; fi) ($TTY), 115200 8N1, text mode" \
      --note "capture exit status $RC$([[ $RC -ne 0 ]] && echo ': FAILED or partial')" "${ATT_NOTE[@]}"
  echo "e1: $OUT"
  exit "$RC"
  ;;
kat)
  # Known-answer self-test (firmware/harness/kat.c, docs/ONBOARDING.md): not a
  # measurement. KAT_VECTORS (10) seeds from SEED, MSG_BYTES (59); the board's
  # digests are compared with the host reference by orchestrator/kat_check.py.
  LIB="${3:?lib}"; FIPS202="${4:-pqclean}"
  SEED="${SEED:-1}" MSG_BYTES="${MSG_BYTES:-59}" KAT_VECTORS="${KAT_VECTORS:-10}"
  case "$LIB" in
  pqclean)      LIBPATH=libs/PQClean;      IMPL=pqclean_c; [[ "$FIPS202" == pqm4 ]] && IMPL=pqclean_m4keccak ;;
  mlkem_native) LIBPATH=libs/mlkem-native; IMPL=c ;;
  mldsa_native) LIBPATH=libs/mldsa-native; IMPL=c ;;
  wolfcrypt)    wc_setup "${4:-asm}" ;;
  libcrux)      lcx_setup "${4:-o3}" ;;
  *) usage ;;
  esac
  if [[ "$LIB" != wolfcrypt && "$LIB" != libcrux ]]; then
    KECCAK_KEY="$IMPL"; [[ "$LIB" != pqclean ]] && KECCAK_KEY="${LIB}_$IMPL"
  fi
  MAKEARGS=("${MAKE_COMMON[@]}" LIB="$LIB" SEED="$SEED" MSG_BYTES="$MSG_BYTES" UART="$UART" KAT=1 KAT_VECTORS="$KAT_VECTORS"
            "${VEND_MAKE[@]}")
  [[ "$LIB" == pqclean ]] && MAKEARGS+=(FIPS202="$FIPS202")
  ALGTAG=""
  if [[ -n "${ALGS:-}" ]]; then MAKEARGS+=(ALGS="$ALGS"); ALGTAG="_$(echo "$ALGS" | tr A-Z a-z | tr ' ' +)"; fi
  add_env_options
  make -s -C firmware/harness "${MAKEARGS[@]}" >/dev/null
  ELF="$(make -s -C firmware/harness "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
  [[ -n "$LIBPATH" ]] && LIBC="$(git -C "$LIBPATH" rev-parse --short=12 HEAD)"
  SUFFIX=""; [[ "$CLOCK" != ref ]] && SUFFIX="_$CLOCK"; [[ "$UART" != vcp ]] && SUFFIX="${SUFFIX}_$UART"
  OUT="${OUT_DIR:-data/raw/e1/$BOARD/$LIB/$LIBC/${STAMP}_kat_${IMPL}${ALGTAG}${SUFFIX}_fw${FW}}"
  [[ -z "$(ls -A "$OUT" 2>/dev/null)" ]] || { echo "e1: $OUT exists and is not empty; never overwrite raw data" >&2; exit 2; }
  mkdir -p "$OUT"
  cp "$ELF" "$(dirname "$ELF")/harness_$BUILD_BOARD.map" "$OUT/"
  LIBS=(--lib "$LIB=$LIBPATH"); [[ "$FIPS202" == pqm4 ]] && LIBS+=(--lib pqm4=libs/pqm4)
  hold_on
  RC=0
  "$PY" -m orchestrator.capture "${OCD[@]}" "${SER[@]}" --tty "$TTY" --image "$ELF" --baud 115200 \
      --after '#end,' --until $'\n' --timeout "${TIMEOUT:-1800}" --out "$OUT/serial.csv" --flash-log "$OUT/openocd.log" || RC=$?
  KAT_RC=0; "$PY" -m orchestrator.kat_check --run-dir "$OUT" --seed "$SEED" --vectors "$KAT_VECTORS" --msg-bytes "$MSG_BYTES" || KAT_RC=$?
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz "${HZ[$CLOCK]}" \
      --clock-note "${CLOCK_NOTE[$CLOCK]}" --impl "$KECCAK_KEY" --image "$ELF" "${LIBS[@]}" "${SER[@]}" \
      --flags "-O3 $CPU -ffreestanding -fno-common -ffunction-sections -fdata-sections; libs -std=gnu99; link nosys.specs (full newlib)$VENDOR_FLAGS_NOTE" \
      --command "make -C firmware/harness ${MAKEARGS[*]}" \
      --command "python -m orchestrator.kat_check --run-dir $OUT --seed $SEED --vectors $KAT_VECTORS --msg-bytes $MSG_BYTES" \
      --seed "$SEED" --algs "${ALGS:-}" --valid "$([[ $RC == 0 && $KAT_RC == 0 ]] && echo true || echo false)" \
      --valid-reason "known-answer self-test (not a measurement): capture exit $RC, kat_check exit $KAT_RC" \
      --note "KAT image: LIB=$LIB impl=$IMPL ALGS=${ALGS:-default} KAT_VECTORS=$KAT_VECTORS SEED=$SEED MSG_BYTES=$MSG_BYTES; kat.json against the host reference (kat.json: reference)"
  echo "e1: $OUT (kat_check exit $KAT_RC)"
  [[ $RC == 0 ]] || exit "$RC"
  exit "$KAT_RC"
  ;;
*) usage ;;
esac
