"""Link profiles: what the emulated link looks like at any moment.

A profile is a YAML file (see ``emulator/profiles/``) with this shape::

    name: ot_serial
    description: free text
    delay_ms: 50            # fixed one-way propagation delay
    rate_bps: 9600          # link data rate, bits per second
    mtu_bytes: 256          # larger frames are dropped, never fragmented
    queue_limit_bytes: 4096 # optional transmit buffer per direction (default: unbounded)
    gilbert_elliott:        # two-state loss model, evaluated per frame
      p_good_to_bad: 0.0
      p_bad_to_good: 1.0
      p_loss_good: 0.02
      p_loss_bad: 0.02
    pass:                   # optional: a time-limited, time-varying link
      duration_s: 480
      breakpoints:
        - {t_s: 0,   rate_bps: 2400, p_loss_good: 0.038, p_loss_bad: 0.5}
        - {t_s: 240, rate_bps: 9600, p_loss_good: 0.007, p_loss_bad: 0.15}

Breakpoints may also be written as lists ``[t_s, rate_bps, p_loss_good,
p_loss_bad]``. An optional fifth value (or ``delay_ms`` key) makes the delay
time-varying too; otherwise the top-level ``delay_ms`` applies throughout.
Values are linearly interpolated between breakpoints and held constant
before the first and after the last. Two breakpoints at the same ``t_s``
make a step: the later one wins from that instant on.

``queue_limit_bytes`` is the size of the transmit buffer in front of the
link, for each direction separately. A single integer applies to both
directions; a mapping ``{mcu_to_ground: N, ground_to_mcu: M}`` sets them
individually, and a direction left out of the mapping is unbounded. The
limit must be at least ``mtu_bytes``, otherwise a legal frame could never be
queued. Without the key, the queue is unbounded.

With a ``pass`` section the link closes at ``duration_s`` and the bridge
exits. Without one the link is continuous: the top-level ``rate_bps`` and
``p_loss_*`` values apply for as long as the bridge runs.

``trial_phase`` (optional, top level) is the profile's choice of what a
trial marker does (``emulator/trials.py``): ``restart`` (the default when
neither the profile nor ``--trial-phase`` says), ``seeded``, a phase in
seconds, or ``continuous`` for one pass from bridge start with no reset per
trial.
"""

from __future__ import annotations

import bisect
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: Direction names accepted as keys of ``queue_limit_bytes`` (values of :class:`emulator.Direction`).
DIRECTION_NAMES = ("mcu_to_ground", "ground_to_mcu")

#: Directory holding the bundled profiles.
PROFILES_DIR = Path(__file__).resolve().parent / "profiles"


class ProfileError(ValueError):
    """Raised when a profile file is missing a field or has an invalid value."""


@dataclass(frozen=True, slots=True)
class LinkState:
    """Link parameters in force at one instant."""

    rate_bytes_per_s: float
    delay_s: float
    p_loss_good: float
    p_loss_bad: float


@dataclass(frozen=True, slots=True)
class Breakpoint:
    """One point of a pass schedule (rate in bit/s, delay in ms)."""

    t_s: float
    rate_bps: float
    p_loss_good: float
    p_loss_bad: float
    delay_ms: float | None = None


@dataclass(frozen=True, slots=True)
class GilbertElliottParams:
    """Transition and per-state loss probabilities of the two-state model."""

    p_good_to_bad: float
    p_bad_to_good: float
    p_loss_good: float
    p_loss_bad: float

    @property
    def stationary_bad(self) -> float:
        """Long-run fraction of frames seen in the bad state."""
        return self.p_good_to_bad / (self.p_good_to_bad + self.p_bad_to_good)

    def stationary_loss(self, p_loss_good: float | None = None, p_loss_bad: float | None = None) -> float:
        """Long-run loss rate, optionally with overridden per-state loss probabilities."""
        pg = self.p_loss_good if p_loss_good is None else p_loss_good
        pb = self.p_loss_bad if p_loss_bad is None else p_loss_bad
        pi_bad = self.stationary_bad
        return (1.0 - pi_bad) * pg + pi_bad * pb


@dataclass(frozen=True, slots=True)
class LinkProfile:
    """A parsed, validated link profile."""

    name: str
    delay_ms: float
    rate_bps: float
    mtu_bytes: int
    loss: GilbertElliottParams
    description: str = ""
    pass_duration_s: float | None = None
    breakpoints: tuple[Breakpoint, ...] = ()
    #: Transmit-buffer size in bytes per direction name; a missing direction is unbounded.
    queue_limit_bytes: dict[str, int] = field(default_factory=dict, hash=False)
    #: Injected losses: direction name -> 1-based indices of frames to drop in
    #: that direction, on top of the loss model (deterministic test cases).
    drop_frames: dict[str, tuple[int, ...]] = field(default_factory=dict, hash=False)
    #: What a trial marker does (emulator/trials.py); None: the bridge's default.
    trial_phase: str | float | None = None
    #: A transfer-frame layer (emulator/ccsds.py: ``ccsds_tctm``) instead of one link frame per datagram; None: none.
    framing: Any = field(default=None, hash=False, compare=False)
    #: SHA-256 of the source file, for the run metadata ("" if built in code).
    source_sha256: str = ""
    source_path: str = ""
    _times: tuple[float, ...] = field(default=(), repr=False, compare=False)

    def __post_init__(self) -> None:
        _check_positive("delay_ms", self.delay_ms, allow_zero=True)
        _check_positive("rate_bps", self.rate_bps)
        if not isinstance(self.mtu_bytes, int) or self.mtu_bytes <= 0:
            raise ProfileError(f"mtu_bytes must be a positive integer, got {self.mtu_bytes!r}")
        for direction, limit in self.queue_limit_bytes.items():
            if direction not in DIRECTION_NAMES:
                raise ProfileError(f"queue_limit_bytes: unknown direction {direction!r}, "
                                   f"expected one of {', '.join(DIRECTION_NAMES)}")
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < self.mtu_bytes:
                raise ProfileError(f"queue_limit_bytes.{direction} must be an integer >= mtu_bytes "
                                   f"({self.mtu_bytes}), got {limit!r}")
        for direction, idx in self.drop_frames.items():
            if direction not in DIRECTION_NAMES:
                raise ProfileError(f"drop_frames: unknown direction {direction!r}, "
                                   f"expected one of {', '.join(DIRECTION_NAMES)}")
            if any(isinstance(i, bool) or not isinstance(i, int) or i < 1 for i in idx):
                raise ProfileError(f"drop_frames.{direction} must list frame numbers >= 1, got {list(idx)!r}")
        if self.pass_duration_s is not None:
            _check_positive("pass.duration_s", self.pass_duration_s)
            if not self.breakpoints:
                raise ProfileError("pass section needs at least one breakpoint")
        times = tuple(b.t_s for b in self.breakpoints)
        if list(times) != sorted(times):
            raise ProfileError("pass breakpoints must be sorted by t_s")
        for b in self.breakpoints:
            _check_positive("breakpoint rate_bps", b.rate_bps)
            _check_prob("breakpoint p_loss_good", b.p_loss_good)
            _check_prob("breakpoint p_loss_bad", b.p_loss_bad)
            if b.delay_ms is not None:
                _check_positive("breakpoint delay_ms", b.delay_ms, allow_zero=True)
        from .trials import parse_mode

        try:
            object.__setattr__(self, "trial_phase", parse_mode(self.trial_phase))
        except ValueError as exc:
            raise ProfileError(f"trial_phase: {exc}") from None
        object.__setattr__(self, "_times", times)

    def queue_limit_for(self, direction: str) -> int | None:
        """Transmit-buffer size in bytes for ``direction`` (a direction name), or None if unbounded."""
        return self.queue_limit_bytes.get(direction)

    @property
    def is_pass(self) -> bool:
        """True if the link closes after :attr:`pass_duration_s`."""
        return self.pass_duration_s is not None

    @property
    def min_rate_bps(self) -> float:
        """The lowest data rate the link reaches (the slowest breakpoint of a pass)."""
        return min(b.rate_bps for b in self.breakpoints) if self.breakpoints else self.rate_bps

    def frame_time_ms(self, mtu_bytes: int | None = None) -> float:
        """Time to put one datagram of ``mtu_bytes`` (default: the profile's MTU) on
        the link at :attr:`min_rate_bps`, in milliseconds."""
        return (mtu_bytes or self.mtu_bytes) * 8 / self.min_rate_bps * 1000.0

    def state_at(self, t_s: float) -> LinkState:
        """Return the link parameters in force ``t_s`` seconds after start."""
        if not self.breakpoints:
            return LinkState(self.rate_bps / 8.0, self.delay_ms / 1000.0,
                             self.loss.p_loss_good, self.loss.p_loss_bad)
        bps = self.breakpoints
        i = bisect.bisect_right(self._times, t_s)
        if i == 0:
            lo = hi = bps[0]
        elif i == len(bps):
            lo = hi = bps[-1]
        else:
            lo, hi = bps[i - 1], bps[i]
        span = hi.t_s - lo.t_s
        w = 0.0 if span <= 0 else (t_s - lo.t_s) / span

        def lerp(a: float, b: float) -> float:
            return a + (b - a) * w

        d_lo = self.delay_ms if lo.delay_ms is None else lo.delay_ms
        d_hi = self.delay_ms if hi.delay_ms is None else hi.delay_ms
        return LinkState(
            rate_bytes_per_s=lerp(lo.rate_bps, hi.rate_bps) / 8.0,
            delay_s=lerp(d_lo, d_hi) / 1000.0,
            p_loss_good=lerp(lo.p_loss_good, hi.p_loss_good),
            p_loss_bad=lerp(lo.p_loss_bad, hi.p_loss_bad),
        )


def _check_positive(name: str, value: Any, allow_zero: bool = False) -> None:
    if not isinstance(value, (int, float)) or value < 0 or (value == 0 and not allow_zero):
        bound = ">= 0" if allow_zero else "> 0"
        raise ProfileError(f"{name} must be a number {bound}, got {value!r}")


def _check_prob(name: str, value: Any) -> None:
    if not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
        raise ProfileError(f"{name} must be a probability in [0, 1], got {value!r}")


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:
    if key not in mapping:
        raise ProfileError(f"{where}: missing required key {key!r}")
    return mapping[key]


def _parse_breakpoint(raw: Any, index: int) -> Breakpoint:
    where = f"pass.breakpoints[{index}]"
    if isinstance(raw, dict):
        return Breakpoint(
            t_s=_require(raw, "t_s", where),
            rate_bps=_require(raw, "rate_bps", where),
            p_loss_good=_require(raw, "p_loss_good", where),
            p_loss_bad=_require(raw, "p_loss_bad", where),
            delay_ms=raw.get("delay_ms"),
        )
    if isinstance(raw, (list, tuple)) and len(raw) in (4, 5):
        return Breakpoint(*raw)
    raise ProfileError(f"{where}: expected a mapping or a list of 4 or 5 numbers, got {raw!r}")


def _parse_queue_limit(raw: Any) -> dict[str, int]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    return {d: raw for d in DIRECTION_NAMES}


def _parse_framing(raw: Any) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ProfileError(f"framing must be a mapping, got {raw!r}")
    from .ccsds import Framing

    return Framing.from_dict(raw)


def profile_from_dict(data: dict[str, Any], *, source_sha256: str = "", source_path: str = "") -> LinkProfile:
    """Build a :class:`LinkProfile` from an already-parsed YAML mapping."""
    if not isinstance(data, dict):
        raise ProfileError("profile must be a YAML mapping")
    ge_raw = _require(data, "gilbert_elliott", "profile")
    ge = GilbertElliottParams(
        p_good_to_bad=_require(ge_raw, "p_good_to_bad", "gilbert_elliott"),
        p_bad_to_good=_require(ge_raw, "p_bad_to_good", "gilbert_elliott"),
        p_loss_good=_require(ge_raw, "p_loss_good", "gilbert_elliott"),
        p_loss_bad=_require(ge_raw, "p_loss_bad", "gilbert_elliott"),
    )
    for key in ("p_good_to_bad", "p_bad_to_good", "p_loss_good", "p_loss_bad"):
        _check_prob(f"gilbert_elliott.{key}", getattr(ge, key))
    if ge.p_good_to_bad + ge.p_bad_to_good <= 0:
        raise ProfileError("gilbert_elliott: p_good_to_bad and p_bad_to_good cannot both be 0")

    pass_raw = data.get("pass")
    duration = None
    breakpoints: tuple[Breakpoint, ...] = ()
    if pass_raw is not None:
        duration = _require(pass_raw, "duration_s", "pass")
        raw_bps = _require(pass_raw, "breakpoints", "pass")
        breakpoints = tuple(_parse_breakpoint(b, i) for i, b in enumerate(raw_bps))

    return LinkProfile(
        name=str(_require(data, "name", "profile")),
        description=str(data.get("description", "")).strip(),
        delay_ms=_require(data, "delay_ms", "profile"),
        rate_bps=_require(data, "rate_bps", "profile"),
        mtu_bytes=_require(data, "mtu_bytes", "profile"),
        loss=ge,
        pass_duration_s=duration,
        breakpoints=breakpoints,
        queue_limit_bytes=_parse_queue_limit(data.get("queue_limit_bytes")),
        drop_frames={str(k): tuple(v) for k, v in (data.get("drop_frames") or {}).items()},
        trial_phase=data.get("trial_phase"),
        framing=_parse_framing(data.get("framing")),
        source_sha256=source_sha256,
        source_path=source_path,
    )


def load_profile(name_or_path: str | Path) -> LinkProfile:
    """Load a profile by file path, or by bare name from :data:`PROFILES_DIR`.

    ``load_profile("ot_serial")`` and ``load_profile("emulator/profiles/ot_serial.yaml")``
    are equivalent.
    """
    path = Path(name_or_path)
    if not path.exists() and path.suffix == "" and (PROFILES_DIR / f"{path}.yaml").exists():
        path = PROFILES_DIR / f"{path}.yaml"
    if not path.exists():
        raise ProfileError(f"profile not found: {name_or_path}")
    raw = path.read_bytes()
    return profile_from_dict(
        yaml.safe_load(raw),
        source_sha256=hashlib.sha256(raw).hexdigest(),
        source_path=str(path),
    )


def bundled_profiles() -> list[str]:
    """Names of the profiles shipped in :data:`PROFILES_DIR`."""
    return sorted(p.stem for p in PROFILES_DIR.glob("*.yaml"))


def rto_collapse(profile: LinkProfile, rto_ms: float, mtu_bytes: int | None = None) -> str | None:
    """Why a DTLS retransmission timer of ``rto_ms`` collapses on this link, or None.

    The rule (stage 8c): one full datagram, MTU x 8 / bitrate at the link's
    slowest rate, must take at most RTO / 2. Beyond that the sender's timer
    fires while its own flight is still being serialised, so copies queue up
    behind the original (the regime of docs/wolfssl_ack_loop.md).
    """
    mtu = mtu_bytes or profile.mtu_bytes
    if profile.framing is not None:  # the transfer frames it occupies, the longer direction (stage 18)
        wire, how = framed_bytes(profile, [mtu])
        t = wire * 8 / profile.min_rate_bps * 1000.0
        if t <= rto_ms / 2:
            return None
        return (f"profile {profile.name}: one {mtu} B datagram occupies {wire} B of transfer frames ({how}), "
                f"{t:.0f} ms at {profile.min_rate_bps:g} bit/s, more than RTO/2 = {rto_ms / 2:g} ms (RTO {rto_ms:g} ms)")
    t = profile.frame_time_ms(mtu_bytes)
    if t <= rto_ms / 2:
        return None
    return (f"profile {profile.name}: one {mtu} B datagram takes {t:.0f} ms at {profile.min_rate_bps:g} bit/s, "
            f"more than RTO/2 = {rto_ms / 2:g} ms (RTO {rto_ms:g} ms)")


def framed_bytes(profile: LinkProfile, datagrams: list[int], side: str | None = None) -> tuple[int, str]:
    """Bytes of transfer frames that carry these datagrams under the profile's framing (emulator/ccsds.py), and
    which direction that is: TM (MCU -> ground: the client's flights) fills fixed frames contiguously,
    ceil(packets / data field) frames (a packet straddling a frame boundary is in that count); TC (ground -> MCU:
    the server's) carries each datagram's packet in its own frames. ``side`` "client" or "server" picks the
    direction; None, the larger. COP-1 retransmissions come on top (not counted)."""
    f = profile.framing
    pk = sum(n + f.space_packet_header_bytes for n in datagrams)
    tm = -(-pk // f.tm_data_bytes) * f.tm_frame_bytes
    tc = sum(sum(f.tc_frames_for(n)) for n in datagrams)
    if side == "client":
        return tm, "TM frames"
    if side == "server":
        return tc, "TC frames"
    return (tm, "TM frames") if tm >= tc else (tc, "TC frames")


def flight_collapse(profile: LinkProfile, rto_ms: float, flight_bytes: int, side: str | None = None) -> str | None:
    """Why a side's timer of ``rto_ms`` fires while its own largest flight is still being serialised, or None.

    The flight rule (2026-10-23): the side's largest handshake flight,
    ``flight_bytes`` x 8 / bitrate at the link's slowest rate, must go out
    within one RTO. It is reported and tagged, not refused: refusal stays on
    :func:`rto_collapse`'s datagram rule (the maintainer, 2026-10-23), since at RTO
    5 s it flags most leo_narrow runs of e2_main. The flight sizes come from
    the link logs (orchestrator/e2_flight_size.py).
    """
    if profile.framing is not None:  # as datagrams of the MTU in transfer frames (framed_bytes; stage 18)
        n, m = divmod(flight_bytes, profile.mtu_bytes)
        wire, how = framed_bytes(profile, [profile.mtu_bytes] * n + ([m] if m else []), side)
        t = wire * 8 / profile.min_rate_bps * 1000.0
        if t <= rto_ms:
            return None
        return (f"profile {profile.name}: a {flight_bytes} B flight occupies {wire} B of {how}, {t:.0f} ms at "
                f"{profile.min_rate_bps:g} bit/s, more than RTO = {rto_ms:g} ms")
    t = flight_bytes * 8 / profile.min_rate_bps * 1000.0
    if t <= rto_ms:
        return None
    return (f"profile {profile.name}: a {flight_bytes} B flight takes {t:.0f} ms at {profile.min_rate_bps:g} bit/s, "
            f"more than RTO = {rto_ms:g} ms")
