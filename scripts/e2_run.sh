#!/usr/bin/env bash
# scripts/e2_run.sh
#
# One E2 run: TRIALS DTLS 1.3 handshakes of one cell (a..h, stage 8/8b
# matrix) over one link-emulator profile; or the per-primitive timing image.
#
#   bash scripts/e2_run.sh board <cell> [profile]   NUCLEO-L552ZE-Q (ST-LINK + FTDI + PPK2 hold)
#   bash scripts/e2_run.sh host  <cell> [profile]   no hardware: the host client on a pty (dry run)
#   bash scripts/e2_run.sh prim                     board: time each primitive PRIM_ITERS (10) times
#   E4=<scheme> bash scripts/e2_run.sh e4test       board: E4's on-target verifier self-test (stage 17): the
#                                                   committed vectors, valid and one bit flipped (e4test.json)
#   bash scripts/e2_run.sh wctest                   board: wolfCrypt's own test suite with the client's settings
#                                                   (TEST=1; the stack's on-target KAT, docs/ONBOARDING.md)
#
# Board chain:  L552 USART2 --SLIP+CRC--> FTDI --> python -m emulator --profile P
#               --UDP--> ground server (ground/e2_server; SERVER=example: wolfSSL's
#               example server, scripts/e2_server.sh run <cell>)
# The board prints its lines on the VCP (LPUART1), which orchestrator.capture
# records from before the flash until "#end,". A fresh server process serves
# each trial (orchestrator.e2_servers follows the VCP as it is written,
# SIGTERM after each trial's row; server.csv records starts and stops).
#
# Settings (environment): CRYPTO (asm | generic; default asm),
# COOKIE (on | off: the server's HRR cookie), TRIALS (5), SEED (1, client RNG of trial 0; trial t
# uses SEED + t), LINK_SEED (1, the emulator's), MTU (default min(1400, the
# profile's MTU)), BAUD (115200), TIMEOUT (seconds after flashing; default
# orchestrator/e2_allowance.py for the run's settings), SERVER_PORT (11111), BRIDGE_PORT (5000),
# STLINK_SERIAL, FTDI_SERIAL, PPK2_PORT (as scripts/e1_harness.sh),
# GROUND (laptop | a remote ground in orchestrator/registry/grounds.yaml, e.g. pi4b: the emulator
# and server run there, the FTDI on its USB, docs/ground_station.md; run directory _gnd<id>),
# CLOCKCHECK (default: the newest accepted data/raw/e1/l552zeq/clockcheck/*_nominal_fw<fw>),
# RTO_MS (1000, as shipped: the client's DTLS initial retransmission timeout,
# a multiple of 1000), RETRANS_RN (3 as shipped | 16 | 255: DTLS13_RETRANS_RN_SIZE),
# THROTTLE (on, the default since 2026-10-25: ASN time on the cycle counter,
# the throttle as shipped | off, every run before 2026-10-25: NO_ASN_TIME,
# which compiles out wolfSSL's DTLS 1.3 resend throttle;
# firmware/e2_client/user_settings.h),
# ENERGY (1: board mode records the PPK2 for the whole run, power-cycles the MCU after
# flashing, and orchestrator/e2_energy.py writes e2_energy.csv: energy per trial and per
# handshake; ppk2_raw.bin is git-ignored, its SHA-256 in ppk2.json and the manifest),
# ALLOW_RTO_COLLAPSE (1: run although one MTU datagram takes more than RTO/2
# at the profile's slowest rate; the emulator refuses such a run otherwise,
# and the run is tagged allow_rto_collapse), SERVER (own: ground/e2_server
# with the run's cookie, RTO and RETRANS_RN, seeded with SEED + trial |
# example: wolfSSL's example server, 1 s and 3 as shipped), TRIAL_PHASE
# (emulator --trial-phase: restart (default) | seeded | SECONDS | continuous;
# a profile's own trial_phase applies when TRIAL_PHASE is unset),
# APP_TIMEOUT_MS (30000, the client's echo deadline), SERVER_RTO_MS and
# SERVER_RETRANS_RN (the own server's; default RTO_MS and RETRANS_RN, the
# client's), FIRST_TRIAL (0; the client image runs trials FIRST_TRIAL..TRIALS-1,
# for a resumed run), OUT_DIR (the run directory, instead of the stamped
# name), RUN_ID / CAMPAIGN_JSON (orchestrator/run.py: recorded in the manifest),
# CAMPAIGN_TAGS (a campaign run's tags, ;-separated, put before the run's own)
# and RUN_CAP_S (the run's board time left under its campaign time cap: the
# capture TIMEOUT when shorter).
#
# Output, board: data/raw/e2/l552zeq/wolfssl/<wolfssl commit>/<stamp>_cell<c>_<profile>_<crypto>_cookie<on|off>[_rto<ms>][_rn<n>][_rtocollapse][_srvexample][_phase<mode>]_fw<fw>/
#   (prim: <stamp>_prim_<crypto>_fw<fw>/ with vcp.log, prim.csv, manifest.json)
#   e2_client_l552zeq.{elf,map}, vcp.log (raw), openocd.log, server.csv,
#   server_t<NN>.log, servers.log, emulator.log, link.csv (+ .meta.json),
#   link_trials.csv, e2.csv, e2_flights.csv, e2_server_flights.csv (own
#   server), e2.json, manifest.json. The ground server binary is not copied
#   (no other binaries in data/): its SHA-256 and build command are in the
#   manifest notes.
# Output, host: runs/e2/<stamp>_cell<c>_<profile>/ (git-ignored; not E2 data).
#
# Board runs need a clean tree (fw must name the code) and a nominal clock
# check at this fw:  CLOCK=nominal bash scripts/e1_harness.sh clockcheck l552zeq

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/.venv/bin/python"

usage() { sed -n '2,51p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
MODE="${1:-}"; CELL="${2:-}"; PROFILE="${3:-ideal}"
[[ "$MODE" == board || "$MODE" == host || "$MODE" == prim || "$MODE" == wctest || "$MODE" == e4test ]] || usage
[[ "$MODE" == prim || "$MODE" == wctest ]] && CELL=a
[[ "$MODE" == e4test ]] && CELL=g
[[ "$CELL" =~ ^[a-h]$ ]] || usage
CRYPTO="${CRYPTO:-asm}" COOKIE="${COOKIE:-on}"
[[ "$CRYPTO" =~ ^(asm|generic)$ ]] || usage
[[ "$COOKIE" == on || "$COOKIE" == off ]] || usage
RTO_MS="${RTO_MS:-1000}" RETRANS_RN="${RETRANS_RN:-3}" ALLOW_RTO_COLLAPSE="${ALLOW_RTO_COLLAPSE:-0}"
[[ "$RTO_MS" =~ ^[1-9][0-9]*000$ ]] || { echo "e2: RTO_MS=$RTO_MS: give a multiple of 1000 (wolfSSL counts seconds)" >&2; exit 2; }
[[ "$RETRANS_RN" =~ ^(3|16|255)$ ]] || usage
THROTTLE="${THROTTLE:-on}"
[[ "$THROTTLE" == off || "$THROTTLE" == on ]] || usage
RTO_ARGS=(--rto-ms "$RTO_MS"); TAGS="${CAMPAIGN_TAGS:-}"; VARIANT=""
[[ "$RTO_MS" != 1000 ]] && VARIANT+="_rto$RTO_MS"
[[ "$RETRANS_RN" != 3 ]] && VARIANT+="_rn$RETRANS_RN"
[[ "$THROTTLE" == on ]] && VARIANT+="_thr"
[[ "${IDLE:-busy}" != busy ]] && VARIANT+="_${IDLE}"
# E3 session (stage 16): SESSION_MS 0 (default) is the E2 trial; otherwise the server holds idle sessions open.
SESSION_MS="${SESSION_MS:-0}" ECHO_MS="${ECHO_MS:-10000}" KU_MS="${KU_MS:-0}"
for v in SESSION_MS ECHO_MS KU_MS; do [[ "${!v}" =~ ^[0-9]+$ ]] || { echo "e2: $v=${!v}: milliseconds" >&2; exit 2; }; done
HOLD=""; [[ "$SESSION_MS" != 0 ]] && { VARIANT+="_s$((SESSION_MS / 1000))k$((KU_MS / 1000))"; HOLD="--hold-session"; }
# WAKE_PREAMBLE_MS (E3b stop1lp, 2026-11-02): the emulator sends one SLIP END towards the MCU before a frame that
# follows at least this many ms without a write (recorded in link.csv.meta.json); unset: none.
# E4 (stage 17): the client verifies the delivered image with this scheme (Makefile E4=...), the ground delivers
# it, and the run's last trial carries a signature with one bit flipped (E4_CORRUPT_TRIAL, default TRIALS - 1).
E4="${E4:-none}" E4ARGS=""
if [[ "$E4" != none && "$MODE" == board ]]; then
  [[ "$CELL" == g ]] || { echo "e2: E4 runs on cell g (PSK + pure ML-KEM, stage 17), not $CELL" >&2; exit 2; }
  E4ARGS="--e4 $E4 --e4-corrupt-trial ${E4_CORRUPT_TRIAL:-$(( ${TRIALS:-5} - 1 ))}"; VARIANT+="_e4$E4"
fi
PREAMBLE=""; [[ -n "${WAKE_PREAMBLE_MS:-}" ]] && { [[ "$WAKE_PREAMBLE_MS" =~ ^[0-9]+$ ]] || { echo "e2: WAKE_PREAMBLE_MS=$WAKE_PREAMBLE_MS: ms" >&2; exit 2; }; PREAMBLE="--wake-preamble-ms $WAKE_PREAMBLE_MS"; VARIANT+="_pre$WAKE_PREAMBLE_MS"; }
[[ "${ENERGY:-0}" == 1 ]] && VARIANT+="_energy"
if [[ "$ALLOW_RTO_COLLAPSE" == 1 ]]; then RTO_ARGS+=(--allow-rto-collapse); TAGS="${TAGS:+$TAGS;}allow_rto_collapse"; VARIANT+="_rtocollapse"; fi
SERVER="${SERVER:-own}" TRIAL_PHASE="${TRIAL_PHASE:-}" APP_TIMEOUT_MS="${APP_TIMEOUT_MS:-30000}"
SERVER_RTO_MS="${SERVER_RTO_MS:-$RTO_MS}" SERVER_RETRANS_RN="${SERVER_RETRANS_RN:-$RETRANS_RN}" FIRST_TRIAL="${FIRST_TRIAL:-0}"
[[ "$SERVER_RTO_MS" =~ ^[1-9][0-9]*000$ ]] || { echo "e2: SERVER_RTO_MS=$SERVER_RTO_MS: a multiple of 1000" >&2; exit 2; }
[[ "$SERVER_RETRANS_RN" =~ ^(3|16|255)$ ]] || usage
[[ "$SERVER_RTO_MS" != "$RTO_MS" ]] && VARIANT+="_srto$SERVER_RTO_MS"
[[ "$SERVER_RETRANS_RN" != "$RETRANS_RN" ]] && VARIANT+="_srn$SERVER_RETRANS_RN"
CAMPAIGN_JSON="${CAMPAIGN_JSON:-}"
[[ "$SERVER" == own || "$SERVER" == example ]] || usage
[[ "$SERVER" == example ]] && VARIANT+="_srvexample"
GROUND="${GROUND:-laptop}"
if [[ "$GROUND" != laptop ]]; then
  [[ "$SERVER" == own ]] || { echo "e2: GROUND=$GROUND: own server only (its SHA-256 is taken on the ground)" >&2; exit 2; }
  read -r GHOST GREPO < <("$PY" -c "import sys; from orchestrator.registry import load; g = load().grounds[sys.argv[1]]
print(g['host'], g['repo'].removeprefix('~/'))" "$GROUND") || { echo "e2: GROUND=$GROUND: not in grounds.yaml" >&2; exit 2; }
  VARIANT+="_gnd$GROUND"
fi
# E4_RESUME_GAP_S (e4_resume, 2026-11-03): two passes per trial, this gap (s, collapsed) between them; the client
# (E4_RESUME=1) resumes a delivery whose link was lost in a new session from the first chunk it lacks; the server ends
# a session (SERVER_RTO_MS) before the client's APP_TIMEOUT_MS without progress, so it accepts the next pass's.
PASSARGS=""
if [[ -n "${E4_RESUME_GAP_S:-}" ]]; then
  [[ "$E4" != none ]] || { echo "e2: E4_RESUME_GAP_S needs E4" >&2; exit 2; }
  [[ "$E4_RESUME_GAP_S" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "e2: E4_RESUME_GAP_S=$E4_RESUME_GAP_S: seconds" >&2; exit 2; }
  E4ARGS+=" --e4-idle-s $(( (APP_TIMEOUT_MS - SERVER_RTO_MS) / 1000 ))"
  PASSARGS="--passes 2 --pass-gap-s $E4_RESUME_GAP_S"; VARIANT+="_resume$E4_RESUME_GAP_S"
fi
PHASE_ARGS=()
if [[ -n "$TRIAL_PHASE" ]]; then
  PHASE_ARGS=(--trial-phase "$TRIAL_PHASE")
  [[ "$TRIAL_PHASE" != restart ]] && VARIANT+="_phase${TRIAL_PHASE}"
fi
if [[ "$SERVER" == own ]]; then
  make -s -C ground/e2_server RETRANS_RN="$SERVER_RETRANS_RN" >/dev/null
  SERVER_BIN="$(make -s -C ground/e2_server RETRANS_RN="$SERVER_RETRANS_RN" bin-path)"
  SERVER_NOTE="ground/e2_server ($(basename "$(dirname "$SERVER_BIN")"), sha256 $(sha256sum "$SERVER_BIN" | cut -c1-16), make -C ground/e2_server RETRANS_RN=$SERVER_RETRANS_RN): cookie $COOKIE, RTO $(( SERVER_RTO_MS / 1000 )) s, RETRANS_RN $SERVER_RETRANS_RN, DRBG seed SEED + trial"
else
  SERVER_NOTE="wolfSSL example server (scripts/e2_server.sh, build/wolfssl-host): wolfSSL defaults (1 s, RN 3)"
fi

TRIALS="${TRIALS:-5}" SEED="${SEED:-1}" LINK_SEED="${LINK_SEED:-1}" BAUD="${BAUD:-115200}"
PROFILE_MTU="$("$PY" -c "import sys; from emulator import load_profile; p = load_profile(sys.argv[1]); print(p.mtu_bytes, int(p.is_pass))" "$PROFILE")"
read -r PMTU _ <<<"$PROFILE_MTU"
MTU="${MTU:-$(( PMTU < 1400 ? PMTU : 1400 ))}"
# The capture allowance for the trials left (orchestrator/e2_allowance.py,
# campaign.capture_allowance_s): per trial, the longest measured trial for
# the profile, flight size, window and phase, or on a pass profile the pass
# left plus wolfSSL's give-up chain and APP_TIMEOUT_MS, whichever is smaller.
[[ "$TRIAL_PHASE" =~ ^[0-9]+(\.[0-9]+)?$ ]] && ALLOW_PHASE="$TRIAL_PHASE" || ALLOW_PHASE=0
TIMEOUT="${TIMEOUT:-$("$PY" -m orchestrator.e2_allowance --cell "$CELL" --profile "$PROFILE" --phase "$ALLOW_PHASE" \
    --mtu "$MTU" --cookie "$COOKIE" --rto-ms "$RTO_MS" --server-rto-ms "$SERVER_RTO_MS" --retrans-rn "$RETRANS_RN" \
    --server-retrans-rn "$SERVER_RETRANS_RN" --app-timeout-ms "$APP_TIMEOUT_MS" --session-ms "$SESSION_MS" \
    ${E4_RESUME_GAP_S:+--pass2-gap-s "$E4_RESUME_GAP_S"} --trials "$(( TRIALS - FIRST_TRIAL ))")}"
# RUN_CAP_S (orchestrator.run, a campaign's run_cap_h): the run's board time left; a shorter capture.
[[ -n "${RUN_CAP_S:-}" && "$RUN_CAP_S" -lt "$TIMEOUT" ]] && TIMEOUT="$RUN_CAP_S"
RTO_ARGS+=(--mtu "$MTU")
# Flight check (reported, and tagged flight_collapse_<side> in link.csv.meta.json; not refused): each
# side's largest flight for this cell, cookie and MTU against its RTO, when measured
# (orchestrator/e2_flight_size.py, data/processed/e2/e2_flight_size.csv); otherwise the datagram rule only.
FLIGHT_ARGS=()
for SIDE_RTO in "client:$RTO_MS" "server:$SERVER_RTO_MS"; do
  FLIGHT_B="$("$PY" -m orchestrator.e2_flight_size --lookup "$CELL" "$COOKIE" "$MTU" "${SIDE_RTO%%:*}")"
  [[ -n "$FLIGHT_B" ]] && { RTO_ARGS+=(--flight "$SIDE_RTO:$FLIGHT_B"); FLIGHT_ARGS+=(--flight "$SIDE_RTO:$FLIGHT_B"); }
done
# Refuse the run before anything is flashed when either side's RTO collapses on this link.
"$PY" -m emulator --profile "$PROFILE" --seed "$LINK_SEED" "${RTO_ARGS[@]}" --check || exit 2
if [[ "$SERVER_RTO_MS" != "$RTO_MS" ]]; then
  "$PY" -m emulator --profile "$PROFILE" --seed "$LINK_SEED" --rto-ms "$SERVER_RTO_MS" --mtu "$MTU" \
      $([[ $ALLOW_RTO_COLLAPSE == 1 ]] && echo --allow-rto-collapse || true) --check || exit 2
fi
ROWS_DUE=$(( TRIALS - FIRST_TRIAL ))
SERVER_PORT="${SERVER_PORT:-11111}" BRIDGE_PORT="${BRIDGE_PORT:-5000}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WOLF_COMMIT="$(git -C libs/wolfssl rev-parse --short=12 HEAD)"

if [[ "$MODE" == host ]]; then
  OUT="${OUT_DIR:-runs/e2/${STAMP}_cell${CELL}_${PROFILE}_generic_cookie${COOKIE}${VARIANT}}"
  make -s -C firmware/e2_client host THROTTLE="$THROTTLE" >/dev/null
  RC=0
  "$PY" -m orchestrator.e2_host --cell "$CELL" --profile "$PROFILE" --trials "$TRIALS" --mtu "$MTU" \
      --client "build/e2_client/host$([[ $THROTTLE == on ]] && echo -thr)/e2_client_host_slip" \
      --seed "$SEED" --link-seed "$LINK_SEED" --cookie "$COOKIE" --rto-ms "$RTO_MS" --server "$SERVER" \
      --retrans-rn "$SERVER_RETRANS_RN" --server-rto-ms "$SERVER_RTO_MS" --first-trial "$FIRST_TRIAL" \
      --app-timeout-ms "$APP_TIMEOUT_MS" ${TRIAL_PHASE:+--trial-phase "$TRIAL_PHASE"} \
      $([[ $ALLOW_RTO_COLLAPSE == 1 ]] && echo --allow-rto-collapse || true) \
      $([[ $GROUND != laptop ]] && echo --ground "$GROUND" || true) --out "$OUT/client.log" || RC=$?
  "$PY" -m orchestrator.e2_capture --log "$OUT/client.log" --run-dir "$OUT" --profile "$PROFILE" \
      --link-seed "$LINK_SEED" --cookie "$COOKIE" --clock-hz 1e9 --trials "$ROWS_DUE" \
      --server-log "$OUT/server.csv" --tags "$TAGS" || RC=$?
  echo "e2: $OUT (host dry run, not E2 data)"
  exit "$RC"
fi

# ---- board ------------------------------------------------------------------

BOARD=l552zeq
STLINK_SERIAL="${STLINK_SERIAL:-STLINK-L552-1}"
byid() { ls /dev/serial/by-id/$1 2>/dev/null | head -1 || true; }
VCP_TTY="$(byid "*${STLINK_SERIAL}*")"  # as scripts/e1_harness.sh
[[ -n "$VCP_TTY" ]] || VCP_TTY="$(byid "*STLink*")"
FTDI_TTY="$(byid "usb-FTDI_*${FTDI_SERIAL:-}*")"
PPK2_PORT="${PPK2_PORT:-$(byid "*PPK2*-if01")}"
[[ -n "$VCP_TTY" ]] || { echo "e2: no ST-LINK VCP under /dev/serial/by-id" >&2; exit 1; }
# The FTDI is the E2 data link only: wctest and prim print on the VCP and run with the FTDI elsewhere (on the Pi;
# 2026-11-01, as scripts/e1_harness.sh's clock check since 34593865).
[[ -n "$FTDI_TTY" || "$GROUND" != laptop || "$MODE" == wctest || "$MODE" == prim || "$MODE" == e4test ]] \
  || { echo "e2: no FTDI port under /dev/serial/by-id" >&2; exit 1; }
[[ -n "$PPK2_PORT" ]] || { echo "e2: no PPK2 (the MCU's supply) under /dev/serial/by-id" >&2; exit 1; }
# The PPK2 powers whichever board the registry says (powered_by): since D5 (2026-11-06) the Pico 2, whose VOUT this
# script would switch on. E2-E4 board runs wait until the PPK2 is back on L552 #1 (registry l552zeq powered_by: ppk2).
[[ "$("$PY" -c "from orchestrator import registry; print(registry.load().boards['l552zeq'].get('powered_by', ''))")" == ppk2 ]] \
  || { echo "e2: the PPK2 is not on L552 #1 (registry l552zeq powered_by is not ppk2: it moved to the Pico 2, D5); move it back first" >&2; exit 1; }

# Derived data and ledgers (data/processed, data/*.csv ledgers) do not change the code fw names.
if [[ -n "$(git status --porcelain --untracked-files=no -- . ':(exclude)data/processed' ':(exclude)data/run_validity.csv' ':(exclude)data/archive_index.csv')" ]]; then
  echo "e2: working tree has uncommitted changes; commit first so fw identifies the code" >&2
  exit 1
fi
FW="$(git rev-parse --short=12 HEAD)"
# `|| true`: under pipefail an ls with no match (exit 2) ended the script silently before the message below (2026-11-08)
CLOCKCHECK="${CLOCKCHECK:-$( { ls data/raw/e1/$BOARD/clockcheck/*_nominal_fw"$FW"/clockcheck.json 2>/dev/null || true; } | tail -1)}"
[[ -f "$CLOCKCHECK" ]] || { echo "e2: no nominal clock check at fw $FW; run: CLOCK=nominal bash scripts/e1_harness.sh clockcheck $BOARD" >&2; exit 1; }
CLK_HZ="$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['measured_hz'])" "$CLOCKCHECK")"
# A remote ground (GROUND): checked and snapshotted before anything is flashed (orchestrator/ground_check.py:
# mirror at this commit, governor, chrony, link, throttle, the FTDI there, the server built there, 50 pings).
GSNAP=""
if [[ "$GROUND" != laptop && ( "$MODE" == board ) ]]; then
  # the ground check is part of the quality system, not of every tree (orchestrator/optional.py; the public release)
  [[ -f orchestrator/ground_check.py ]] || { echo "e2: a remote ground ($GROUND) needs orchestrator/ground_check.py, which is not part of this release; run with the laptop ground" >&2; exit 1; }
  GSNAP="runs/ground_check/${STAMP}_${GROUND}.json"
  "$PY" -m orchestrator.ground_check --ground "$GROUND" --fw "$(git rev-parse HEAD)" --retrans-rn "$SERVER_RETRANS_RN" \
      --board-run --ftdi-serial "${FTDI_SERIAL:-}" $([[ "$E4" != none ]] && echo --e4 "$E4") \
      $([[ -n "${FTDI_LATENCY_MS:-}" ]] && echo --ftdi-latency-ms "$FTDI_LATENCY_MS") --out "$GSNAP" \
      || { echo "e2: ground $GROUND is not ready; see $GSNAP" >&2; exit 1; }
  read -r RFTDI RSRV_BIN RSRV_SHA < <("$PY" -c "import json,sys; r = json.load(open(sys.argv[1]))['remote']
print(r['ftdi'], r['server_bin'], r['server_sha256'])" "$GSNAP")
  SERVER_NOTE="ground/e2_server on $GROUND ($RSRV_BIN, sha256 ${RSRV_SHA:0:16}, make -C ground/e2_server RETRANS_RN=$SERVER_RETRANS_RN on the ground): cookie $COOKIE, RTO $(( SERVER_RTO_MS / 1000 )) s, RETRANS_RN $SERVER_RETRANS_RN, DRBG seed SEED + trial"
fi

FLAGS="-O3 -mcpu=cortex-m33 -mthumb -mfloat-abi=hard -mfpu=fpv5-sp-d16 -ffreestanding -fno-common -ffunction-sections -fdata-sections; wolfSSL -DWOLFSSL_USER_SETTINGS (firmware/e2_client/user_settings.h), CRYPTO=$CRYPTO$([[ $CRYPTO == asm ]] && echo ' (-DE2_CRYPTO_ASM, wolfcrypt/src/port/arm/thumb2-*.S)' || true); link nano.specs + nosys.specs"
KECCAK_IMPL="wolfssl_c"; [[ "$CRYPTO" == asm ]] && KECCAK_IMPL="wolfssl_thumb2"
VEND=(--crypto "$CRYPTO")
# The image beside the data; RUN_ELF is its name in the run directory.
place_image() {
  RUN_ELF="$(basename "$ELF")"
  cp "$ELF" "$OUT/$RUN_ELF"; cp "${ELF%.elf}.map" "$OUT/"
  return 0
}
# Git-ignored files of the run (ppk2_raw.bin) go to the private archive now, so the manifest
# names it (as scripts/e1_harness.sh does for its PPK2 captures). Sets ARCHIVE_ARGS.
archive_ignored() {
  ARCHIVE_ARGS=()
  [[ -n "$(git ls-files --others --ignored --exclude-standard "$OUT")" ]] || return 0
  local sha locs
  if read -r sha locs < <(bash scripts/archive_raw.sh "$OUT" | tail -1); then
    ARCHIVE_ARGS=(--archive-sha256 "$sha")
    IFS=';' read -r -a L <<<"$locs"; for l in "${L[@]}"; do ARCHIVE_ARGS+=(--archive-location "$l"); done
  else
    echo "e2: archiving the git-ignored files of $OUT failed" >&2; return 1
  fi
}

if [[ "$MODE" == wctest ]]; then
  MAKEARGS=(BOARD="$BOARD" TEST=1 CRYPTO="$CRYPTO" THROTTLE="${THROTTLE:-on}" IDLE="${IDLE:-busy}")
  make -s -C firmware/e2_client "${MAKEARGS[@]}"
  ELF="$(make -s -C firmware/e2_client "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
  OUT="data/raw/e2/$BOARD/wolfssl/$WOLF_COMMIT/${STAMP}_wctest_${CRYPTO}$([[ ${IDLE:-busy} != busy ]] && echo "_${IDLE}" || true)_fw${FW}"
  mkdir -p "$OUT"
  place_image
  "$PY" -m orchestrator.energy hold --ppk2 "$PPK2_PORT" >/dev/null & HOLD_PID=$!
  trap '[[ -n "$HOLD_PID" ]] && kill "$HOLD_PID" 2>/dev/null; wait 2>/dev/null || true' EXIT
  sleep 1.5
  RC=0
  "$PY" -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --adapter-serial "$STLINK_SERIAL" \
      --image "$ELF" --tty "$VCP_TTY" --baud 115200 --after '#end,' --until $'\n' --timeout "${TIMEOUT:-1800}" \
      --out "$OUT/vcp.log" --flash-log "$OUT/openocd.log" || RC=$?
  # wctest.json: the suite's lines after the last banner, which passed or failed, and its return code.
  TRC=0
  "$PY" - "$OUT" <<'PYEOF' || TRC=$?
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
lines = (out / "vcp.log").read_text(errors="replace").splitlines()
start = max((i for i, l in enumerate(lines) if "#e2_client," in l and "mode=wctest" in l), default=0)
body = [l.split("#wctest,", 1)[1].strip() for l in lines[start:] if "#wctest," in l]
end = [l.split("#end,", 1)[1].strip() for l in lines[start:] if "#end," in l]
res = {"tests_passed": [b.removesuffix("test passed!").strip() for b in body if b.endswith("test passed!")],
       # a failure line: anything that is not a "<name> test passed!" line and mentions fail / error
       # (wolfCrypt has a test named "error": "error    test passed!" is a pass)
       "failed_lines": [b for b in body if not b.endswith("test passed!") and ("fail" in b.lower() or "error" in b.lower())],
       "return_code": int(end[-1]) if end else None, "lines": len(body)}
res["ok"] = res["return_code"] == 0 and not res["failed_lines"] and bool(res["tests_passed"])
(out / "wctest.json").write_text(json.dumps(res, indent=1) + "\n")
print(f"wctest: return code {res['return_code']}, {len(res['tests_passed'])} tests passed, "
      f"{len(res['failed_lines'])} failure lines: {'ok' if res['ok'] else 'FAIL'}")
sys.exit(0 if res["ok"] else 1)
PYEOF
  archive_ignored || exit 1
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz 110000000 \
      --clock-note "CLOCK=nominal: HSI16 -> PLL 110 MHz, range 0, 5 WS (firmware/l552zeq/platform.c)" \
      --clock-check "$CLOCKCHECK" --impl "$KECCAK_IMPL" --image "$ELF" --lib wolfssl=libs/wolfssl "${VEND[@]}" "${ARCHIVE_ARGS[@]}" --adapter-serial "$STLINK_SERIAL" \
      --flags "$FLAGS" --command "make -C firmware/e2_client ${MAKEARGS[*]}" \
      --command "python -m orchestrator.capture ... --image $ELF --tty $VCP_TTY --after '#end,'" \
      --seed "none: wolfCrypt's test vectors are fixed; its DRBG is seeded by e2_seed (harness RNG)" \
      --valid "$([[ $RC == 0 && $TRC == 0 ]] && echo true || echo false)" \
      --valid-reason "known-answer self-test of the E2 stack (not a measurement): capture exit $RC, wctest exit $TRC" \
      --note "wolfCrypt test suite (libs/wolfssl/wolfcrypt/test/test.c, unchanged) built with firmware/e2_client/user_settings.h, CRYPTO=$CRYPTO, THROTTLE=${THROTTLE:-on}; lines #wctest,...; wctest.json"
  echo "e2: $OUT"
  [[ $RC -ne 0 ]] && exit "$RC"
  exit "$TRC"
fi

if [[ "$MODE" == e4test ]]; then
  [[ "${E4:-none}" != none ]] || { echo "e2: e4test needs E4=<scheme> (mldsa44 mldsa44_extmu slhdsa128s lms ecdsa)" >&2; exit 2; }
  MAKEARGS=(BOARD="$BOARD" CELL=g E4="$E4" E4_SELFTEST=1 CRYPTO="$CRYPTO" THROTTLE="${THROTTLE:-on}")
  make -s -C firmware/e2_client "${MAKEARGS[@]}"
  ELF="$(make -s -C firmware/e2_client "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
  OUT="data/raw/e4/$BOARD/wolfssl/$WOLF_COMMIT/${STAMP}_e4test_${E4}_fw${FW}"
  mkdir -p "$OUT"
  place_image
  "$PY" -m orchestrator.energy hold --ppk2 "$PPK2_PORT" >/dev/null & HOLD_PID=$!
  trap '[[ -n "$HOLD_PID" ]] && kill "$HOLD_PID" 2>/dev/null; wait 2>/dev/null || true' EXIT
  sleep 1.5
  RC=0
  "$PY" -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --adapter-serial "$STLINK_SERIAL" \
      --image "$ELF" --tty "$VCP_TTY" --baud 115200 --after '#end,' --until $'\n' --timeout "${TIMEOUT:-600}" \
      --out "$OUT/vcp.log" --flash-log "$OUT/openocd.log" || RC=$?
  TRC=0
  "$PY" - "$OUT" "$E4" "$CLOCKCHECK" <<'PYEOF' || TRC=$?
import json, sys
from pathlib import Path
out, scheme, cc = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
hz = json.loads(Path(cc).read_text())["measured_hz"] if cc else 110e6
lines = (out / "vcp.log").read_text(errors="replace").splitlines()
start = max((i for i, l in enumerate(lines) if "#e2_client," in l and "mode=e4test" in l), default=0)
rows = []
for l in lines[start:]:
    if "#e4test," in l:
        f = l.split("#e4test,", 1)[1].strip().split(",")
        if len(f) == 6:
            rows.append({"scheme": f[0], "case": f[1], "op": f[2], "result": f[3], "cycles": int(f[4]),
                         "ms": round(int(f[4]) / hz * 1e3, 3), "stack_bytes": int(f[5])})
sha = [l.split("#e4test_image_sha256,", 1)[1].strip() for l in lines[start:] if "#e4test_image_sha256," in l]
end = [l.split("#end,", 1)[1].strip() for l in lines[start:] if "#end," in l]
want = {("valid", "finish"): "valid", ("corrupt", "finish"): "invalid", ("valid", "update"): "ok", ("corrupt", "update"): "ok"}
res = {"scheme": scheme, "rows": rows, "image_sha256": sha[-1] if sha else None,
       "return_code": int(end[-1]) if end else None, "clock_hz": hz}
res["ok"] = (res["return_code"] == 0 and len(rows) == 4 and all(r["scheme"] == scheme for r in rows)
             and all(want[(r["case"], r["op"])] == r["result"] for r in rows))
(out / "e4test.json").write_text(json.dumps(res, indent=1) + "\n")
fin = {r["case"]: r for r in rows if r["op"] == "finish"}
print(f"e4test {scheme}: {'ok' if res['ok'] else 'FAIL'}; verify {fin.get('valid', {}).get('ms')} ms, "
      f"stack {max((r['stack_bytes'] for r in rows), default=None)} B; corrupt -> {fin.get('corrupt', {}).get('result')}")
sys.exit(0 if res["ok"] else 1)
PYEOF
  archive_ignored || exit 1
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz 110000000 \
      --clock-note "CLOCK=nominal: HSI16 -> PLL 110 MHz, range 0, 5 WS (firmware/l552zeq/platform.c)" \
      --clock-check "$CLOCKCHECK" --impl "$KECCAK_IMPL" --image "$ELF" --lib wolfssl=libs/wolfssl \
      --lib mldsa-native=libs/mldsa-native --lib slhdsa-c=libs/slhdsa-c "${ARCHIVE_ARGS[@]}" --adapter-serial "$STLINK_SERIAL" \
      --flags "$FLAGS" --command "make -C firmware/e2_client ${MAKEARGS[*]}" \
      --command "python -m orchestrator.capture ... --image $ELF --tty $VCP_TTY --after '#end,'" \
      --seed "none: the committed vectors (ground/e4_vectors, seed 1)" \
      --valid "$([[ $RC == 0 && $TRC == 0 ]] && echo true || echo false)" \
      --valid-reason "on-target self-test of the E4 verifier $E4 (docs/qualification/e4_verifiers.md item 4): capture exit $RC, e4test exit $TRC" \
      --note "E4 self-test (firmware/e2_client/e4_verify.c, E4=$E4 E4_SELFTEST=1): the committed image and signature (valid) and one bit flipped (corrupt), each as an update pass (1 KiB chunks) and finish under bench_measure; e4test.json"
  echo "e2: $OUT"
  [[ $RC -ne 0 ]] && exit "$RC"
  exit "$TRC"
fi

if [[ "$MODE" == prim ]]; then
  PRIM_ITERS="${PRIM_ITERS:-10}"
  MAKEARGS=(BOARD="$BOARD" PRIM=1 CRYPTO="$CRYPTO" PRIM_ITERS="$PRIM_ITERS" SEED="$SEED")
  make -s -C firmware/e2_client "${MAKEARGS[@]}"
  ELF="$(make -s -C firmware/e2_client "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
  OUT="data/raw/e2/$BOARD/wolfssl/$WOLF_COMMIT/${STAMP}_prim_${CRYPTO}_fw${FW}"
  mkdir -p "$OUT"
  place_image
  "$PY" -m orchestrator.energy hold --ppk2 "$PPK2_PORT" >/dev/null & HOLD_PID=$!
  trap '[[ -n "$HOLD_PID" ]] && kill "$HOLD_PID" 2>/dev/null; wait 2>/dev/null || true' EXIT
  sleep 1.5
  RC=0
  "$PY" -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --adapter-serial "$STLINK_SERIAL" \
      --image "$ELF" --tty "$VCP_TTY" --baud 115200 --after '#end,' --until $'\n' --timeout "${TIMEOUT:-300}" \
      --out "$OUT/vcp.log" --flash-log "$OUT/openocd.log" || RC=$?
  PRC=0
  "$PY" -m orchestrator.e2_prim --log "$OUT/vcp.log" --out "$OUT/prim.csv" --clock-hz "$CLK_HZ" || PRC=$?
  archive_ignored || exit 1
  "$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz 110000000 \
      --clock-note "CLOCK=nominal: HSI16 -> PLL 110 MHz, range 0, 5 WS (firmware/l552zeq/platform.c)" \
      --clock-check "$CLOCKCHECK" --impl "$KECCAK_IMPL" --image "$ELF" --lib wolfssl=libs/wolfssl "${VEND[@]}" "${ARCHIVE_ARGS[@]}" --adapter-serial "$STLINK_SERIAL" \
      --flags "$FLAGS" --command "make -C firmware/e2_client ${MAKEARGS[*]}" \
      --command "python -m orchestrator.capture ... --image $ELF --tty $VCP_TTY --after '#end,'" \
      --seed "$SEED (harness RNG -> wolfSSL DRBG)" --iterations "$PRIM_ITERS" \
      --note "E2 per-primitive timing (e2_prim.c), CRYPTO=$CRYPTO; vectors: firmware/e2_client/prim_vectors.py on data/certs/test (TEST ONLY)" \
      --note "capture exit status $RC, e2_prim exit status $PRC$([[ $RC -ne 0 || $PRC -ne 0 ]] && echo ': FAILED or partial')"
  echo "e2: $OUT"
  [[ $RC -ne 0 ]] && exit "$RC"
  exit "$PRC"
fi

MAKEARGS=(BOARD="$BOARD" CELL="$CELL" CRYPTO="$CRYPTO" TRIALS="$TRIALS" SEED="$SEED" MTU="$MTU" BAUD="$BAUD"
          RTO_MS="$RTO_MS" RETRANS_RN="$RETRANS_RN" THROTTLE="$THROTTLE" APP_TIMEOUT_MS="$APP_TIMEOUT_MS" FIRST_TRIAL="$FIRST_TRIAL")
# STACK_REGION (stage 15): the client's stack placement (sram1, the Makefile default, or top, the layout
# before 2026-10-30); the manifest records stack_region from the image either way.
[[ -n "${STACK_REGION:-}" ]] && MAKEARGS+=(STACK_REGION="$STACK_REGION")
# IDLE (E3, 2026-11-01): busy (the Makefile default) or wfi, the client's idle state between link events.
[[ -n "${IDLE:-}" ]] && MAKEARGS+=(IDLE="$IDLE")
# SESSION_MS / ECHO_MS / KU_MS (E3): the session phase after the first echo (firmware/e2_client/Makefile).
[[ "$SESSION_MS" != 0 ]] && MAKEARGS+=(SESSION_MS="$SESSION_MS" ECHO_MS="$ECHO_MS" KU_MS="$KU_MS")
[[ "$E4" != none ]] && MAKEARGS+=(E4="$E4")
[[ -n "${E4_RESUME_GAP_S:-}" ]] && MAKEARGS+=(E4_RESUME=1)
make -s -C firmware/e2_client "${MAKEARGS[@]}"
ELF="$(make -s -C firmware/e2_client "${MAKEARGS[@]}" elf-path)"; ELF="${ELF#"$ROOT"/}"
# An E3 session run (SESSION_MS, stage 16) is E3 data.
EXPDIR=e2; [[ "$SESSION_MS" != 0 ]] && EXPDIR=e3; [[ "$E4" != none ]] && EXPDIR=e4
OUT="${OUT_DIR:-data/raw/$EXPDIR/$BOARD/wolfssl/$WOLF_COMMIT/${STAMP}_cell${CELL}_${PROFILE}_${CRYPTO}_cookie${COOKIE}${VARIANT}_fw${FW}}"
# (segment.json: written by orchestrator/run.py before it calls this script)
[[ -z "$(ls -A "$OUT" 2>/dev/null | grep -vx segment.json)" ]] || { echo "e2: $OUT exists and is not empty; never overwrite raw data" >&2; exit 2; }
mkdir -p "$OUT"
place_image

PIDS=()
HOLD_PID=""
# The emulator writes its summary on SIGINT; the server controller stops
# the running trial's server (SIGTERM: the example server ignores SIGINT)
# and closes server.csv on SIGTERM.
# A remote ground (GROUND): one ssh process running orchestrator.e2_ground there, fed the VCP lines
# (tail -F of vcp.live through a FIFO); closing that feed stops it, then its files are copied back.
TAIL_PID="" FIFO="" RDIR=""
# GROUND_RC: how the ground half ended (2026-11-16, the ruling: it is no longer ignored). Laptop: the
# emulator's exit status, 6 if it did not stop within 10 s of SIGINT and was killed (no link summary). Remote: ssh's,
# i.e. orchestrator.e2_ground's (5 link fault, 6 emulator killed), 7 if it did not stop within 60 s of its feed's EOF.
GROUND_RC=0
stop_ground() {
  [[ ${#PIDS[@]} -gt 0 ]] || return 0
  if [[ "$GROUND" == laptop ]]; then
    kill -INT "${PIDS[1]}" 2>/dev/null || true
    for _ in $(seq 100); do alive "${PIDS[1]}" || break; sleep 0.1; done
    if alive "${PIDS[1]}"; then
      kill -KILL "${PIDS[1]}" 2>/dev/null || true; wait "${PIDS[1]}" 2>/dev/null || true; GROUND_RC=6
      echo "e2: the emulator did not stop within 10 s of SIGINT; killed (no link summary)" >&2
    else
      wait "${PIDS[1]}" 2>/dev/null && GROUND_RC=0 || GROUND_RC=$?
    fi
    kill -TERM "${PIDS[0]}" 2>/dev/null || true
    wait "${PIDS[0]}" 2>/dev/null || true
  else
    [[ -n "$TAIL_PID" ]] && { kill "$TAIL_PID" 2>/dev/null || true; wait "$TAIL_PID" 2>/dev/null || true; TAIL_PID=""; }
    for _ in $(seq 600); do alive "${PIDS[0]}" || break; sleep 0.1; done  # e2_ground stops on EOF
    if alive "${PIDS[0]}"; then
      kill -TERM "${PIDS[0]}" 2>/dev/null || true; wait "${PIDS[0]}" 2>/dev/null || true; GROUND_RC=7
      echo "e2: the ground half did not stop within 60 s of its feed's end; ssh stopped" >&2
    else
      wait "${PIDS[0]}" 2>/dev/null && GROUND_RC=0 || GROUND_RC=$?
    fi
    rm -f "$FIFO"
    rsync -a --exclude client.log "$GHOST:$GREPO/$RDIR/" "$OUT/" \
      || echo "e2: copying the ground's files from $GHOST:$GREPO/$RDIR failed" >&2
  fi
  PIDS=()
}
# An exited child stays a zombie until bash reaps it, and kill -0 still
# succeeds on a zombie: alive means present and not in state Z.
alive() { [[ -r /proc/$1/status ]] && ! grep -q '^State:[[:space:]]*Z' "/proc/$1/status" 2>/dev/null; }
cleanup() {
  stop_ground
  [[ -n "$HOLD_PID" ]] && { kill "$HOLD_PID" 2>/dev/null; wait "$HOLD_PID" 2>/dev/null || true; HOLD_PID=""; }
  return 0
}
trap cleanup EXIT

# Power first (the MCU runs from the PPK2's VOUT), then the ground side, then the board.
ENERGY="${ENERGY:-0}"; POWER_ARGS=()
if [[ "$ENERGY" == 1 ]]; then
  "$PY" -m orchestrator.energy record --ppk2 "$PPK2_PORT" --out-dir "$OUT" >"$OUT/energy_record.log" 2>&1 & HOLD_PID=$!
  POWER_ARGS=(--power-cycle-pid "$HOLD_PID" --power-mark "$OUT/power_on.json")
else
  "$PY" -m orchestrator.energy hold --ppk2 "$PPK2_PORT" >/dev/null & HOLD_PID=$!
fi
sleep 1.5
LIVE="$OUT/vcp.live"; : >"$LIVE"
if [[ "$GROUND" == laptop ]]; then
  "$PY" -m orchestrator.e2_servers --live "$LIVE" --cell "$CELL" --port "$SERVER_PORT" --mtu "$MTU" --cookie "$COOKIE" \
      --trials "$TRIALS" --out-dir "$OUT" --timeout "$((TIMEOUT + 60))" --server "$SERVER" --rto-ms "$SERVER_RTO_MS" \
      --retrans-rn "$SERVER_RETRANS_RN" --seed "$SEED" --first-trial "$FIRST_TRIAL" $HOLD $E4ARGS >"$OUT/servers.log" 2>&1 & PIDS+=($!)
  "$PY" -m emulator --profile "$PROFILE" --seed "$LINK_SEED" --serial "$FTDI_TTY" --baud "$BAUD" \
      --udp-bind "127.0.0.1:$BRIDGE_PORT" --udp-peer "127.0.0.1:$SERVER_PORT" --log "$OUT/link.csv" "${RTO_ARGS[@]}" \
      "${PHASE_ARGS[@]}" $PREAMBLE $PASSARGS >"$OUT/emulator.log" 2>&1 & PIDS+=($!)
  EMU_PID="${PIDS[1]}" EMU_LOG="$OUT/emulator.log"
  sleep 1.5
  for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null || { echo "e2: server controller or emulator exited early; see $OUT/servers.log, $OUT/emulator.log" >&2; exit 1; }; done
  GROUND_CMDS=(--command "python -m orchestrator.e2_servers --live vcp.live --cell $CELL --port $SERVER_PORT --mtu $MTU --cookie $COOKIE --trials $TRIALS --server $SERVER --rto-ms $SERVER_RTO_MS --retrans-rn $SERVER_RETRANS_RN --seed $SEED --first-trial $FIRST_TRIAL $HOLD $E4ARGS"
               --command "python -m emulator --profile $PROFILE --seed $LINK_SEED --serial $FTDI_TTY --baud $BAUD --udp-bind 127.0.0.1:$BRIDGE_PORT --udp-peer 127.0.0.1:$SERVER_PORT --log link.csv ${RTO_ARGS[*]} ${PHASE_ARGS[*]} $PREAMBLE $PASSARGS")
else
  RDIR="runs/e2_ground/$(basename "$OUT")"
  REMOTE="cd $GREPO && rm -rf $RDIR && exec .venv/bin/python -m orchestrator.e2_ground --serial $RFTDI --baud $BAUD $PREAMBLE \
--cell $CELL --profile $PROFILE --trials $TRIALS --mtu $MTU --out-dir $RDIR --seed $SEED --link-seed $LINK_SEED \
--cookie $COOKIE --timeout $((TIMEOUT + 60)) --rto-ms $RTO_MS --server-rto-ms $SERVER_RTO_MS --retrans-rn $SERVER_RETRANS_RN \
--server $SERVER --first-trial $FIRST_TRIAL $HOLD $E4ARGS $([[ $ALLOW_RTO_COLLAPSE == 1 ]] && echo --allow-rto-collapse || true) \
${FLIGHT_ARGS[*]} ${PHASE_ARGS[*]} ${E4_RESUME_GAP_S:+--pass-gap-s $E4_RESUME_GAP_S}"
  FIFO="$ROOT/runs/.e2_ground_$$.fifo"; rm -f "$FIFO"; mkfifo "$FIFO"
  ssh -o BatchMode=yes "$GHOST" "$REMOTE" <"$FIFO" >"$OUT/ground.log" 2>&1 & PIDS+=($!)
  tail -n +1 -F "$LIVE" >"$FIFO" 2>/dev/null & TAIL_PID=$!
  EMU_PID="${PIDS[0]}" EMU_LOG="$OUT/ground.log"
  for _ in $(seq 300); do grep -q '^e2_ground: ready' "$OUT/ground.log" 2>/dev/null && break; alive "${PIDS[0]}" || break; sleep 0.1; done
  grep -q '^e2_ground: ready' "$OUT/ground.log" 2>/dev/null \
    || { echo "e2: the ground half on $GROUND did not start; see $OUT/ground.log" >&2; exit 1; }
  GROUND_CMDS=(--command "ssh $GHOST '$REMOTE'"
               --note "ground $GROUND: emulator and server on $GHOST ($RFTDI), their command lines as run there in ground.json; VCP lines fed over ssh (tail -F vcp.live); pre-run check and 50-ping summary in ground_check.json")
fi

RC=0
CAPTURE_CMD="python -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --adapter-serial $STLINK_SERIAL --image $ELF --tty $VCP_TTY --baud 115200 --after '#end,' --until '\\n' --timeout $TIMEOUT"
"$PY" -m orchestrator.capture --cfg interface/stlink.cfg --cfg target/stm32l5x.cfg --adapter-serial "$STLINK_SERIAL" \
    --image "$ELF" --tty "$VCP_TTY" --baud 115200 --after '#end,' --until $'\n' --timeout "$TIMEOUT" \
    --out "$OUT/vcp.log" --flash-log "$OUT/openocd.log" --live "$LIVE" "${POWER_ARGS[@]}" & CAP_PID=$!
# Link fault: the emulator runs until we stop it, so if it exits first the
# link is gone (the FTDI was lost, stage 10b) and every later trial would
# fail over a dead link. Stop the capture at once; e2_capture then keeps only
# the trials whose link record closed, and a campaign resumes at the next one.
LINK_FAULT=0
while alive "$CAP_PID"; do
  if ! alive "$EMU_PID" || grep -q '^Traceback' "$EMU_LOG" 2>/dev/null; then
    LINK_FAULT=1
    echo "e2: emulator exited during the capture (link fault; see $EMU_LOG): stopping the capture" >&2
    # SIGTERM, not SIGINT: bash starts background jobs with SIGINT ignored.
    kill -TERM "$CAP_PID" 2>/dev/null || true
    break
  fi
  sleep 0.5
done
wait "$CAP_PID" || RC=$?
[[ $LINK_FAULT -eq 1 && $RC -eq 0 ]] && RC=5

# Stop the emulator (SIGINT: it writes its summary) and the server; keep the power for the manifest probe.
stop_ground
GROUND_ARGS=(--ground "$GROUND")
if [[ -n "$GSNAP" ]]; then
  "$PY" -m orchestrator.ground_check --ground "$GROUND" --after "$GSNAP" || echo "e2: ground $GROUND: end-of-run state not read" >&2
  cp "$GSNAP" "$OUT/ground_check.json"
  GROUND_ARGS=(--ground-json "$OUT/ground_check.json")
fi
# The live file is a byte-for-byte prefix of vcp.log; it is the log when the capture was stopped.
[[ -s "$OUT/vcp.log" || ! -s "$LIVE" ]] || cp "$LIVE" "$OUT/vcp.log"
rm -f "$LIVE"

# A ground fault (orchestrator.e2_capture.ground_fault): the ground half exited non-zero or left no link summary,
# with no link fault already. Treated as a link fault: the trials without a closed link record are dropped, a
# campaign segment is kept as partial and the run resumes at its next trial; never a silent success.
GROUND_WHY="$("$PY" -c "import sys; from orchestrator.e2_capture import ground_fault; print(ground_fault(*sys.argv[1:4]) or '')" \
    "$GROUND_RC" "$LINK_FAULT" "$OUT/link.csv.meta.json")"
GROUND_FAULT=0
if [[ -n "$GROUND_WHY" ]]; then
  GROUND_FAULT=1
  echo "e2: ground fault: $GROUND_WHY" >&2
  [[ $RC -eq 0 ]] && RC=6
fi
FAULT_TXT=""
[[ $LINK_FAULT -eq 1 ]] && FAULT_TXT=", link fault: trials without a closed link record dropped"
[[ $GROUND_FAULT -eq 1 ]] && FAULT_TXT=", ground fault ($GROUND_WHY): trials without a closed link record dropped"
PRC=0
"$PY" -m orchestrator.e2_capture --log "$OUT/vcp.log" --run-dir "$OUT" --profile "$PROFILE" --link-seed "$LINK_SEED" --cookie "$COOKIE" \
    --clock-hz "$CLK_HZ" --elf "$OUT/$RUN_ELF" --map "$OUT/$(basename "${ELF%.elf}.map")" --trials "$ROWS_DUE" \
    --server-log "$OUT/server.csv" --tags "$TAGS" $([[ $LINK_FAULT -eq 1 || $GROUND_FAULT -eq 1 ]] && echo --link-fault) || PRC=$?
ENERGY_ARGS=(); ERC=0
if [[ "$ENERGY" == 1 ]]; then
  # End the recording (ppk2.json; VOUT stays on for the manifest's probe), then join pulses to trials.
  kill -USR2 "$HOLD_PID" 2>/dev/null || true
  for _ in $(seq 100); do [[ -s "$OUT/ppk2.json" ]] && break; sleep 0.1; done
  "$PY" -m orchestrator.e2_energy --run-dir "$OUT" || ERC=$?
  ENERGY_ARGS=(--energy "$OUT/ppk2.json" --note "ENERGY=1: PPK2 recorded for the whole run (orchestrator.energy record, power cycle after flashing), joined by orchestrator.e2_energy (exit $ERC): e2_energy.csv, e2_energy.json; ppk2_raw.bin git-ignored")
fi

# A run is valid when the capture ended at #end with one row per trial;
# anything else (timeout, partial log) is kept but not summarised.
VALID=(--valid true --valid-reason "complete: #end and $ROWS_DUE rows (trials $FIRST_TRIAL..$((TRIALS - 1)))")
ROWS_GOT=$(( $(wc -l <"$OUT/e2.csv" 2>/dev/null || echo 1) - 1 ))
if [[ $RC -ne 0 || $PRC -ne 0 ]]; then
  if [[ -n "$CAMPAIGN_JSON" ]]; then
    # A campaign segment: its rows are complete trials; the run resumes at the next one (orchestrator/run.py).
    VALID=(--valid true --valid-reason "campaign segment, partial: $ROWS_GOT of $ROWS_DUE rows (capture exit $RC, e2_capture exit $PRC$FAULT_TXT); the run continues in its next segment")
  else
    VALID=(--valid false --valid-reason "incomplete: capture exit $RC, e2_capture exit $PRC$FAULT_TXT (rows: $ROWS_GOT of $ROWS_DUE)")
  fi
fi
# Trials whose server was not ready before their first datagram (e2.csv server_late; the ruling, 2026-11-16
# 23:39Z): named in the validity note, never kept silently; their durations are excluded from the primary statistics.
LATE="$("$PY" -c "import json,sys; m=json.load(open(sys.argv[1])).get('server_margin') or {}; f=m.get('flagged_trials') or []; print(f'{len(f)} trial(s) ({\", \".join(f)}), min margin {m.get(\"min_ms\")} ms' if f else '')" "$OUT/e2.json" 2>/dev/null || true)"
[[ -n "$LATE" ]] && VALID[3]="${VALID[3]}; server late (ready after or less than 100 ms before the trial's first datagram) on $LATE"
# The passes the emulator ran must be the ones asked for (E4 resume, 2026-11-03: the remote ground's line once lacked
# the pass option, which would have run the resume arm single-pass without an error; the ground's review).
PASS_WHY="$("$PY" -c "import sys; from orchestrator.e2_capture import passes_mismatch; print(passes_mismatch(sys.argv[1], sys.argv[2] or None) or '')" \
    "$OUT/link.csv.meta.json" "${E4_RESUME_GAP_S:-}")"
[[ -n "$PASS_WHY" ]] && VALID=(--valid false --valid-reason "link passes: $PASS_WHY")
# ... and the profile, with its framing (stage 18: a CCSDS framing profile run on a ground whose emulator lacks
# the layer, or with another copy of the profile, would measure another link).
FRAMING_WHY="$("$PY" -c "import sys; from orchestrator.e2_capture import framing_mismatch; print(framing_mismatch(sys.argv[1], sys.argv[2]) or '')" \
    "$OUT/link.csv.meta.json" "$PROFILE")"
[[ -n "$FRAMING_WHY" ]] && VALID=(--valid false --valid-reason "link profile: $FRAMING_WHY")
[[ -n "$CAMPAIGN_JSON" ]] && VALID+=(--campaign-json "$CAMPAIGN_JSON")
archive_ignored || exit 1
"$PY" -m orchestrator.manifest --run-dir "$OUT" --board "$BOARD" --clock-hz 110000000 \
    --clock-note "CLOCK=nominal: HSI16 -> PLL 110 MHz, range 0, 5 WS (firmware/l552zeq/platform.c)" \
    --clock-check "$CLOCKCHECK" --impl "$KECCAK_IMPL" --image "$ELF" --lib wolfssl=libs/wolfssl "${VEND[@]}" "${ARCHIVE_ARGS[@]}" --adapter-serial "$STLINK_SERIAL" \
    --flags "$FLAGS" "${VALID[@]}" "${ENERGY_ARGS[@]}" "${GROUND_ARGS[@]}" \
    --command "make -C firmware/e2_client ${MAKEARGS[*]}" \
    "${GROUND_CMDS[@]}" \
    --command "$CAPTURE_CMD" \
    --seed "client $SEED (+ trial), server $SEED (+ trial, own server), link $LINK_SEED (reseeded per trial: seed:trial)" --iterations "$TRIALS" \
    --note "E2 spike (stage 8/8b/8c/9) cell $CELL, profile $PROFILE, CRYPTO=$CRYPTO, cookie $COOKIE, MTU $MTU, USART2 $BAUD 8N1 SLIP via FTDI (${FTDI_TTY:-$RFTDI on $GROUND}); VCP $VCP_TTY; ground $GROUND" \
    --note "client RTO_MS=$RTO_MS (wolfSSL_dtls_set_timeout_init), RETRANS_RN=$RETRANS_RN (DTLS13_RETRANS_RN_SIZE), THROTTLE=$THROTTLE (DTLS13_MIN_RTX_INTERVAL, user_settings.h), APP_TIMEOUT_MS=$APP_TIMEOUT_MS, app retries 3 at RTO, trials $FIRST_TRIAL..$((TRIALS - 1)) of $TRIALS; server: $SERVER_NOTE; one process per trial${TAGS:+; tags: $TAGS}" \
    --note "emulator trial phase: $(grep -o 'trial phase [^,]*' "$OUT/emulator.log" | head -1 | cut -d' ' -f3) (emulator/trials.py; link_trials.csv); SLIP frames carry a CRC-16 both ways" \
    --note "certificates: data/certs/test (TEST ONLY), SHA256SUMS $(sha256sum data/certs/test/SHA256SUMS | cut -c1-16)" \
    --note "capture exit status $RC, e2_capture exit status $PRC$([[ $RC -ne 0 || $PRC -ne 0 ]] && echo ': FAILED or partial')"
cleanup
echo "e2: $OUT"
[[ $RC -ne 0 ]] && exit "$RC"
exit "$PRC"
