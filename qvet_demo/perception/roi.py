"""Region-of-interest polygons for camera counting."""

from __future__ import annotations

from typing import Any, Literal

RoiPreset = Literal["none", "center-road", "full-frame"]

ROI_PRESETS = ("none", "center-road", "full-frame")


def build_roi_polygon(
    preset: RoiPreset,
    frame_width: int,
    frame_height: int,
) -> list[tuple[int, int]]:
    """Return ROI polygon vertices in image coordinates (clockwise)."""
    w, h = frame_width, frame_height

    if preset in ("none", "full-frame"):
        return [(0, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)]

    # center-road: trapezoid over main approach (ignore far edges / sidewalks)
    return [
        (int(0.18 * w), int(0.32 * h)),
        (int(0.82 * w), int(0.32 * h)),
        (int(0.96 * w), int(0.94 * h)),
        (int(0.04 * w), int(0.94 * h)),
    ]


def point_in_polygon(x: int, y: int, polygon: list[tuple[int, int]]) -> bool:
    """Ray-casting point-in-polygon test."""
    if len(polygon) < 3:
        return True
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (
            x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1
        ):
            inside = not inside
    return inside


def draw_roi_polygon(
    cv2: Any,
    frame: Any,
    polygon: list[tuple[int, int]],
    *,
    preset: str,
    presentation_mode: bool,
) -> None:
    """Overlay ROI boundary (and light fill in presentation mode)."""
    if preset == "none":
        return

    import numpy as np

    pts = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
    border = (0, 200, 255) if presentation_mode else (80, 80, 200)
    fill_alpha = 0.12 if presentation_mode else 0.06

    overlay = frame.copy()
    cv2.fillPoly(overlay, [pts], (40, 120, 40))
    cv2.addWeighted(overlay, fill_alpha, frame, 1.0 - fill_alpha, 0, frame)
    cv2.polylines(frame, [pts], isClosed=True, color=border, thickness=2 if presentation_mode else 1)

    label = f"ROI: {preset}"
    cv2.putText(
        frame,
        label,
        (polygon[0][0] + 8, polygon[0][1] + 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55 if presentation_mode else 0.45,
        (220, 220, 220),
        1,
        cv2.LINE_AA,
    )
