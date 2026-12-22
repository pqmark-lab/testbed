#!/usr/bin/env bash
# Paper 1's host reproductions, from any checkout of this repository, without a board (data/processed/e2/paper1_p3/
# README.md). Three cases, five runs each:
#   loop2400     the stock client with wolfSSL's resend rate limit compiled out (THROTTLE=off), 2,400 bit/s, no loss
#   loop2400_on  the same with the rate limit on (THROTTLE=on)
#   hrr          the lost HelloRetryRequest, cookie off, the first server datagram dropped
# Outcomes recorded in data/processed/e2/paper1_p3.csv: loop2400 is killed at its 180 s timeout, still in the
# handshake; loop2400_on completes in about 20.3 s; hrr fails with hs_fail -308 after about 127.15 s.
# Outcomes and error codes must match the recorded ones. Times are wall clock on this host and differ from the
# recorded ones by milliseconds (the link is emulated in real time); the script prints both and does not require
# them to be equal.
#
#   bash scripts/reproduce_host.sh [OUT]       # default runs/reproduce_host; about 25 minutes
#
# Needs: the C toolchain for the host builds (README.md "Toolchains"), the libs/ submodules, .venv.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-.venv/bin/python}
OUT=${1:-runs/reproduce_host}
mkdir -p "$OUT"

make -C ground/e2_server > "$OUT/build_server.log" 2>&1 \
  || { echo "reproduce_host: ground server build failed ($OUT/build_server.log)"; exit 1; }
for thr in off on; do
  make -C firmware/e2_client host THROTTLE=$thr > "$OUT/build_client_$thr.log" 2>&1 \
    || { echo "reproduce_host: client build THROTTLE=$thr failed ($OUT/build_client_$thr.log)"; exit 1; }
done

run_case() {  # name, then e2_host arguments
  local name=$1; shift
  for i in 1 2 3 4 5; do
    local d="$OUT/$name/$i"; rm -rf "$d"; mkdir -p "$d"
    "$PY" -m orchestrator.e2_host --cell a --trials 1 --mtu 256 --seed "$i" --out "$d/client.log" "$@" > "$d/e2_host.out" 2>&1
    echo "reproduce_host: $name $i exit $?"
  done
}
run_case loop2400 --profile docs/wolfssl_ack_loop_2400.yaml --timeout 180 --allow-rto-collapse \
  --client build/e2_client/host/e2_client_host_slip
run_case loop2400_on --profile docs/wolfssl_ack_loop_2400.yaml --timeout 180 --allow-rto-collapse \
  --client build/e2_client/host-thr/e2_client_host_slip
run_case hrr --profile docs/wolfssl_hrr_loss.yaml --cookie off --timeout 240

"$PY" -m orchestrator.paper1_p3 --src "$OUT" --out "$OUT/paper1_p3.csv" > /dev/null || exit 1
"$PY" - "$OUT/paper1_p3.csv" data/processed/e2/paper1_p3.csv <<'EOF'
import csv, sys
new = {(r["case"], r["run"]): r for r in csv.DictReader(open(sys.argv[1]))}
rec = {(r["case"], r["run"]): r for r in csv.DictReader(open(sys.argv[2]))}
bad = 0
print(f"{'case':12} {'run':>3}  {'outcome (here)':42} {'err':>5}  {'handshake s here / recorded':>28}")
for k in sorted(rec):
    a, b = new.get(k), rec[k]
    same = a is not None and (a["outcome"], a["err"]) == (b["outcome"], b["err"])
    bad += not same
    print(f"{k[0]:12} {k[1]:>3}  {(a or {}).get('outcome', 'missing'):42} {(a or {}).get('err', ''):>5}  "
          f"{(a or {}).get('handshake_s', ''):>12} / {b['handshake_s']:<12} {'' if same else 'DIFFERS'}")
print(f"reproduce_host: {len(rec) - bad} of {len(rec)} runs give the recorded outcome")
sys.exit(1 if bad else 0)
EOF
