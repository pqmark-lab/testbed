"""Two-state Gilbert-Elliott loss model.

The channel is either *good* or *bad*. For every frame the model

1. decides whether the frame is lost, with probability ``p_loss_good`` or
   ``p_loss_bad`` depending on the current state, then
2. moves to the next state (good -> bad with ``p_good_to_bad``,
   bad -> good with ``p_bad_to_good``).

The initial state is drawn from the stationary distribution, so a run has no
warm-up bias. All randomness comes from one :class:`numpy.random.Generator`,
which makes a run exactly reproducible from its seed and the sequence of
frames it saw.
"""

from __future__ import annotations

import numpy as np

from .profile import GilbertElliottParams


class GilbertElliott:
    """Stateful per-frame loss decision. One instance per link direction."""

    def __init__(self, params: GilbertElliottParams, rng: np.random.Generator) -> None:
        self.params = params
        self._rng = rng
        self.bad = bool(rng.random() < params.stationary_bad)

    def step(self, p_loss_good: float | None = None, p_loss_bad: float | None = None) -> bool:
        """Advance one frame; return True if that frame is lost.

        ``p_loss_good`` / ``p_loss_bad`` override the per-state loss
        probabilities for this frame (used by time-varying pass schedules);
        the transition probabilities always come from :attr:`params`.
        """
        p = self.params
        if self.bad:
            p_loss = p.p_loss_bad if p_loss_bad is None else p_loss_bad
        else:
            p_loss = p.p_loss_good if p_loss_good is None else p_loss_good
        lost = bool(self._rng.random() < p_loss)
        flip = p.p_bad_to_good if self.bad else p.p_good_to_bad
        if self._rng.random() < flip:
            self.bad = not self.bad
        return lost


def direction_rngs(seed: int, n: int = 2, trial: int | None = None,
                   pass_index: int | None = None) -> list[np.random.Generator]:
    """Independent, reproducible generators (one per link direction) from one seed,
    or from (seed, trial) for the loss model of one trial (emulator/trials.py),
    or from (seed, trial, pass_index) for a trial's second pass (``--passes 2``;
    pass 1 keeps (seed, trial))."""
    entropy: int | list[int] = seed if trial is None else [seed, trial]
    if trial is not None and pass_index is not None and pass_index > 1:
        entropy = [seed, trial, pass_index]
    return [np.random.default_rng(s) for s in np.random.SeedSequence(entropy).spawn(n)]
