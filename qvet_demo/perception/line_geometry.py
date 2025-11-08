"""Geometry helpers for segment-based counting lines."""

from __future__ import annotations

import math
from typing import Literal

CountDirection = Literal["any", "up", "down"]

# Ignore jitter when a point sits almost on the line (prevents false crosses).
_SIDE_EPSILON = 8.0


def line_side(px: float, py: float, start: tuple[int, int], end: tuple[int, int]) -> float:
    """Signed side of point relative to directed line start -> end."""
    sx, sy = start
    ex, ey = end
    return (ex - sx) * (py - sy) - (ey - sy) * (px - sx)


def crossed_segment(
    prev_side: float,
    curr_side: float,
    direction: CountDirection,
) -> bool:
    if abs(prev_side) < _SIDE_EPSILON or abs(curr_side) < _SIDE_EPSILON:
        return False
    if direction == "any":
        return prev_side * curr_side < 0
    if direction == "down":
        return prev_side < 0 < curr_side
    if direction == "up":
        return prev_side > 0 > curr_side
    return False


def arrow_tip(
    start: tuple[int, int],
    end: tuple[int, int],
    direction: CountDirection,
    length: float = 28.0,
) -> tuple[int, int]:
    """Point near line midpoint indicating configured crossing direction."""
    mx = (start[0] + end[0]) / 2
    my = (start[1] + end[1]) / 2
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    norm = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / norm, dx / norm
    if direction == "up":
        nx, ny = -nx, -ny
    elif direction == "any":
        nx, ny = dy / norm, -dx / norm
    return int(mx + nx * length), int(my + ny * length)
