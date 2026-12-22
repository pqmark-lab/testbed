#!/usr/bin/env bash
# Paper 1, P-3 (2026-12-02): the two host reproductions at 85230a61, five runs each, under the rig lock.
set -uo pipefail
W=$HOME/PQC_testbed_p3; M=$HOME/PQC_testbed; OUT=$M/runs/p3; PY=$M/.venv/bin/python
mkdir -p "$OUT"
cd "$W"
echo "p3: start $(date -u +%FT%TZ) at $(git rev-parse --short=12 HEAD)"
for i in 1 2 3 4 5; do
  d="$OUT/loop2400/$i"; rm -rf "$d"; mkdir -p "$d"
  "$PY" -m orchestrator.e2_host --cell a --profile "$M/docs/wolfssl_ack_loop_2400.yaml" --trials 1 --mtu 256 \
      --seed "$i" --timeout 180 --allow-rto-collapse --client "$W/build/e2_client/host/e2_client_host_slip" --out "$d/client.log" > "$d/e2_host.out" 2>&1
  echo "loop2400 $i exit $? $(date -u +%T)"
done
# The lost-HelloRetryRequest case, as run in the first session (2026-12-02 05:00:01-05:10:45Z; restored here on
# 2026-12-02 after a review: this copy had kept only the loop case). The default client (rate limit on).
for i in 1 2 3 4 5; do
  d="$OUT/hrr/$i"; mkdir -p "$d"
  "$PY" -m orchestrator.e2_host --cell a --profile "$W/docs/wolfssl_hrr_loss.yaml" --trials 1 --mtu 256 \
      --seed "$i" --cookie off --timeout 240 --out "$d/client.log" > "$d/e2_host.out" 2>&1
  echo "hrr $i exit $? $(date -u +%T)"
done
echo "p3: end $(date -u +%FT%TZ)"
