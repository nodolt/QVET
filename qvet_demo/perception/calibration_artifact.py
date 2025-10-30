"""Operator-facing calibration overlay image and markdown report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from qvet_demo.config.camera_profile import CameraProfile
from qvet_demo.config.settings import CALIBRATION_REPORT_MD, REPO_ROOT
from qvet_demo.perception.line_geometry import arrow_tip

# BGR
PANEL_BG = (24, 24, 28)
PANEL_ACCENT = (0, 200, 255)
ROI_FILL = (50, 140, 60)
ROI_BORDER = (0, 220, 120)
LINE_COLOR = (0, 220, 255)
ARROW_COLOR = (0, 140, 255)
IGNORED_TINT = (30, 30, 35)
LABEL_BG = (20, 20, 20)


def _scale(frame_h: int, frame_w: int, base: float = 1080.0) -> float:
    return max(frame_h, frame_w) / base


def _filled_label(
    cv2: Any,
    frame: Any,
    text: str,
    org: tuple[int, int],
    *,
    scale: float,
    color: tuple[int, int, int] = (255, 255, 255),
    bg: tuple[int, int, int] = LABEL_BG,
    thickness: int = 2,
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    x, y = org
    pad = max(6, int(8 * scale))
    cv2.rectangle(frame, (x - pad, y - th - pad), (x + tw + pad, y + baseline + pad), bg, -1)
    cv2.rectangle(frame, (x - pad, y - th - pad), (x + tw + pad, y + baseline + pad), (90, 90, 90), 1)
    cv2.putText(frame, text, (x, y), font, scale, color, thickness, cv2.LINE_AA)


def _direction_label(direction: str) -> str:
    if direction == "down":
        return "Direction: DOWN (toward bottom of image)"
    if direction == "up":
        return "Direction: UP (toward top of image)"
    return "Direction: ANY (both ways, one count per track)"


def shade_outside_roi(
    cv2: Any,
    frame: Any,
    polygon: list[tuple[int, int]],
    *,
    outside_brightness: float = 0.28,
) -> Any:
    """Darken pixels outside the ROI polygon."""
    import numpy as np

    h, w = frame.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    pts = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
    cv2.fillPoly(mask, [pts], 255)
    dimmed = (frame.astype(np.float32) * outside_brightness).astype(np.uint8)
    mask3 = cv2.merge([mask, mask, mask])
    blended = np.where(mask3 > 0, frame, dimmed)
    return blended


def _roi_centroid(polygon: list[tuple[int, int]]) -> tuple[int, int]:
    cx = int(sum(p[0] for p in polygon) / len(polygon))
    cy = int(sum(p[1] for p in polygon) / len(polygon))
    return cx, cy


def _draw_roi_labels(cv2: Any, frame: Any, polygon: list[tuple[int, int]], sf: float) -> None:
    import numpy as np

    pts = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
    overlay = frame.copy()
    cv2.fillPoly(overlay, [pts], ROI_FILL)
    cv2.addWeighted(overlay, 0.22, frame, 0.78, 0, frame)
    cv2.polylines(frame, [pts], isClosed=True, color=ROI_BORDER, thickness=max(3, int(4 * sf)))

    cx, cy = _roi_centroid(polygon)
    _filled_label(
        cv2,
        frame,
        "ROI: traffic-relevant road area",
        (max(12, cx - 180), max(40, cy - 40)),
        scale=0.72 * sf,
        color=(220, 255, 220),
        bg=(30, 70, 35),
    )
    _filled_label(
        cv2,
        frame,
        "Vehicles here -> occupancy / density",
        (max(12, cx - 200), max(70, cy)),
        scale=0.55 * sf,
        color=(200, 230, 200),
    )


def _draw_ignored_labels(cv2: Any, frame: Any, polygon: list[tuple[int, int]], sf: float) -> None:
    h, w = frame.shape[:2]
    corners = [
        (16, 40),
        (w - 280, 40),
        (16, h - 24),
        (w - 280, h - 80),
    ]
    cx, cy = _roi_centroid(polygon)
    for x, y in corners:
        if not _point_in_polygon(x, y, polygon):
            _filled_label(
                cv2,
                frame,
                "IGNORED: outside ROI",
                (x, y),
                scale=0.58 * sf,
                color=(160, 160, 170),
                bg=(45, 45, 50),
            )


def _point_in_polygon(x: int, y: int, polygon: list[tuple[int, int]]) -> bool:
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1):
            inside = not inside
    return inside


def _draw_counting_line_overlay(
    cv2: Any,
    frame: Any,
    *,
    start: tuple[int, int],
    end: tuple[int, int],
    line_id: str,
    direction: str,
    sf: float,
) -> None:
    thickness = max(4, int(5 * sf))
    cv2.line(frame, start, end, (0, 0, 0), thickness + 3)
    cv2.line(frame, start, end, LINE_COLOR, thickness)
    cv2.circle(frame, start, max(8, int(10 * sf)), (0, 255, 80), -1)
    cv2.circle(frame, end, max(8, int(10 * sf)), (80, 80, 255), -1)

    mx = (start[0] + end[0]) // 2
    my = (start[1] + end[1]) // 2
    tip = arrow_tip(start, end, direction)  # type: ignore[arg-type]
    if direction == "any":
        _filled_label(cv2, frame, "both ways", (mx - 40, my - 50), scale=0.5 * sf, color=ARROW_COLOR)
    else:
        cv2.arrowedLine(frame, (mx, my), tip, ARROW_COLOR, thickness, tipLength=0.4)

    _filled_label(
        cv2,
        frame,
        "Counting line: virtual detector",
        (mx - 20, my + 24),
        scale=0.62 * sf,
        color=(255, 255, 220),
        bg=(40, 50, 55),
    )
    _filled_label(
        cv2,
        frame,
        _direction_label(direction),
        (mx - 20, my + 24 + int(32 * sf)),
        scale=0.5 * sf,
        color=ARROW_COLOR,
    )
    _filled_label(
        cv2,
        frame,
        f"Line ID: {line_id}  |  foot-point cross = +1 flow",
        (mx - 20, my + 24 + int(64 * sf)),
        scale=0.48 * sf,
        color=(220, 220, 220),
    )


def _draw_info_panel(
    cv2: Any,
    frame: Any,
    profile: CameraProfile,
    *,
    video_path: str | None,
    sf: float,
) -> int:
    """Draw top panel; return panel height in pixels."""
    h, w = frame.shape[:2]
    panel_h = max(200, int(h * 0.26))
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, panel_h), PANEL_BG, -1)
    cv2.addWeighted(overlay, 0.88, frame, 0.12, 0, frame)
    cv2.line(frame, (0, panel_h), (w, panel_h), PANEL_ACCENT, max(2, int(3 * sf)))

    font = cv2.FONT_HERSHEY_SIMPLEX
    title_scale = 1.05 * sf
    body_scale = 0.58 * sf
    x0, y = 24, 42
    cv2.putText(
        frame,
        "QVET.AI Camera Calibration",
        (x0, y),
        font,
        title_scale,
        (255, 255, 255),
        max(2, int(3 * sf)),
        cv2.LINE_AA,
    )
    y += int(44 * sf)
    cv2.putText(frame, f"Camera ID: {profile.camera_id}", (x0, y), font, body_scale, PANEL_ACCENT, 2, cv2.LINE_AA)
    y += int(30 * sf)
    if video_path:
        vid_name = Path(video_path).name
        cv2.putText(frame, f"Video: {vid_name}", (x0, y), font, body_scale * 0.95, (200, 200, 200), 1, cv2.LINE_AA)
        y += int(26 * sf)

    cv2.putText(
        frame,
        f"ROI polygon: {len(profile.roi_polygon)} points",
        (x0, y),
        font,
        body_scale,
        (220, 255, 220),
        1,
        cv2.LINE_AA,
    )
    y += int(28 * sf)

    lines_text = (
        f"Counting lines: {len(profile.counting_lines)}"
        if profile.counting_lines
        else "Counting lines: none (add during calibration)"
    )
    cv2.putText(frame, lines_text, (x0, y), font, body_scale, (255, 255, 200), 1, cv2.LINE_AA)
    y += int(26 * sf)
    for line in profile.counting_lines:
        cv2.putText(
            frame,
            f"  - {line.id}: {_direction_label(line.direction)}",
            (x0, y),
            font,
            body_scale * 0.92,
            (200, 200, 200),
            1,
            cv2.LINE_AA,
        )
        y += int(24 * sf)

    purpose_x = w // 2
    cv2.putText(
        frame,
        "Purpose:",
        (purpose_x, 42 + int(44 * sf)),
        font,
        body_scale,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    purposes = [
        "ROI  ->  occupancy / density (vehicles in zone now)",
        "Line ->  flow rate (cumulative crossings)",
        "Feeds normalized TrafficState -> decision engine",
    ]
    py = 72 + int(44 * sf)
    for line in purposes:
        cv2.putText(frame, line, (purpose_x, py), font, body_scale * 0.95, (190, 220, 255), 1, cv2.LINE_AA)
        py += int(26 * sf)

    return panel_h


def draw_calibration_artifact(
    cv2: Any,
    frame: Any,
    profile: CameraProfile,
    *,
    video_path: str | None = None,
) -> Any:
    """Render operator-facing calibration overlay on a copy of the frame."""
    import numpy as np

    out = frame.copy()
    h, w = out.shape[:2]
    sf = _scale(h, w)

    _draw_info_panel(cv2, out, profile, video_path=video_path, sf=sf)
    out = shade_outside_roi(cv2, out, profile.roi_polygon, outside_brightness=0.32)
    _draw_roi_labels(cv2, out, profile.roi_polygon, sf)
    _draw_ignored_labels(cv2, out, profile.roi_polygon, sf)

    for line in profile.counting_lines:
        _draw_counting_line_overlay(
            cv2,
            out,
            start=line.start,
            end=line.end,
            line_id=line.id,
            direction=line.direction,
            sf=sf,
        )

    for idx, lane in enumerate(profile.lanes):
        import numpy as np

        pts = np.array(lane.polygon, dtype=np.int32).reshape((-1, 1, 2))
        color = (180, 100, 40) if idx % 2 == 0 else (40, 140, 200)
        cv2.polylines(out, [pts], isClosed=True, color=color, thickness=2)
        cx, cy = _roi_centroid(lane.polygon)
        _filled_label(
            cv2,
            out,
            f"Lane: {lane.id} (optional density)",
            (cx - 80, cy),
            scale=0.48 * sf,
            color=(255, 255, 255),
        )

    return out


def build_calibration_report_markdown(
    profile: CameraProfile,
    *,
    video_path: str | None = None,
    profile_path: Path | None = None,
    overlay_path: Path | None = None,
) -> str:
    def rel(p: Path | None) -> str:
        if p is None:
            return " - "
        try:
            return str(p.relative_to(REPO_ROOT))
        except ValueError:
            return str(p)

    lines_cfg = "\n".join(
        f"| `{ln.id}` | `{ln.direction}` | ({ln.start[0]}, {ln.start[1]}) → ({ln.end[0]}, {ln.end[1]}) |"
        for ln in profile.counting_lines
    ) or "| _none_ |  -  |  -  |"

    return f"""# QVET.AI Camera Calibration Report

**Camera ID:** `{profile.camera_id}`  
**Video:** `{video_path or " - "}`  
**Profile:** `{rel(profile_path)}`  
**Overlay image:** `{rel(overlay_path)}`

---

## Why calibration is needed

YOLO detects vehicles across the **entire frame**  -  sidewalks, parking, distant background, and opposite lanes.  
City traffic control only cares about **your approach** and **vehicles crossing a specific detector line**.

Calibration is done **once per camera angle** and saved as YAML. Every perception run reuses it for accurate, explainable metrics.

---

## What the ROI means

| Concept | Meaning |
|--------|---------|
| **ROI** | Polygon over the **traffic-relevant road surface** |
| **Inside ROI** | Vehicles counted for **occupancy** and **density** (how crowded the zone is now) |
| **Outside ROI** | **Ignored**  -  shaded darker on the overlay image |

**Maps to QVET.AI state:** `visible_vehicles_now`, `confirmed_tracks`, `occupancy` / density estimate.

---

## What the counting line means

| Concept | Meaning |
|--------|---------|
| **Yellow line** | Virtual detector placed **across the lane** where wheels pass |
| **Orange direction** | Which crossings increment flow (`up`, `down`, or `any`) |
| **Foot point** | Bottom-center of each vehicle track must cross the line for +1 |

**Maps to QVET.AI state:** `flow_count_total`, `flow_by_line`, and `flow_rate` fed to the decision engine.

---

## How this improves accuracy

1. **Fewer false positives**  -  parked cars and pedestrians outside the road are excluded.  
2. **Stable flow counts**  -  segment crossing with direction avoids generic horizontal lines that miss angled traffic.  
3. **Operator-visible geometry**  -  overlay + this report document exactly what the system measures.  
4. **Reproducible**  -  same profile on every demo run; no manual re-clicking.

---

## Profile summary

| Item | Value |
|------|-------|
| ROI points | {len(profile.roi_polygon)} vertices |
| Counting lines | {len(profile.counting_lines)} |
| Lane polygons | {len(profile.lanes)} |

### Counting lines

| Line ID | Direction | Segment (image coords) |
|---------|-----------|-------------------------|
{lines_cfg}

### Direction reference

- **up**  -  count vehicles crossing toward the **top** of the image  
- **down**  -  count toward the **bottom**  
- **any**  -  one count per track when crossing either way (total volume)

---

## Pipeline mapping

```
Camera video
    → YOLO + tracking (inside ROI)
    → Normalized TrafficState
        • occupancy from vehicles in ROI
        • flow from counting-line crossings
    → Decision engine / SUMO validation / dashboard
```

---

## Next step

```powershell
python -m qvet_demo.cli.qvet camera --video {video_path or "<video>"} --presentation-mode --camera-profile {rel(profile_path)}
```

Open **`{rel(overlay_path)}`** during recording to help operators inspect ROI, line, and ignored areas.
"""


def write_calibration_artifacts(
    cv2: Any,
    frame: Any,
    profile: CameraProfile,
    *,
    overlay_path: Path,
    report_path: Path = CALIBRATION_REPORT_MD,
    video_path: str | None = None,
    profile_path: Path | None = None,
) -> tuple[Path, Path]:
    overlay_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    artifact = draw_calibration_artifact(cv2, frame, profile, video_path=video_path)
    cv2.imwrite(str(overlay_path), artifact)
    report_path.write_text(
        build_calibration_report_markdown(
            profile,
            video_path=video_path,
            profile_path=profile_path,
            overlay_path=overlay_path,
        ),
        encoding="utf-8",
    )
    return overlay_path, report_path
