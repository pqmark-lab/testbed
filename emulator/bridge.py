"""The bridge: two endpoints joined by an emulated link.

One reader thread per endpoint receives frames, timestamps them and asks the
direction's :class:`~emulator.link.LinkDirection` what happens to them.
Forwarded frames go onto a delivery heap. :meth:`Bridge.run` sleeps until
the next delivery is due, sends it, and returns a :class:`BridgeSummary`
when the pass expires, the duration limit is reached or :meth:`Bridge.stop`
is called.

When the link closes, frames already in flight (fully transmitted, still
inside the propagation delay) are delivered before ``run`` returns. Frames
arriving after the close are neither forwarded nor logged.

Trial markers from the MCU side (emulator/trials.py) are consumed here:
each one may restart the pass at the trial's phase, reseed the loss models
and flush the previous trial's frames, and closes the previous trial's row
in the per-trial log. After the first marker (phase mode other than
``continuous``) a trial's pass expiring closes the link until the next
marker instead of ending the run.

A profile with ``framing`` (emulator/ccsds.py, stage 18) replaces the per-datagram link with CCSDS transfer frames
and COP-1: datagrams go into an event-driven :class:`~emulator.ccsds.CcsdsLink` (one per trial, seeded as the plain
link's loss models), which delivers them when their frames arrive; the delivery heap and the endpoints are as
before. link.csv keeps one row per datagram (forward when delivered, with the time it took; drop for one never
delivered, written when its trial ends); ``<stem>_frames.csv`` has the transfer frames (TC frames, and TM frames
carrying data; idle TM frames counted only), and the per-trial log gains the layer's counters (CC_COLUMNS).
"""

from __future__ import annotations

import heapq
import itertools
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .endpoints import Endpoint
from .framelog import FrameLog
from .link import Action, Direction, LinkDirection
from .loss import GilbertElliott, direction_rngs
from .profile import LinkProfile
from .trials import PASS2_COLUMNS, TrialLog, parse_marker, parse_mode, phase_for

#: Per-trial columns of the CCSDS layer (framing profiles only): emulator.ccsds.Stats, prefixed.
CC_COLUMNS = tuple(f"cc_{k}" for k in ("tc_frames", "tc_bytes", "tc_retransmissions", "tc_lost", "tc_bc_frames",
                                         "fop_alerts", "tc_datagrams_dropped", "farm_discards", "farm_lockouts",
                                         "tm_frames", "tm_idle_frames", "tm_bytes", "tm_lost", "tm_packets_lost",
                                         "tc_datagrams", "tc_datagram_bytes", "tm_datagrams", "tm_datagram_bytes"))

#: How often reader threads re-check for shutdown, in seconds.
POLL_S = 0.02


@dataclass
class DirectionStats:
    """Frame counts for one direction."""

    forward: int = 0
    #: All drops, including ``drop_closed``.
    drop: int = 0
    #: Drops because the frame could not finish before the link closed (not channel loss).
    drop_closed: int = 0
    oversize: int = 0
    #: Rejected because the transmit buffer was full (``queue_limit_bytes``).
    drop_queue_full: int = 0
    #: Failed the SLIP CRC on the serial side (MCU to ground only), never offered to the link.
    crc_drop: int = 0
    #: Still in flight at a trial marker: never delivered (emulator/trials.py).
    flushed: int = 0
    bytes_forwarded: int = 0

    @property
    def total(self) -> int:
        """All frames seen."""
        return self.forward + self.drop + self.oversize + self.drop_queue_full + self.crc_drop


@dataclass
class BridgeSummary:
    """What happened during a run."""

    profile: str
    seed: int
    duration_s: float
    #: "pass_expired", "duration_limit" or "stopped".
    reason: str
    directions: dict[str, DirectionStats] = field(default_factory=dict)
    #: Trial phase mode in force (emulator/trials.py) and markers seen.
    trial_phase: str = "continuous"
    trials: int = 0
    #: The CCSDS layer's counters over the run (framing profiles only; absent otherwise).
    framing: dict[str, int] | None = None

    def as_dict(self) -> dict[str, Any]:
        """JSON-friendly form (used for the log sidecar)."""
        return {
            "profile": self.profile,
            "seed": self.seed,
            "duration_s": round(self.duration_s, 6),
            "reason": self.reason,
            "trial_phase": self.trial_phase,
            "trials": self.trials,
            "directions": {k: {**vars(v), "total": v.total} for k, v in self.directions.items()},
            **({"framing": self.framing} if self.framing is not None else {}),
        }

    def format(self) -> str:
        """Human-readable multi-line summary."""
        lines = [f"profile {self.profile}, seed {self.seed}: ran {self.duration_s:.3f} s, ended by {self.reason}"
                 f" (trial phase {self.trial_phase}, {self.trials} trial markers)"]
        for name, s in self.directions.items():
            lines.append(f"  {name:<14} total {s.total:6d}  forward {s.forward:6d}  drop {s.drop:6d}  "
                         f"oversize {s.oversize:6d}  queue full {s.drop_queue_full:6d}  crc drop {s.crc_drop:6d}  "
                         f"bytes forwarded {s.bytes_forwarded}"
                         + (f"  flushed at trial start {s.flushed}" if s.flushed else "")
                         + (f"  ({s.drop_closed} of the drops were queued at link close)" if s.drop_closed else ""))
        return "\n".join(lines)


class Bridge:
    """Joins an MCU-side and a ground-side endpoint through an emulated link."""

    def __init__(self, profile: LinkProfile, mcu: Endpoint, ground: Endpoint, *, seed: int,
                 log: FrameLog | None = None, duration_s: float | None = None,
                 trial_phase: str | float | None = None, passes: int = 1, pass_gap_s: float | None = None) -> None:
        """
        Args:
            profile: link profile applied to both directions.
            mcu: endpoint facing the MCU (serial in production).
            ground: endpoint facing the ground station (UDP in production).
            seed: seeds the loss model; each direction gets its own stream.
            log: optional per-frame CSV log.
            duration_s: stop after this many seconds (for continuous profiles,
                or to cut a pass short). The pass duration always applies.
            trial_phase: what a trial marker does (emulator/trials.py); None
                takes the profile's ``trial_phase``, then ``restart``.
            passes: 2 runs a second pass after each trial's first (E4 resume,
                2026-11-03): it opens ``pass_gap_s`` after the first closes,
                starts at phase 0 with its own loss seed (seed, trial, 2), and
                no frame gets through in the gap. 1 (the default): one pass.
        """
        if passes not in (1, 2):
            raise ValueError(f"passes {passes}: 1 or 2")
        if passes == 2 and (profile.pass_duration_s is None or pass_gap_s is None or pass_gap_s < 0):
            raise ValueError("passes 2 needs a pass profile and pass_gap_s >= 0")
        self.passes, self.pass_gap_s = passes, pass_gap_s
        if profile.framing is not None and passes != 1:
            raise ValueError("a framing profile runs one pass per trial")
        self.profile = profile
        self.seed = seed
        self._endpoints = {Direction.MCU_TO_GROUND: (mcu, ground), Direction.GROUND_TO_MCU: (ground, mcu)}
        self._log = log
        self._clock = time.monotonic
        limits = [d for d in (profile.pass_duration_s, duration_s) if d is not None]
        self._run_for = min(limits) if limits else None
        self._reason_on_limit = ("pass_expired" if profile.pass_duration_s is not None
                                 and (duration_s is None or profile.pass_duration_s <= duration_s)
                                 else "duration_limit")
        rngs = direction_rngs(seed)
        self._links = {
            d: LinkDirection(profile, GilbertElliott(profile.loss, rng), direction=d)
            for d, rng in zip(self._endpoints, rngs)
        }
        self.stats = {d.value: DirectionStats() for d in self._endpoints}
        self._heap: list[tuple[float, int, Endpoint, bytes, Direction]] = []
        self._seq = itertools.count()
        self._cond = threading.Condition()
        self._accepting = False
        self._stop = threading.Event()
        self._t0 = 0.0
        mode = parse_mode(trial_phase)
        if mode is None:
            mode = profile.trial_phase if profile.trial_phase is not None else "restart"
        self.trial_phase: str | float = mode
        self._duration_s = duration_s
        #: Clock time at which the pass schedule reads 0 (moves at each trial marker).
        self._pass_t0 = 0.0
        self._exit_at: float | None = None
        self._exit_reason = "stopped"
        self._framing = profile.framing
        extra = (PASS2_COLUMNS if passes == 2 else ()) + (CC_COLUMNS if self._framing is not None else ())
        self._trial_log = (TrialLog(log.path, extra) if log is not None else None)
        # the CCSDS layer (framing profiles): the link of the open trial, the datagrams it holds, run totals
        self._cc: Any = None
        self._cc_dg: dict[int, tuple[bytes, Direction, float]] = {}
        self._cc_ids = itertools.count()
        self._cc_snap: dict[str, int] = {}
        self._cc_total: dict[str, int] = {}
        self._cc_frames = None
        if self._framing is not None and log is not None:
            import csv

            fpath = log.path.with_name(log.path.stem + "_frames.csv")
            self._cc_frames_fh = fpath.open("w", newline="", encoding="utf-8")
            self._cc_frames = csv.writer(self._cc_frames_fh, lineterminator="\n")
            self._cc_frames.writerow(["timestamp", "layer", "kind", "seq", "length", "tx_count", "lost"])
        #: The open trial: its start row and the counters at its start; None before the first marker.
        self._trial: dict[str, Any] | None = None
        self._trial_snap: dict[str, DirectionStats] = {}
        self.trials_seen = 0

    @property
    def trials_log_path(self) -> Path | None:
        """The per-trial log (``<log stem>_trials.csv``), or None without a frame log."""
        return None if self._trial_log is None else self._trial_log.path

    def stop(self) -> None:
        """Ask :meth:`run` to return as soon as possible (thread-safe)."""
        self._stop.set()
        with self._cond:
            self._cond.notify_all()

    def run(self) -> BridgeSummary:
        """Run until the pass expires, the duration limit is hit or :meth:`stop` is called."""
        self._t0 = self._pass_t0 = self._clock()
        close_at = None if self._run_for is None else self._t0 + self._run_for
        for link in self._links.values():
            link.close_at = close_at
        self._exit_at, self._exit_reason = close_at, self._reason_on_limit
        if self._framing is not None:
            self._cc_new(self._t0, close_at, direction_rngs(self.seed))
        self._accepting = True
        readers = [threading.Thread(target=self._reader, args=(d,), daemon=True, name=f"reader-{d.value}")
                   for d in self._endpoints]
        for t in readers:
            t.start()
        reason = self._schedule()
        for t in readers:
            t.join()
        with self._cond:
            if self._framing is not None:
                self._cc_finish(self._clock())
            self._end_trial("bridge_stop", None)
            if self._cc is not None:
                self._cc_add_total()
        summary = BridgeSummary(self.profile.name, self.seed, self._clock() - self._t0, reason, self.stats,
                                trial_phase=str(self.trial_phase), trials=self.trials_seen,
                                framing=dict(self._cc_total) if self._framing is not None else None)
        if self._cc_frames is not None:
            self._cc_frames_fh.close()
        if self._log is not None:
            self._log.close()
        if self._trial_log is not None:
            self._trial_log.close()
        return summary

    def _schedule(self) -> str:
        reason = "stopped"
        while True:
            with self._cond:
                now = self._clock()
                close_at = self._exit_at
                if self._accepting and close_at is not None and now >= close_at:
                    self._accepting = False
                    reason = self._exit_reason
                if self._stop.is_set():
                    self._accepting = False
                    return reason
                if not self._accepting and not self._heap:
                    return reason
                cc_due = self._cc.next_event() if self._cc is not None and self._accepting else None
                if cc_due is not None and cc_due <= now:
                    self._cc_collect(now)
                    continue
                due = self._heap[0][0] if self._heap else None
                if due is not None and due <= now:
                    _, _, dst, frame, _ = heapq.heappop(self._heap)
                else:
                    wake = [x for x in (due, close_at if self._accepting else None, cc_due) if x is not None]
                    self._cond.wait(timeout=None if not wake else max(0.0, min(wake) - now))
                    continue
            dst.send(frame)

    def _reader(self, direction: Direction) -> None:
        src, dst = self._endpoints[direction]
        link = self._links[direction]
        stats = self.stats[direction.value]
        take_crc = getattr(src, "take_crc_dropped", None)
        while self._accepting and not self._stop.is_set():
            frame = src.recv(POLL_S)
            if take_crc is not None:
                self._log_crc_drops(direction, take_crc())
            if frame is None:
                continue
            marker = parse_marker(frame) if direction is Direction.MCU_TO_GROUND else None
            with self._cond:
                if not self._accepting:
                    return
                arrival = self._clock()
                if marker is not None:
                    self._on_marker(marker, arrival, len(frame))
                    continue
                if self._framing is not None:
                    self._cc_submit(direction, arrival, frame)
                    continue
                decision = link.submit(arrival, len(frame), t0=self._pass_t0)
                if decision.action is Action.FORWARD:
                    stats.forward += 1
                    stats.bytes_forwarded += len(frame)
                    heapq.heappush(self._heap, (decision.deliver_at, next(self._seq), dst, frame, direction))
                    self._cond.notify_all()
                elif decision.action is Action.DROP:
                    stats.drop += 1
                    stats.drop_closed += decision.closed
                elif decision.action is Action.DROP_QUEUE_FULL:
                    stats.drop_queue_full += 1
                else:
                    stats.oversize += 1
                if self._log is not None:
                    self._log.write(arrival - self._t0, direction, len(frame), decision.action,
                                    decision.queue_delay_s)

    def _log_crc_drops(self, direction: Direction, lengths: list[int]) -> None:
        if not lengths:
            return
        with self._cond:
            now = self._clock() - self._t0
            self.stats[direction.value].crc_drop += len(lengths)
            if self._log is not None:
                for n in lengths:
                    self._log.write(now, direction, n, Action.CRC_DROP, None)

    # ---- the CCSDS layer (framing profiles); called with self._cond held ------

    def _cc_new(self, start: float, close_at: float | None, rngs: list, trial: int | None = None) -> None:
        from .ccsds import CcsdsLink

        rngs3 = direction_rngs(self.seed, n=3, trial=trial)
        log = None
        if self._cc_frames is not None:
            w = self._cc_frames
            log = lambda layer, t, kind, seq, length, tx, lost: w.writerow(  # noqa: E731
                [f"{t - self._t0:.6f}", layer, kind, seq, length, tx, int(lost)])
        # the plain link's seeding: rngs[0] MCU -> ground (TM frames with data), rngs[1] ground -> MCU (TC frames);
        # idle TM frames: the third child of the same SeedSequence (rngs3[2]; children 0 and 1 are rngs' own)
        self._cc = CcsdsLink(self.profile, self._framing, GilbertElliott(self.profile.loss, rngs[1]),
                             GilbertElliott(self.profile.loss, rngs[0]), t0=self._pass_t0, start=start,
                             close_at=close_at, log=log, idle_loss=GilbertElliott(self.profile.loss, rngs3[2]))
        self._cc_snap = dict(self._cc.stats.as_dict())

    def _cc_submit(self, direction: Direction, arrival: float, frame: bytes) -> None:
        stats = self.stats[direction.value]
        if len(frame) > self.profile.mtu_bytes:
            stats.oversize += 1
            if self._log is not None:
                self._log.write(arrival - self._t0, direction, len(frame), Action.OVERSIZE, None)
            return
        dg = next(self._cc_ids)
        self._cc_dg[dg] = (frame, direction, arrival)
        if direction is Direction.GROUND_TO_MCU:
            self._cc.submit_tc(arrival, dg, len(frame))
        else:
            self._cc.submit_tm(arrival, dg, len(frame))
        self._cc_collect(arrival)

    def _cc_collect(self, now: float) -> None:
        """Datagrams the CCSDS layer delivered up to `now`: onto the delivery heap, one link.csv row each."""
        for t, _, dg, _ in self._cc.advance(now):
            frame, direction, arrival = self._cc_dg.pop(dg)
            _, dst = self._endpoints[direction]
            stats = self.stats[direction.value]
            stats.forward += 1
            stats.bytes_forwarded += len(frame)
            heapq.heappush(self._heap, (t, next(self._seq), dst, frame, direction))
            if self._log is not None:
                self._log.write(arrival - self._t0, direction, len(frame), Action.FORWARD, t - arrival)
        self._cond.notify_all()

    def _cc_finish(self, now: float) -> None:
        """The trial's end: what the layer delivers by now, and every datagram it still holds is a drop."""
        if self._cc is None:
            return
        self._cc_collect(now)
        for frame, direction, arrival in self._cc_dg.values():
            self.stats[direction.value].drop += 1
            if self._log is not None:
                self._log.write(arrival - self._t0, direction, len(frame), Action.DROP, None)
        self._cc_dg.clear()

    def _cc_add_total(self) -> None:
        for k, v in self._cc.stats.as_dict().items():
            self._cc_total[k] = self._cc_total.get(k, 0) + v - self._cc_snap.get(k, 0)
        self._cc_snap = dict(self._cc.stats.as_dict())

    # ---- trials (emulator/trials.py); called with self._cond held ------------

    def _on_marker(self, marker: Any, arrival: float, length: int) -> None:
        if (self._framing is not None and marker.kind == "T" and self.trial_phase != "continuous"
                and not (self._trial is not None and self._trial["trial"] == marker.trial)):
            # the trial's undelivered datagrams are its drops: their link.csv rows go before the next trial's marker
            # row (orchestrator/e2_link.py assigns rows to trials by their place between markers)
            self._cc_finish(arrival)
        if self._log is not None:
            self._log.write(arrival - self._t0, Direction.MCU_TO_GROUND, length, Action.TRIAL_START
                            if marker.kind == "T" else Action.TRIAL_END, None)
        if marker.kind == "E":
            self._end_trial("end_marker", marker.rx_crc_dropped)
            return
        if self._trial is not None and self._trial["trial"] == marker.trial:
            return  # a repeated marker
        mode = self.trial_phase
        if mode != "continuous":
            self._flush(arrival)  # counted in the trial it belonged to
        self._end_trial("next_trial", marker.rx_crc_dropped)
        self.trials_seen += 1
        duration = self.profile.pass_duration_s
        close_at: float | None = None
        second: tuple[float, float | None] | None = None
        if mode == "continuous":
            phase = arrival - self._pass_t0
            loss_seed = f"{self.seed}"
        else:
            phase = phase_for(mode, self.seed, marker.trial, duration)
            self._pass_t0 = arrival - phase
            limits = [x for x in ((self._pass_t0 + duration) if duration is not None else None,
                                  (self._t0 + self._duration_s) if self._duration_s is not None else None)
                      if x is not None]
            close_at = min(limits) if limits else None
            rngs = direction_rngs(self.seed, trial=marker.trial)
            if self.passes == 2 and close_at is not None and duration is not None:
                assert self.pass_gap_s is not None
                open2 = self._pass_t0 + duration + self.pass_gap_s
                lim2 = [open2 + duration] + ([self._t0 + self._duration_s] if self._duration_s is not None else [])
                if min(lim2) > open2:
                    second = (open2, min(lim2))
            rngs2 = direction_rngs(self.seed, trial=marker.trial, pass_index=2) if second else [None] * len(rngs)
            for d, rng, rng2 in zip(self._endpoints, rngs, rngs2):
                self._links[d].restart(GilbertElliott(self.profile.loss, rng), close_at,
                                       None if second is None else (*second, GilbertElliott(self.profile.loss, rng2)))
            if self._framing is not None:  # a new CCSDS link for the trial: FOP-1 and FARM-1 at 0, its own seeds
                if self._cc is not None:
                    self._cc_add_total()
                self._cc_new(arrival, close_at, rngs, marker.trial)
            # From now on a trial's pass ending closes the link, not the run.
            self._exit_at = None if self._duration_s is None else self._t0 + self._duration_s
            self._exit_reason = "duration_limit"
            loss_seed = f"{self.seed}:{marker.trial}"
        state = self.profile.state_at(phase)
        self._trial = {
            "trial": marker.trial, "t_s": f"{arrival - self._t0:.6f}", "pass_phase_s": f"{phase:.3f}",
            "rate_bps": f"{state.rate_bytes_per_s * 8:.1f}", "delay_ms": f"{state.delay_s * 1000:.3f}",
            "p_loss_good": f"{state.p_loss_good:.6g}", "p_loss_bad": f"{state.p_loss_bad:.6g}",
            "mode": str(mode), "loss_seed": loss_seed, "_crc0": marker.rx_crc_dropped,
        }
        if self.passes == 2:
            sec = second
            self._trial.update({
                "passes": 2 if sec else 1, "pass_gap_s": f"{self.pass_gap_s:g}",
                "pass1_close_t_s": f"{close_at - self._t0:.6f}" if close_at is not None else "",
                "pass2_t_s": f"{sec[0] - self._t0:.6f}" if sec else "",
                "pass2_close_t_s": f"{sec[1] - self._t0:.6f}" if sec and sec[1] is not None else "",
                "pass2_loss_seed": f"{self.seed}:{marker.trial}:2" if sec else ""})
        self._trial_snap = {k: DirectionStats(**vars(v)) for k, v in self.stats.items()}
        if self._cc is not None:
            self._trial["_cc0"] = dict(self._cc.stats.as_dict())
        if self._trial_log is not None:  # the start, at once: a killed run still has it
            self._trial_log.write({**{k: v for k, v in self._trial.items() if not k.startswith("_")}, "end": "open"})
        self._cond.notify_all()

    def _flush(self, now: float) -> None:
        """Drop frames still in flight from the previous trial."""
        for _, _, _, frame, direction in self._heap:
            self.stats[direction.value].flushed += 1
            if self._log is not None:
                self._log.write(now - self._t0, direction, len(frame), Action.FLUSHED, None)
        self._heap.clear()

    def _end_trial(self, why: str, rx_crc_dropped: int | None) -> None:
        if self._trial is None:
            return
        row = {k: v for k, v in self._trial.items() if not k.startswith("_")}
        up = self.stats[Direction.MCU_TO_GROUND.value]
        dn = self.stats[Direction.GROUND_TO_MCU.value]
        up0 = self._trial_snap[Direction.MCU_TO_GROUND.value]
        dn0 = self._trial_snap[Direction.GROUND_TO_MCU.value]
        row.update({
            "up_frames": up.total - up0.total, "up_forward": up.forward - up0.forward, "up_drop": up.drop - up0.drop,
            "up_crc_drop": up.crc_drop - up0.crc_drop, "down_frames": dn.total - dn0.total,
            "down_forward": dn.forward - dn0.forward, "down_drop": dn.drop - dn0.drop,
            "flushed": (up.flushed - up0.flushed) + (dn.flushed - dn0.flushed),
            "crc_drop_down": "" if rx_crc_dropped is None else rx_crc_dropped - self._trial["_crc0"],
            "end": why,
        })
        if self._cc is not None and "_cc0" in self._trial:
            now = self._cc.stats.as_dict()
            row.update({f"cc_{k}": now[k] - self._trial["_cc0"].get(k, 0) for k in now})
        if self._trial_log is not None:
            self._trial_log.write(row)
        self._trial = None
