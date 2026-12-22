"""Shared helpers for the emulator tests."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from emulator import Direction, GilbertElliott, LinkDirection, LinkProfile, profile_from_dict


def make_profile(*, delay_ms: float = 0.0, rate_bps: float = 8_000_000.0, mtu_bytes: int = 1500,
                 p_loss: float = 0.0, ge: dict[str, float] | None = None,
                 pass_: dict[str, Any] | None = None, queue_limit: Any = None,
                 name: str = "test") -> LinkProfile:
    """A profile built in code; defaults are a fast, lossless, zero-delay link."""
    data: dict[str, Any] = {
        "name": name,
        "delay_ms": delay_ms,
        "rate_bps": rate_bps,
        "mtu_bytes": mtu_bytes,
        "gilbert_elliott": ge or {"p_good_to_bad": 0.0, "p_bad_to_good": 1.0,
                                  "p_loss_good": p_loss, "p_loss_bad": p_loss},
    }
    if pass_ is not None:
        data["pass"] = pass_
    if queue_limit is not None:
        data["queue_limit_bytes"] = queue_limit
    return profile_from_dict(data)


def make_link(profile: LinkProfile, seed: int = 1, close_at: float | None = None,
              direction: Direction = Direction.MCU_TO_GROUND) -> LinkDirection:
    """A single link direction with its own seeded loss model."""
    return LinkDirection(profile, GilbertElliott(profile.loss, np.random.default_rng(seed)),
                         close_at=close_at, direction=direction)


@pytest.fixture
def lossless() -> LinkProfile:
    return make_profile()
