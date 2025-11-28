"""State confidence scoring for camera-derived traffic state."""

from __future__ import annotations

import statistics
from typing import Literal

StateConfidence = Literal["high", "medium", "low"]


def roi_filtering_active(roi_preset: str | None = None, *, custom_profile: bool = False) -> bool:
    """True when ROI narrows counting to a traffic-relevant region (not full frame)."""
    if custom_profile:
        return True
    return roi_preset == "center-road"


def compute_state_confidence(
    *,
    confirmed_tracks: int,
    visible_vehicles: int,
    tracking_status: str,
    roi_preset: str | None = None,
    visible_history: list[int] | None = None,
    confirmed_history: list[int] | None = None,
    custom_profile: bool = False,
) -> StateConfidence:
    """
    Estimate confidence in the camera traffic-state snapshot.

    Factors: confirmed tracks, detection stability, tracking mode, ROI filtering.
    """
    score = 0

    if roi_filtering_active(roi_preset, custom_profile=custom_profile):
        score += 2

    if tracking_status == "Active":
        score += 2
    elif "Fallback" in tracking_status:
        score -= 1

    if confirmed_tracks >= 3:
        score += 2
    elif confirmed_tracks >= 1:
        score += 1

    if visible_vehicles > 0:
        ratio = confirmed_tracks / visible_vehicles
        if ratio >= 0.65:
            score += 1
        elif ratio < 0.25:
            score -= 1

    vis_hist = visible_history or []
    conf_hist = confirmed_history or []
    history = vis_hist if len(vis_hist) >= 5 else conf_hist
    if len(history) >= 8:
        mean = statistics.mean(history)
        if mean > 0:
            stdev = statistics.pstdev(history)
            cv = stdev / mean
            if cv < 0.4:
                score += 2
            elif cv < 0.65:
                score += 1
            elif cv > 1.0:
                score -= 1

    if score >= 6:
        return "high"
    if score >= 3:
        return "medium"
    return "low"
