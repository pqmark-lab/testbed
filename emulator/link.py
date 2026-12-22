"""One direction of the emulated link: queueing, rate, delay, MTU and loss.

:class:`LinkDirection` is pure: it is handed the arrival time of each frame
and returns what happens to it, so it can be tested with exact virtual times.
The bridge feeds it real (monotonic) times.

Per frame, in order:

* **MTU** - a frame longer than ``mtu_bytes`` is dropped as ``oversize``. It
  never enters the queue and does not occupy the link.
* **Transmit buffer** - if the profile sets ``queue_limit_bytes`` for this
  direction, a frame that would not fit is dropped as ``drop_queue_full``.
  The buffer holds every accepted frame until its transmission ends,
  including the one currently being sent. A rejected frame never reaches the
  channel: it does not occupy the link or advance the loss model. Without a
  limit the buffer is unbounded.
* **Queue and rate** - the link sends one frame at a time. A frame starts
  when the link is free (``start = max(arrival, link_free_at)``) and occupies
  it for ``length / rate`` seconds, using the rate in force at ``start``.
  ``queue_delay`` is ``start - arrival``.
* **Loss** - the Gilbert-Elliott model decides whether the frame is lost,
  using the loss probabilities in force at ``start``. A lost frame still
  occupies the link (it was sent, then corrupted).
* **Pass expiry** - if the link closes before the frame has finished
  transmitting, the frame is dropped.
* **Delay** - a delivered frame arrives ``delay`` seconds after its
  transmission ends.
"""

from __future__ import annotations

import enum
from collections import deque
from dataclasses import dataclass

from .loss import GilbertElliott
from .profile import LinkProfile


class Action(str, enum.Enum):
    """What the link did with a frame (the ``action`` column of the log)."""

    FORWARD = "forward"
    DROP = "drop"
    OVERSIZE = "oversize"
    DROP_QUEUE_FULL = "drop_queue_full"
    #: Failed the SLIP CRC on the serial side: never reached the link (logged by the bridge).
    CRC_DROP = "crc_drop"
    #: Trial markers (emulator/trials.py), logged by the bridge; never sent on.
    TRIAL_START = "trial_start"
    TRIAL_END = "trial_end"
    #: In flight at a trial marker, never delivered (logged by the bridge).
    FLUSHED = "flushed"


class Direction(str, enum.Enum):
    """Link direction (the ``direction`` column of the log)."""

    MCU_TO_GROUND = "mcu_to_ground"
    GROUND_TO_MCU = "ground_to_mcu"


@dataclass(frozen=True, slots=True)
class FrameDecision:
    """Outcome for one frame. Times are seconds on the caller's clock."""

    action: Action
    #: Time spent waiting for the link; None for oversize and queue-full frames (never queued).
    queue_delay_s: float | None
    #: When the frame reaches the far end; None unless forwarded.
    deliver_at: float | None
    #: For drops: True if dropped because the link closed, False if lost on the channel.
    closed: bool = False


class LinkDirection:
    """Scheduler for one direction of the link."""

    def __init__(self, profile: LinkProfile, loss: GilbertElliott, *, close_at: float | None = None,
                 direction: Direction = Direction.MCU_TO_GROUND) -> None:
        """
        Args:
            profile: link parameters.
            loss: this direction's loss model.
            close_at: time the link closes (None = never), on the same clock as ``arrival``.
            direction: selects this direction's ``queue_limit_bytes`` from the profile.
        """
        self.profile = profile
        self.loss = loss
        self.close_at = close_at
        self.direction = direction
        #: Transmit-buffer size in bytes, or None for unbounded.
        self.queue_limit_bytes = profile.queue_limit_for(direction.value)
        #: Frames submitted so far in this direction (frame numbers are 1-based).
        self.submitted = 0
        self._drop_frames = frozenset(profile.drop_frames.get(direction.value, ()))
        self.link_free_at = float("-inf")
        # Accepted frames whose transmission has not ended yet: (tx_end, length).
        self._buffer: deque[tuple[float, int]] = deque()
        self._buffered_bytes = 0
        # A second pass after close_at (--passes 2): (opens at, closes at, its loss model); None: one pass.
        self._second: tuple[float, float | None, GilbertElliott] | None = None

    def restart(self, loss: GilbertElliott, close_at: float | None,
                second: tuple[float, float | None, GilbertElliott] | None = None) -> None:
        """Start a trial over (emulator/trials.py): an idle link, an empty
        transmit buffer, a new loss model and close time. Frame numbering
        (``submitted``, ``drop_frames``) carries on. ``second`` adds a second
        pass: it opens at its first element, on the same clock (after the
        gap, no frame gets through), runs the profile's schedule from 0 with
        its own loss model and closes at its second element."""
        self.loss = loss
        self.close_at = close_at
        self._second = second
        self.link_free_at = float("-inf")
        self._buffer.clear()
        self._buffered_bytes = 0

    def buffered_bytes(self, at: float) -> int:
        """Bytes in the transmit buffer at time ``at`` (frames not yet fully sent)."""
        while self._buffer and self._buffer[0][0] <= at:
            self._buffered_bytes -= self._buffer.popleft()[1]
        return self._buffered_bytes

    def submit(self, arrival: float, length: int, *, t0: float = 0.0) -> FrameDecision:
        """Decide the fate of a ``length``-byte frame arriving at ``arrival``.

        ``t0`` is the start of the run on the same clock; the profile's pass
        schedule is evaluated at ``start - t0``.
        """
        self.submitted += 1
        if length > self.profile.mtu_bytes:
            return FrameDecision(Action.OVERSIZE, None, None)
        if self.queue_limit_bytes is not None and self.buffered_bytes(arrival) + length > self.queue_limit_bytes:
            return FrameDecision(Action.DROP_QUEUE_FULL, None, None)
        start = max(arrival, self.link_free_at)
        loss, close_at = self.loss, self.close_at
        if self._second is not None and self.close_at is not None and start >= self.close_at:
            open2, close2, loss2 = self._second
            if start < open2:  # between the passes: nothing to send to, and nothing occupies the link
                return FrameDecision(Action.DROP, start - arrival, None, closed=True)
            t0, loss, close_at = open2, loss2, close2
        state = self.profile.state_at(start - t0)
        tx_end = start + length / state.rate_bytes_per_s
        self.link_free_at = tx_end
        self._buffer.append((tx_end, length))
        self._buffered_bytes += length
        lost = loss.step(state.p_loss_good, state.p_loss_bad) or self.submitted in self._drop_frames
        queue_delay = start - arrival
        if close_at is not None and tx_end > close_at:
            return FrameDecision(Action.DROP, queue_delay, None, closed=True)
        if lost:
            return FrameDecision(Action.DROP, queue_delay, None)
        return FrameDecision(Action.FORWARD, queue_delay, tx_end + state.delay_s)
