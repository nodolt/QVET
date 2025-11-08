"""Anchor points for line-crossing counts (foot point vs bbox center)."""

from __future__ import annotations


def counting_anchor(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    *,
    use_foot_point: bool = True,
) -> tuple[int, int]:
    """
    Point used for ROI membership and line-crossing logic.

    Foot point (bottom-center) aligns with how vehicles cross a virtual detector
    on the road surface; bbox center often lags or misses angled traffic.
    """
    cx = (x1 + x2) // 2
    if not use_foot_point:
        return cx, (y1 + y2) // 2
    box_h = max(y2 - y1, 1)
    inset = max(2, int(box_h * 0.08))
    cy = min(y2 - inset, y2 - 1)
    return cx, cy
