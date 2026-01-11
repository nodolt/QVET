"""Fixed-time baseline  -  SUMO follows predefined signal programs."""

from __future__ import annotations

from typing import Any


def step_action() -> dict[str, Any]:
    """Empty action dict tells SUMO-RL to use fixed_ts program from the network."""
    return {}
