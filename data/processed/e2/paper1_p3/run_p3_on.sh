#!/usr/bin/env bash
# Paper 1, P-3 / F4 (2026-12-02, the project 08:35Z (b)): the loop case with the rate limit on (THROTTLE=on host build), the same profile, seeds and timeout, at 85230a61, under the rig lock.
set -uo pipefail
W=$HOME/PQC_testbed_p3; M=$HOME/PQC_testbed; OUT=$M/runs/p3; PY=$M/.venv/bin/python
mkdir -p "$OUT"
cd "$W"
echo "p3: start $(date -u +%FT%TZ) at $(git rev-parse --short=12 HEAD)"
for i in 1 2 3 4 5; do
  d="$OUT/loop2400_on/$i"; rm -rf "$d"; mkdir -p "$d"
  "$PY" -m orchestrator.e2_host --cell a --profile "$M/docs/wolfssl_ack_loop_2400.yaml" --trials 1 --mtu 256 \
      --seed "$i" --timeout 180 --allow-rto-collapse --client "$W/build/e2_client/host-thr/e2_client_host_slip" --out "$d/client.log" > "$d/e2_host.out" 2>&1
  echo "loop2400_on $i exit $? $(date -u +%T)"
done
echo "p3: end $(date -u +%FT%TZ)"
