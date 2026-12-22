#!/usr/bin/env bash
# Host-only reproduction: a lost HelloRetryRequest (cookie off) is never
# recovered by wolfSSL's DTLS 1.3 client and server; the handshake fails
# after the client's whole retransmission chain. Independent of NO_ASN_TIME.
#
#   bash hrr_repro.sh [WORKDIR]
#
# Same builds as repro.sh (beside this script; it builds them if missing):
# wolfSSL v5.9.4-stable, default and -DNO_ASN_TIME. wolfSSL's CMake enables
# WOLFSSL_DTLS_CH_FRAG with ML-KEM and DTLS 1.3, so at MTU 256 the client's
# first ClientHello carries no key share and the server must answer with an
# HRR. slowlink.py: 9600 bit/s, 8 ms, 64 KiB queue, the first server-to-client
# datagram dropped. Cases: each client build against the default server with
# -J n (no HRR cookie); and the default client with the cookie on (control).
# Each client gets TIMEOUT_S (200 s). One line per case.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-$PWD/wolfssl-dtls13-repro}"
TIMEOUT_S="${TIMEOUT_S:-200}"
SPORT="${SPORT:-11111}"
LPORT="${LPORT:-11112}"
if [[ ! -x "$WORK/build-default/examples/client/client" || ! -x "$WORK/build-noasntime/examples/client/client" ]]; then
  echo "hrr_repro: building with repro.sh's steps first (TIMEOUT_S=1: its cases are skipped quickly)" >&2
  TIMEOUT_S=1 bash "$HERE/repro.sh" "$WORK" >/dev/null 2>&1 || true
fi
cd "$WORK"
echo "wolfSSL $(git -C wolfssl describe --tags --always) $(git -C wolfssl rev-parse HEAD)"

run_case() {  # run_case <client build> <cookie on|off>
  local b="$1" cookie="$2" out="$WORK/out-hrr/$1-cookie$2" srv=()
  [[ "$cookie" == off ]] && srv=(-J n)
  mkdir -p "$out"
  (cd wolfssl && exec "$WORK/build-default/examples/server/server" -u 256 -v 4 -p "$SPORT" -b -d -i "${srv[@]}" \
      -l TLS13-AES256-GCM-SHA384 --pqc X25519MLKEM768 -c certs/server-ecc.pem -k certs/ecc-key.pem) \
      >"$out/server.log" 2>&1 &
  local spid=$!
  python3 "$HERE/slowlink.py" --listen "$LPORT" --server "$SPORT" --rate 9600 --delay-ms 8 --queue-bytes 65536 \
      --drop-down 1 --duration $((TIMEOUT_S + 10)) --log "$out/link.csv" --payload-log "$out/payloads.csv" &
  local lpid=$!
  sleep 1
  local t0 t1 rc=0
  t0=$(date +%s.%N)
  (cd wolfssl && exec timeout "$TIMEOUT_S" "$WORK/build-$b/examples/client/client" -u 256 -v 4 -h 127.0.0.1 \
      -p "$LPORT" -l TLS13-AES256-GCM-SHA384 --pqc X25519MLKEM768 -A certs/ca-ecc-cert.pem) \
      >"$out/client.log" 2>&1 || rc=$?
  t1=$(date +%s.%N)
  kill "$lpid" "$spid" 2>/dev/null || true
  wait "$lpid" "$spid" 2>/dev/null || true
  python3 - "$out" "$b" "$cookie" "$rc" "$t0" "$t1" <<'PYEOF'
import csv, sys
from pathlib import Path
out, b, cookie, rc, t0, t1 = sys.argv[1:7]
rows = list(csv.DictReader(open(Path(out) / "link.csv")))
up = [r for r in rows if r["direction"] == "up"]
down = [r for r in rows if r["direction"] == "down"]
fwd_down = [int(r["length"]) for r in down if r["action"] == "forward"]
err = next((l.strip() for l in open(Path(out) / "client.log", errors="replace") if "error" in l.lower()), "")
state = "ok" if rc == "0" else ("killed at timeout" if rc == "124" else f"exit {rc}")
print(f"{b:10} cookie {cookie:3} client {state:17} {float(t1) - float(t0):6.1f} s  up {len(up):3} "
      f"({sum(int(r['length']) for r in up)} B)  down {len(down):3}, dropped {sum(r['action'] != 'forward' for r in down)}, "
      f"delivered sizes {fwd_down[:6]}{' ...' if len(fwd_down) > 6 else ''}  {err[:70]}")
PYEOF
}

run_case default off
run_case noasntime off
run_case default on
for c in default-cookieoff noasntime-cookieoff; do  # the server's reply to the resent ClientHello, decoded
  echo "== $c: records on the link (decode_dtls.py)"
  python3 "$HERE/decode_dtls.py" "$WORK/out-hrr/$c/payloads.csv"
done
echo "logs: $WORK/out-hrr/<build>-cookie<on|off>/{client,server}.log, link.csv, payloads.csv"
