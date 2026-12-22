#!/usr/bin/env bash
# scripts/e2_server.sh
#
# wolfSSL's example server (libs/wolfssl/examples/server, unmodified),
# built natively in WSL out of tree with the client's feature set, run in
# DTLS 1.3 echo mode for one cell of the stage 8 matrix. Since stage 9
# the E2 ground server is ground/e2_server; this one stays for regression
# comparisons (e2_run.sh SERVER=example) and for the host tests.
#
#   bash scripts/e2_server.sh build                       configure + build into build/wolfssl-host/
#   bash scripts/e2_server.sh run <cell> [port] [mtu] [cookie]   serve cell a..h (defaults: 11111, 1400, on)
#   bash scripts/e2_server.sh args <cell> [port] [mtu] [cookie]  print the server command line only
#
# Cells (certificates: data/certs/test/, TEST ONLY):
#   a  --pqc X25519MLKEM768, ECDSA P-256 leaf     d  --pqc ML_KEM_768, P-256
#   b  --pqc X25519MLKEM768, ML-DSA-44 leaf       e  -s (PSK) --pqc X25519MLKEM768
#   c  --pqc X25519MLKEM768, ML-DSA-65 leaf       f  P-256, the client offers X25519 only
#   g  -s (PSK) --pqc ML_KEM_768                  h  --pqc ML_KEM_768, ML-DSA-44 leaf
# Every cell: -u -v 4 (DTLS 1.3), -l TLS13-AES256-GCM-SHA384 (the client's only
# suite; without -l the server takes TLS13-AES128-GCM-SHA256 alone in PSK
# mode), -d (no client certificate), -e (echo),
# -i (accept connections until killed), -b (bind any). cookie = on (default:
# the example server's DTLS 1.3 HelloRetryRequest cookie exchange) or off
# (-J n: wolfSSL_disable_hrr_cookie(), so the first ClientHello is answered
# directly when it carries a usable key share). The MTU goes in -u's
# argument (WOLFSSL_DTLS_MTU build).
#
# The example server must run from the wolfSSL tree (it checks for its
# certs/ directory), so certificate paths are absolute.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WOLF="$ROOT/libs/wolfssl"
BUILD="$ROOT/build/wolfssl-host"
CERTS="$ROOT/data/certs/test"

build() {
  mkdir -p "$(dirname "$BUILD")"  # a fresh checkout (CI) has no build/
  cmake -S "$WOLF" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=no \
    -DWOLFSSL_DTLS=yes -DWOLFSSL_TLS13=yes -DWOLFSSL_DTLS13=yes -DWOLFSSL_DTLS_MTU=yes \
    -DWOLFSSL_MLKEM=yes -DWOLFSSL_TLS_NO_MLKEM_STANDALONE=no -DWOLFSSL_PQC_HYBRIDS=yes \
    -DWOLFSSL_MLDSA=yes -DWOLFSSL_PSK=yes -DWOLFSSL_CURVE25519=yes -DWOLFSSL_ECC=yes \
    -DWOLFSSL_EXAMPLES=yes -DWOLFSSL_CRYPT_TESTS=yes \
    -DWOLFSSL_CERTGEN=yes -DWOLFSSL_KEYGEN=yes -DWOLFSSL_CERTEXT=yes \
    -DWOLFSSL_BASE64_ENCODE=yes >"$BUILD.cmake.log" 2>&1
  # BASE64_ENCODE: wolfSSL's default only where CMAKE_SYSTEM_PROCESSOR matches x86_64|AMD64|arm64, which
  # Linux on arm64 ("aarch64") does not; explicit, so the Pi ground's build has the laptop's options.h
  # (docs/ground_station.md). No effect on x86-64.
  cmake --build "$BUILD" -j"$(nproc)" >"$BUILD.build.log" 2>&1
  (cd "$WOLF" && "$BUILD/examples/server/server" -?) 2>&1 | sed -n 1p  # from the wolfSSL tree, or it exits 1 ("wolf root not found")
  echo "e2_server: built $BUILD/examples/server/server ($(git -C "$WOLF" describe --tags))"
}

args() {
  local cell="$1" port="${2:-11111}" mtu="${3:-1400}" cookie="${4:-on}"
  local base=(-u "$mtu" -v 4 -p "$port" -b -d -e -i -l TLS13-AES256-GCM-SHA384)
  case "$cookie" in
    on) ;;
    off) base+=(-J n) ;;
    *) echo "e2_server: cookie must be on or off, not '$cookie'" >&2; exit 2 ;;
  esac
  local p256=(-c "$CERTS/p256/server.pem" -k "$CERTS/p256/server-key.pem")
  case "$cell" in
    a) echo "${base[@]} --pqc X25519MLKEM768 ${p256[*]}" ;;
    b) echo "${base[@]} --pqc X25519MLKEM768 -c $CERTS/mldsa44/server.pem -k $CERTS/mldsa44/server-key.pem" ;;
    c) echo "${base[@]} --pqc X25519MLKEM768 -c $CERTS/mldsa65/server.pem -k $CERTS/mldsa65/server-key.pem" ;;
    d) echo "${base[@]} --pqc ML_KEM_768 ${p256[*]}" ;;
    e) echo "${base[@]} -s --pqc X25519MLKEM768" ;;
    f) echo "${base[@]} ${p256[*]}" ;;
    g) echo "${base[@]} -s --pqc ML_KEM_768" ;;
    h) echo "${base[@]} --pqc ML_KEM_768 -c $CERTS/mldsa44/server.pem -k $CERTS/mldsa44/server-key.pem" ;;
    *) echo "e2_server: unknown cell '$cell' (a..h)" >&2; exit 2 ;;
  esac
}

case "${1:-}" in
  build) build ;;
  args) shift; args "$@" ;;
  run)
    shift
    [ -x "$BUILD/examples/server/server" ] || { echo "e2_server: run '$0 build' first" >&2; exit 1; }
    read -r -a A <<<"$(args "$@")"
    cd "$WOLF"
    exec "$BUILD/examples/server/server" "${A[@]}"
    ;;
  *) sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
