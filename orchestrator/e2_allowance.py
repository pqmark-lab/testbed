"""The capture allowance of an E2 run, in seconds, for scripts/e2_run.sh (2026-10-25).

orchestrator.campaign.capture_allowance_s from the run's settings: the
longest measured trial for its profile, flight size, record-number window
and phase, or on a pass profile the pass left plus wolfSSL's give-up chain
and the app timeout, whichever is smaller, per trial.

    python -m orchestrator.e2_allowance --cell c --profile leo_narrow --phase 0 --mtu 256 \\
        --rto-ms 5000 --server-rto-ms 5000 --retrans-rn 3 --server-retrans-rn 3 --trials 30
"""

from __future__ import annotations

import argparse
import sys

from orchestrator import campaign


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cell", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--phase", type=float, default=0.0, help="pass phase, s (0 for restart, seeded or continuous)")
    ap.add_argument("--mtu", type=int, required=True)
    ap.add_argument("--cookie", default="on")
    ap.add_argument("--rto-ms", type=int, default=1000)
    ap.add_argument("--server-rto-ms", type=int)
    ap.add_argument("--retrans-rn", type=int, default=3)
    ap.add_argument("--server-retrans-rn", type=int)
    ap.add_argument("--app-timeout-ms", type=int, default=30000)
    ap.add_argument("--session-ms", type=int, default=0, help="E3 session length after the handshake (0: E2 trial)")
    ap.add_argument("--pass2-gap-s", type=float, help="E4 resume: a second pass per trial after this gap")
    ap.add_argument("--trials", type=int, required=True)
    a = ap.parse_args(argv)
    p = {"experiment": "e2", "cell": a.cell, "profile": a.profile, "pass_phase": a.phase, "mtu": a.mtu,
         "cookie": a.cookie, "client_rto_ms": a.rto_ms, "server_rto_ms": a.server_rto_ms or a.rto_ms,
         "client_retrans_rn": a.retrans_rn, "server_retrans_rn": a.server_retrans_rn or a.retrans_rn,
         "app_timeout_ms": a.app_timeout_ms, "trials": a.trials, "session_ms": a.session_ms,
         "e4_resume_gap_s": a.pass2_gap_s}
    print(campaign.capture_allowance_s(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
