"""Draw camera calibration profile overlays on frames."""

from __future__ import annotations

from typing import Any

from qvet_demo.config.camera_profile import CameraProfile
from qvet_demo.perception.density_estimator import density_label
from qvet_demo.perception.line_geometry import arrow_tip
from qvet_demo.perception.roi import draw_roi_polygon


LANE_COLORS = [
    (180, 100, 40),
    (40, 140, 200),
    (200, 80, 180),
    (80, 200, 120),
]

# BGR colors
LINE_COLOR = (0, 220, 255)  # yellow/cyan  -  the virtual detector line
ARROW_COLOR = (0, 140, 255)  # orange  -  count direction (OpenCV BGR)


def draw_lane_polygon(
    cv2: Any,
    frame: Any,
    polygon: list[tuple[int, int]],
    *,
    label: str,
    color: tuple[int, int, int],
    count: int,
    presentation_mode: bool,
) -> None:
    import numpy as np

    pts = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
    overlay = frame.copy()
    cv2.fillPoly(overlay, [pts], color)
    alpha = 0.15 if presentation_mode else 0.08
    cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)
    cv2.polylines(frame, [pts], isClosed=True, color=color, thickness=2 if presentation_mode else 1)
    cx = int(sum(p[0] for p in polygon) / len(polygon))
    cy = int(sum(p[1] for p in polygon) / len(polygon))
    text = f"{label}: {count} ({density_label(count)})"
    cv2.putText(
        frame,
        text,
        (cx - 60, cy),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45 if presentation_mode else 0.38,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )


def _direction_caption(direction: str) -> str:
    if direction == "down":
        return "count vehicles crossing toward bottom of image"
    if direction == "up":
        return "count vehicles crossing toward top of image"
    return "count vehicles crossing either way"


def draw_counting_line_segment(
    cv2: Any,
    frame: Any,
    *,
    start: tuple[int, int],
    end: tuple[int, int],
    line_id: str,
    direction: str,
    count: int,
    presentation_mode: bool,
) -> None:
    """Draw counting segment (yellow) + flow-direction arrow (orange) at midpoint."""
    thickness = 4 if presentation_mode else 2
    cv2.line(frame, start, end, (0, 0, 0), thickness + 2)
    cv2.line(frame, start, end, LINE_COLOR, thickness)
    cv2.circle(frame, start, 6, (0, 255, 0), -1)
    cv2.circle(frame, end, 6, (0, 0, 255), -1)

    mx = (start[0] + end[0]) // 2
    my = (start[1] + end[1]) // 2
    tip = arrow_tip(start, end, direction)  # type: ignore[arg-type]

    if direction == "any":
        cv2.putText(
            frame,
            "↔ both ways",
            (mx - 30, my - 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            ARROW_COLOR,
            1,
            cv2.LINE_AA,
        )
    else:
        cv2.arrowedLine(frame, (mx, my), tip, ARROW_COLOR, thickness, tipLength=0.45)
        cv2.putText(
            frame,
            "flow →",
            (tip[0] + 6, tip[1] + 4),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            ARROW_COLOR,
            1,
            cv2.LINE_AA,
        )

    label = f"{line_id}: {count} vehicle(s) crossed"
    sub = f"[{direction}]"
    cv2.putText(
        frame,
        label,
        (mx + 8, my + 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5 if presentation_mode else 0.42,
        (255, 255, 255),
        2 if presentation_mode else 1,
        cv2.LINE_AA,
    )
    if presentation_mode:
        cv2.putText(
            frame,
            sub,
            (mx + 8, my + 42),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            (200, 200, 200),
            1,
            cv2.LINE_AA,
        )


def draw_profile_legend(
    cv2: Any,
    frame: Any,
    *,
    profile: CameraProfile,
    style_edge_margin: int,
    footer_reserve: int,
) -> None:
    """Explain ROI, counting line, and orange arrow on the annotated video."""
    h, w = frame.shape[:2]
    m = style_edge_margin
    legend_h = 132
    x1, y1 = m, h - footer_reserve - legend_h
    x2, y2 = w - m, h - footer_reserve

    overlay = frame.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.75, frame, 0.25, 0, frame)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (80, 80, 80), 1)

    font = cv2.FONT_HERSHEY_SIMPLEX
    lines = [
        "Legend:",
        "Green fill = counting zone (ROI)",
        "Yellow line = virtual detector (foot point must cross)",
        "Orange dot on each car = point used for +1 count",
        "Orange arrow = count direction (or both ways)",
    ]
    y = y1 + 22
    for i, text in enumerate(lines):
        color = (0, 220, 255) if i == 0 else (220, 220, 220)
        scale = 0.52 if i == 0 else 0.44
        cv2.putText(frame, text, (x1 + 12, y), font, scale, color, 1, cv2.LINE_AA)
        y += 22


def draw_camera_profile(
    cv2: Any,
    frame: Any,
    profile: CameraProfile,
    *,
    flow_counts: dict[str, int],
    lane_counts: dict[str, int],
    presentation_mode: bool,
) -> None:
    preset_label = profile.camera_id if profile.is_custom else "default"
    draw_roi_polygon(
        cv2,
        frame,
        profile.roi_polygon,
        preset=f"profile:{preset_label}",
        presentation_mode=presentation_mode,
    )
    for idx, lane in enumerate(profile.lanes):
        color = LANE_COLORS[idx % len(LANE_COLORS)]
        draw_lane_polygon(
            cv2,
            frame,
            lane.polygon,
            label=lane.id,
            color=color,
            count=lane_counts.get(lane.id, 0),
            presentation_mode=presentation_mode,
        )
    for line in profile.counting_lines:
        draw_counting_line_segment(
            cv2,
            frame,
            start=line.start,
            end=line.end,
            line_id=line.id,
            direction=line.direction,
            count=flow_counts.get(line.id, 0),
            presentation_mode=presentation_mode,
        )
