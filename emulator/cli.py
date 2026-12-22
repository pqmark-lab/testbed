"""Command-line entry point: ``python -m emulator``.

Examples::

    # No hardware: in-process MCU and ground, 10 s of echo traffic
    python -m emulator --profile ot_serial --seed 1 --loop --duration 10 --log runs/ot.csv

    # Real link: FTDI serial port <-> ground station over UDP
    python -m emulator --profile leo_narrow --seed 1 --log data/raw/e2/run.csv \\
        --serial /dev/ttyUSB0 --baud 115200 --udp-bind 0.0.0.0:5000 --udp-peer 192.168.50.2:5000

    # The MCU side over TCP: a host client on another machine (docs/ground_station.md)
    python -m emulator --profile ideal --seed 1 --serial-listen 0.0.0.0:7000 \
        --udp-bind 127.0.0.1:5000 --udp-peer 127.0.0.1:11111
"""

from __future__ import annotations

import argparse
import signal
import sys
import threading
from datetime import datetime, timezone
from typing import Sequence

from .bridge import Bridge
from .endpoints import Endpoint, SerialEndpoint, TcpSlipEndpoint, UdpEndpoint, loopback_pair
from .framelog import FrameLog
from .profile import ProfileError, bundled_profiles, flight_collapse, load_profile, rto_collapse


def _host_port(text: str) -> tuple[str, int]:
    host, sep, port = text.rpartition(":")
    if not sep or not port.isdigit():
        raise argparse.ArgumentTypeError(f"expected HOST:PORT, got {text!r}")
    return host or "0.0.0.0", int(port)


def _flight(text: str) -> tuple[str, float, int]:
    side, _, rest = text.partition(":")
    rto, _, nbytes = rest.partition(":")
    if side not in ("client", "server") or not rto.isdigit() or not nbytes.isdigit():
        raise argparse.ArgumentTypeError(f"expected client|server:RTO_MS:BYTES, got {text!r}")
    return side, float(rto), int(nbytes)


def build_parser() -> argparse.ArgumentParser:
    """The argument parser (exposed for documentation and tests)."""
    p = argparse.ArgumentParser(
        prog="python -m emulator",
        description="Serial (SLIP) <-> UDP link emulator: delay, rate, MTU and Gilbert-Elliott loss per profile.")
    p.add_argument("--profile", required=True,
                   help=f"profile YAML path, or a bundled name: {', '.join(bundled_profiles())}")
    p.add_argument("--seed", type=int, required=True, help="seed for the loss model (recorded in the log)")
    p.add_argument("--log", help="per-frame CSV log path (a .meta.json sidecar is written next to it)")
    p.add_argument("--duration", type=float, help="stop after this many seconds (a pass also ends on its own)")
    p.add_argument("--trial-phase", metavar="MODE",
                   help="what a trial marker from the MCU does (emulator/trials.py): restart (pass phase 0, "
                        "the default unless the profile sets trial_phase), seeded (phase drawn from seed and "
                        "trial index), SECONDS (fixed phase), or continuous (one pass from start, no reset)")
    p.add_argument("--passes", type=int, choices=(1, 2), default=1,
                   help="2: each trial gets a second pass, --pass-gap-s after its first closes, from phase 0 with "
                        "its own loss seed (seed:trial:2); no frame gets through in the gap (E4 resume). Default 1")
    p.add_argument("--pass-gap-s", type=float, metavar="S",
                   help="with --passes 2: the gap between the passes, s (a real LEO gap is ~90 min; collapsed)")
    rto = p.add_argument_group("retransmission-timer check")
    rto.add_argument("--rto-ms", type=float,
                     help="the DTLS initial retransmission timeout of the run; refuse the profile if one "
                          "datagram (MTU x 8 / slowest bitrate) takes more than RTO/2")
    rto.add_argument("--mtu", type=int, help="datagram size for the check (default: the profile's MTU)")
    rto.add_argument("--flight", type=_flight, action="append", default=[], metavar="SIDE:RTO_MS:BYTES",
                     help="report (not refuse) when SIDE's (client | server) largest flight of BYTES takes more "
                          "than its RTO at the slowest bitrate; tagged flight_collapse_SIDE in the log metadata")
    rto.add_argument("--allow-rto-collapse", action="store_true",
                     help="run anyway (the run is tagged allow_rto_collapse in the log metadata)")
    rto.add_argument("--check", action="store_true", help="only load the profile and run the check, then exit")
    mode = p.add_argument_group("loopback mode (no hardware)")
    mode.add_argument("--loop", action="store_true", help="use in-process endpoints and echo traffic")
    mode.add_argument("--loop-frame-bytes", type=int, default=64, help="demo frame size (default 64)")
    mode.add_argument("--loop-interval", type=float, default=0.1, help="demo send interval in s (default 0.1)")
    hw = p.add_argument_group("hardware mode")
    hw.add_argument("--serial", help="MCU serial port, e.g. /dev/ttyUSB0")
    hw.add_argument("--baud", type=int, default=115200, help="serial baud rate (default 115200)")
    hw.add_argument("--wake-preamble-ms", type=float, metavar="MS",
                    help="send one SLIP END before a frame to the MCU that follows >= MS without a write "
                         "(a client asleep with its UART clock off: IDLE=stop1lp); default none")
    hw.add_argument("--serial-listen", type=_host_port, metavar="HOST:PORT",
                    help="instead of --serial: SLIP over TCP, one client accepted on HOST:PORT (a host client "
                         "on another machine); prints 'emulator: listening on HOST:PORT' and waits for it")
    hw.add_argument("--udp-bind", type=_host_port, default=("0.0.0.0", 5000), help="local HOST:PORT (default 0.0.0.0:5000)")
    hw.add_argument("--udp-peer", type=_host_port, help="ground station HOST:PORT")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    """Run the bridge; return the process exit code."""
    args = build_parser().parse_args(argv)
    try:
        profile = load_profile(args.profile)
    except ProfileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.trial_phase is not None:
        from .trials import parse_mode

        try:
            args.trial_phase = parse_mode(args.trial_phase)
        except ValueError as exc:
            print(f"error: --trial-phase: {exc}", file=sys.stderr)
            return 2
    if args.passes == 2 and (not profile.is_pass or args.pass_gap_s is None or args.pass_gap_s < 0
                             or args.trial_phase == "continuous"):
        print("error: --passes 2 needs a pass profile, --pass-gap-s >= 0 and a trial phase other than continuous",
              file=sys.stderr)
        return 2
    if args.passes == 2 and profile.framing is not None:
        print("error: --passes 2 is not available with a framing profile", file=sys.stderr)
        return 2
    if args.passes == 1 and args.pass_gap_s is not None:
        print("error: --pass-gap-s is for --passes 2", file=sys.stderr)
        return 2
    collapse = rto_collapse(profile, args.rto_ms, args.mtu) if args.rto_ms is not None else None
    if collapse is not None:
        if not args.allow_rto_collapse:
            print(f"error: {collapse}; tag the run allow_rto_collapse (--allow-rto-collapse) to run it anyway",
                  file=sys.stderr)
            return 2
        print(f"emulator: allow_rto_collapse: {collapse}", flush=True)
    flights = []
    for side, rto_ms, nbytes in args.flight:
        why = flight_collapse(profile, rto_ms, nbytes, side)
        flights.append({"side": side, "rto_ms": rto_ms, "flight_bytes": nbytes,
                        "flight_ms": round(nbytes * 8 / profile.min_rate_bps * 1000.0, 1), "collapse": why is not None})
        if why is not None:
            print(f"emulator: flight_collapse_{side}: {why}", flush=True)
    if args.check:
        print(f"emulator: profile {profile.name} ok"
              + (f" for RTO {args.rto_ms:g} ms" if args.rto_ms is not None else "")
              + (" (allow_rto_collapse)" if collapse is not None else ""))
        return 0
    if not args.loop and ((args.serial is None) == (args.serial_listen is None) or args.udp_peer is None):
        print("error: give --loop, or --udp-peer and one of --serial, --serial-listen", file=sys.stderr)
        return 2
    if args.loop and args.duration is None and not profile.is_pass:
        args.duration = 10.0

    demo = None
    if args.loop:
        from .demo import LoopbackDemo

        bridge_mcu, mcu = loopback_pair()
        bridge_gnd, ground = loopback_pair()
        mcu_ep: Endpoint = bridge_mcu
        gnd_ep: Endpoint = bridge_gnd
        demo = LoopbackDemo(mcu, ground, frame_bytes=args.loop_frame_bytes, interval_s=args.loop_interval)
    elif args.serial_listen is not None:
        tcp = TcpSlipEndpoint(args.serial_listen)
        gnd_ep = UdpEndpoint(args.udp_bind, args.udp_peer)
        host, port = tcp.local_address
        print(f"emulator: listening on {host}:{port}", flush=True)
        try:
            peer = tcp.accept()
        except KeyboardInterrupt:
            tcp.close()
            gnd_ep.close()
            return 1
        print(f"emulator: client {peer[0]}:{peer[1]}", flush=True)
        mcu_ep = tcp
    else:
        mcu_ep = SerialEndpoint(args.serial, args.baud, wake_preamble_ms=args.wake_preamble_ms)
        gnd_ep = UdpEndpoint(args.udp_bind, args.udp_peer)

    log = FrameLog(args.log) if args.log else None
    bridge = Bridge(profile, mcu_ep, gnd_ep, seed=args.seed, log=log, duration_s=args.duration,
                    trial_phase=args.trial_phase, passes=args.passes, pass_gap_s=args.pass_gap_s)
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, lambda *_: bridge.stop())
    started = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    print(f"emulator: profile {profile.name} ({'pass' if profile.is_pass else 'continuous'}), "
          f"seed {args.seed}, trial phase {bridge.trial_phase}, "
          + (f"2 passes per trial, gap {args.pass_gap_s:g} s (collapsed), " if args.passes == 2 else "") +
          f"{'loopback' if args.loop else 'tcp<->udp' if args.serial_listen else 'serial<->udp'}",
          flush=True)
    if demo is not None:
        demo.start()
    try:
        summary = bridge.run()
    finally:
        demo_result = demo.stop() if demo is not None else None
        mcu_ep.close()
        gnd_ep.close()
    print(summary.format())
    if demo_result is not None:
        print(demo_result.format())
    if log is not None:
        log.write_meta({
            "started_utc": started,
            "argv": list(sys.argv[1:] if argv is None else argv),
            "mode": "loopback" if args.loop else "tcp_udp" if args.serial_listen else "serial_udp",
            "profile_name": profile.name,
            "profile_path": profile.source_path,
            "profile_sha256": profile.source_sha256,
            "seed": args.seed,
            "trial_phase": bridge.trial_phase,
            "trials_log": bridge.trials_log_path.name if bridge.trials_log_path is not None else None,
            "rto_ms": args.rto_ms,
            "rto_check_mtu": args.mtu,
            "flight_check": flights,
            "tags": (["allow_rto_collapse"] if collapse is not None else [])
                    + [f"flight_collapse_{f['side']}" for f in flights if f["collapse"]],
            "summary": summary.as_dict(),
            "wake_preamble_ms": args.wake_preamble_ms,
            "wake_preambles": getattr(mcu_ep, "wake_preambles", None),
            "wake_preamble_gap_s": getattr(mcu_ep, "WAKE_GAP_S", None) if args.wake_preamble_ms is not None else None,
            # a framing profile only (emulator/ccsds.py), so every other run's meta is unchanged
            **({"framing": {**__import__("dataclasses").asdict(profile.framing),
                            "tc_data_bytes": profile.framing.tc_data_bytes,
                            "tm_data_bytes": profile.framing.tm_data_bytes,
                            "loss_streams": {"tc_frames": "SeedSequence([seed, trial]) child 1 (as ground -> MCU)",
                                             "tm_data_frames": "child 0 (as MCU -> ground)",
                                             "tm_idle_frames": "child 2"}}} if profile.framing is not None else {}),
            # --passes 2 only, so a one-pass run's meta is unchanged
            **({"passes": 2, "pass_gap_s": args.pass_gap_s, "pass2_loss_seed": "seed:trial:2",
                "pass_gap_note": f"the gap between a trial's two passes collapsed to {args.pass_gap_s:g} s "
                                 "(a real LEO gap is ~90 min); no frame crosses it"} if args.passes == 2 else {}),
        })
        print(f"log: {log.path} (+ {log.meta_path.name}, {log.path.stem}_trials.csv)")
    return 0
