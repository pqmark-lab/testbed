#!/usr/bin/env bash
# Host-only reproduction: wolfSSL's DTLS 1.3 client built with NO_ASN_TIME keeps
# resending its Finished on a slow link; the default build completes.
#
#   bash repro.sh [WORKDIR]
#
# Needs: git, cmake, a C compiler, python3 (standard library only), network
# access to github.com (or WOLFSSL_SRC=<a local wolfSSL checkout>).
# Builds wolfSSL v5.9.4-stable twice from the same source, the only difference
# being -DNO_ASN_TIME in the second build, and runs wolfSSL's own example
# client and server (DTLS 1.3, MTU 256, X25519MLKEM768, ECDSA P-256 server
# certificate from wolfSSL's certs/, TLS13-AES256-GCM-SHA384) through
# slowlink.py (beside this script), in two cases:
#   frame9: 9600 bit/s, 8 ms one way, 64 KiB queue, the 9th server-to-client
#           datagram dropped (an early record of the server's flight);
#   noloss: 2400 bit/s, 8 ms, 64 KiB queue, no loss.
# The server is always the default build. Each client gets TIMEOUT_S (120 s)
# before it is killed. One line per case: build, case, client exit status,
# elapsed seconds, datagrams up / down, client datagrams of the Finished's size.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-$PWD/wolfssl-dtls13-repro}"
TAG="${TAG:-v5.9.4-stable}"
TIMEOUT_S="${TIMEOUT_S:-120}"
SPORT="${SPORT:-11111}"
LPORT="${LPORT:-11112}"
mkdir -p "$WORK"
cd "$WORK"

if [[ ! -d wolfssl ]]; then
  git clone -q --branch "$TAG" --depth 1 "${WOLFSSL_SRC:-https://github.com/wolfSSL/wolfssl.git}" wolfssl
fi
echo "wolfSSL $(git -C wolfssl describe --tags --always) $(git -C wolfssl rev-parse HEAD)"

build() {  # build <name> <extra CFLAGS>
  [[ -x "build-$1/examples/client/client" ]] && return 0
  cmake -S wolfssl -B "build-$1" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=no \
    -DWOLFSSL_DTLS=yes -DWOLFSSL_TLS13=yes -DWOLFSSL_DTLS13=yes -DWOLFSSL_DTLS_MTU=yes \
    -DWOLFSSL_MLKEM=yes -DWOLFSSL_PQC_HYBRIDS=yes -DWOLFSSL_CURVE25519=yes -DWOLFSSL_ECC=yes \
    -DWOLFSSL_EXAMPLES=yes -DWOLFSSL_CRYPT_TESTS=no "-DCMAKE_C_FLAGS=$2" >"cmake-$1.log" 2>&1
  cmake --build "build-$1" -j"$(nproc)" --target client server >"build-$1.log" 2>&1
}
build default ""
build noasntime "-DNO_ASN_TIME"

run_case() {  # run_case <client build> <case>
  local b="$1" c="$2" link=("--rate" 9600 "--drop-down" 9)
  [[ "$c" == noloss ]] && link=("--rate" 2400)
  local out="$WORK/out/$b-$c"
  mkdir -p "$out"
  (cd wolfssl && exec "$WORK/build-default/examples/server/server" -u 256 -v 4 -p "$SPORT" -b -d -i \
      -l TLS13-AES256-GCM-SHA384 --pqc X25519MLKEM768 -c certs/server-ecc.pem -k certs/ecc-key.pem) \
      >"$out/server.log" 2>&1 &
  local spid=$!
  python3 "$HERE/slowlink.py" --listen "$LPORT" --server "$SPORT" --delay-ms 8 --queue-bytes 65536 \
      --duration $((TIMEOUT_S + 10)) --log "$out/link.csv" "${link[@]}" &
  local lpid=$!
  sleep 1
  local t0 rc=0
  t0=$(date +%s.%N)
  (cd wolfssl && exec timeout "$TIMEOUT_S" "$WORK/build-$b/examples/client/client" -u 256 -v 4 -h 127.0.0.1 \
      -p "$LPORT" -l TLS13-AES256-GCM-SHA384 --pqc X25519MLKEM768 -A certs/ca-ecc-cert.pem) \
      >"$out/client.log" 2>&1 || rc=$?
  local t1; t1=$(date +%s.%N)
  kill "$lpid" "$spid" 2>/dev/null || true
  wait "$lpid" "$spid" 2>/dev/null || true
  python3 - "$out/link.csv" "$b" "$c" "$rc" "$(echo "$t1 - $t0" | bc)" <<'EOF'
import csv, sys
from collections import Counter
rows = list(csv.DictReader(open(sys.argv[1])))
up = [r for r in rows if r["direction"] == "up"]
down = [r for r in rows if r["direction"] == "down"]
sizes = Counter(int(r["length"]) for r in up)
last = up[-1]["length"] if up else "-"
fin = sizes[int(last)] if up else 0
b, c, rc, el = sys.argv[2:6]
state = "ok" if rc == "0" else ("killed at timeout" if rc == "124" else f"exit {rc}")
print(f"{b:10} {c:7} client {state:18} {float(el):7.1f} s  up {len(up):5}  down {len(down):5}  "
      f"client datagrams of {last} B (its last size): {fin}")
EOF
}

for b in noasntime default; do
  for c in frame9 noloss; do
    run_case "$b" "$c"
  done
done
echo "logs: $WORK/out/<build>-<case>/{client,server}.log, link.csv"
