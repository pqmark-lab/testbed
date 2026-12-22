"""Link emulator for the PQC testbed.

Bridges SLIP-framed packets on a serial port (the MCU) to UDP datagrams (the
ground station) and back, applying a link profile to every frame in each
direction: fixed one-way delay, data rate with queueing, MTU drop and a
seeded Gilbert-Elliott loss model, optionally varying over a satellite pass.

Typical use::

    from emulator import Bridge, FrameLog, load_profile, loopback_pair

    profile = load_profile("ot_serial")
    bridge_mcu, mcu = loopback_pair()
    bridge_gnd, ground = loopback_pair()
    bridge = Bridge(profile, bridge_mcu, bridge_gnd, seed=1,
                    log=FrameLog("run.csv"), duration_s=5)
    summary = bridge.run()      # blocks; drive `mcu` / `ground` from other threads

Command line: ``python -m emulator --help``.
"""

from __future__ import annotations

__version__ = "0.2.0"

from .bridge import Bridge, BridgeSummary, DirectionStats
from .endpoints import Endpoint, LoopbackEndpoint, SerialEndpoint, TcpSlipEndpoint, UdpEndpoint, loopback_pair
from .framelog import CSV_COLUMNS, FrameLog
from .link import Action, Direction, FrameDecision, LinkDirection
from .loss import GilbertElliott, direction_rngs
from .profile import (
    PROFILES_DIR,
    Breakpoint,
    GilbertElliottParams,
    LinkProfile,
    LinkState,
    ProfileError,
    bundled_profiles,
    load_profile,
    profile_from_dict,
)
from .slip import SlipDecoder, encode as slip_encode
from .trials import TRIAL_COLUMNS, Marker, encode_marker, parse_marker

__all__ = [
    "Action",
    "Breakpoint",
    "Bridge",
    "BridgeSummary",
    "CSV_COLUMNS",
    "Direction",
    "DirectionStats",
    "Endpoint",
    "FrameDecision",
    "FrameLog",
    "GilbertElliott",
    "GilbertElliottParams",
    "LinkDirection",
    "LinkProfile",
    "LinkState",
    "LoopbackEndpoint",
    "PROFILES_DIR",
    "ProfileError",
    "SerialEndpoint",
    "TRIAL_COLUMNS",
    "Marker",
    "encode_marker",
    "parse_marker",
    "SlipDecoder",
    "TcpSlipEndpoint",
    "UdpEndpoint",
    "__version__",
    "bundled_profiles",
    "direction_rngs",
    "load_profile",
    "loopback_pair",
    "profile_from_dict",
    "slip_encode",
]
