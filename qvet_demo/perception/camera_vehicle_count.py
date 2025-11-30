"""Optional camera-based vehicle counting demo for QVET.AI."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qvet_demo import __version__
from qvet_demo.config.camera_profile import resolve_profile
from qvet_demo.config.settings import CAMERA_ANNOTATED_MP4, CAMERA_COUNTS_CSV, VEHICLE_CLASSES
from qvet_demo.perception.perception_pipeline import CameraPerceptionPipeline
from qvet_demo.perception.profile_viz import draw_camera_profile, draw_profile_legend
from qvet_demo.perception.roi import ROI_PRESETS
from qvet_demo.perception.vehicle_detector import (
    CLASS_COLORS,
    COUNTING_LINE_ACCENT,
    COUNTING_LINE_COLOR,
    DEFAULT_BOX_COLOR,
    is_vehicle_class,
    run_tracking,
)
from qvet_demo.perception.state_confidence import compute_state_confidence
from qvet_demo.state.state_adapter import format_camera_state_example, from_camera_frame
from qvet_demo.telemetry.demo_report import write_demo_report
from qvet_demo.telemetry.event_logger import get_logger


@dataclass
class VizStyle:
    """Visual parameters for annotated output."""

    box_thickness: int
    label_font_scale: float
    label_thickness: int
    banner_font_scale: float
    banner_thickness: int
    line_thickness: int
    center_radius: int
    trail_length: int
    trail_thickness: int
    min_box_area_ratio: float
    banner_height: int
    footer_height: int
    legend_width: int
    panel_alpha: float
    edge_margin: int

    @classmethod
    def from_flags(cls, presentation_mode: bool, frame_area: int) -> VizStyle:
        if presentation_mode:
            return cls(
                box_thickness=4,
                label_font_scale=0.75,
                label_thickness=2,
                banner_font_scale=0.85,
                banner_thickness=2,
                line_thickness=5,
                center_radius=6,
                trail_length=18,
                trail_thickness=3,
                min_box_area_ratio=0.0008,
                banner_height=240,
                footer_height=52,
                legend_width=420,
                panel_alpha=0.78,
                edge_margin=20,
            )
        return cls(
            box_thickness=3,
            label_font_scale=0.62,
            label_thickness=2,
            banner_font_scale=0.72,
            banner_thickness=2,
            line_thickness=4,
            center_radius=5,
            trail_length=12,
            trail_thickness=2,
            min_box_area_ratio=0.0004,
            banner_height=168,
            footer_height=44,
            legend_width=360,
            panel_alpha=0.74,
            edge_margin=16,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Camera-based vehicle counting demo (YOLOv8).")
    parser.add_argument("--video", required=True, help="Path to input video file, e.g. sample.mp4")
    parser.add_argument(
        "--model",
        default="yolov8n.pt",
        help="Ultralytics YOLO model name or path (default: yolov8n.pt)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=CAMERA_COUNTS_CSV,
        help="CSV file for per-frame vehicle count results.",
    )
    parser.add_argument(
        "--annotated-output",
        type=Path,
        default=CAMERA_ANNOTATED_MP4,
        help="Output path for annotated presentation video.",
    )
    parser.add_argument(
        "--log-every",
        type=int,
        default=30,
        help="Print presentation logs every N frames (default: 30).",
    )
    parser.add_argument(
        "--count-line-ratio",
        type=float,
        default=0.55,
        help="Horizontal counting line position as fraction of frame height (default: 0.55).",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=None,
        help="Minimum detection confidence (default: 0.45 in presentation mode, else 0.35).",
    )
    parser.add_argument(
        "--camera-profile",
        type=Path,
        default=None,
        help="YAML camera calibration profile (ROI, counting lines, lanes).",
    )
    parser.add_argument(
        "--roi-preset",
        choices=ROI_PRESETS,
        default="center-road",
        help="Fallback ROI when no --camera-profile (default: center-road).",
    )
    parser.add_argument(
        "--count-direction",
        choices=("any", "up", "down"),
        default="any",
        help="Line crossing direction: any, up (bottom-to-top), down (top-to-bottom).",
    )
    parser.add_argument(
        "--min-track-age",
        type=int,
        default=3,
        help="Frames a track must persist before counting / crossing (default: 3).",
    )
    parser.add_argument(
        "--min-box-area",
        type=int,
        default=900,
        help="Ignore boxes smaller than this pixel area (default: 900).",
    )
    parser.add_argument(
        "--debug-detections",
        action="store_true",
        help="Draw ignored detections (outside ROI, too small) in gray.",
    )
    parser.add_argument(
        "--presentation-mode",
        action="store_true",
        help="Larger text, thicker boxes, stronger overlays for live demos.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Show annotated video live while processing.",
    )
    return parser.parse_args()


def resolve_conf_threshold(args: argparse.Namespace) -> float:
    if args.conf is not None:
        return min(max(float(args.conf), 0.05), 0.95)
    default = 0.45 if args.presentation_mode else 0.35
    return default


def friendly_missing_deps() -> int:
    print("[Camera Input] Required dependencies are missing.", file=sys.stderr)
    print("[Camera Input] Activate .venv, then install:", file=sys.stderr)
    print("  pip install ultralytics opencv-python", file=sys.stderr)
    return 1


def make_video_writer(
    cv2: Any,
    output_path: Path,
    fps: float,
    frame_width: int,
    frame_height: int,
):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    codecs = ("mp4v", "avc1", "XVID")
    for codec in codecs:
        fourcc = cv2.VideoWriter_fourcc(*codec)
        writer = cv2.VideoWriter(str(output_path), fourcc, fps, (frame_width, frame_height))
        if writer.isOpened():
            return writer, codec
        writer.release()
    raise RuntimeError(
        "Could not create video writer for MP4 output. "
        "Tried codecs mp4v, avc1, XVID."
    )


def blend_panel(
    cv2: Any,
    frame: Any,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    *,
    fill_color: tuple[int, int, int] = (18, 18, 18),
    alpha: float = 0.75,
    border_color: tuple[int, int, int] | None = (60, 60, 60),
) -> None:
    """Draw a semi-transparent panel with optional border for analytics overlays."""
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
    if x2 <= x1 or y2 <= y1:
        return
    roi = frame[y1:y2, x1:x2]
    overlay = roi.copy()
    cv2.rectangle(overlay, (0, 0), (x2 - x1, y2 - y1), fill_color, -1)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)
    if border_color is not None:
        cv2.rectangle(frame, (x1, y1), (x2, y2), border_color, 1)


def draw_filled_label(
    cv2: Any,
    frame: Any,
    text: str,
    origin: tuple[int, int],
    *,
    font_scale: float,
    thickness: int,
    text_color: tuple[int, int, int] = (255, 255, 255),
    bg_color: tuple[int, int, int],
    padding: int = 6,
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), baseline = cv2.getTextSize(text, font, font_scale, thickness)
    x, y = origin
    x1 = max(x, 0)
    y1 = max(y - th - padding, 0)
    x2 = min(x + tw + padding * 2, frame.shape[1] - 1)
    y2 = min(y + baseline + padding, frame.shape[0] - 1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), bg_color, -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), text_color, 1)
    cv2.putText(
        frame,
        text,
        (x1 + padding, y2 - padding - baseline // 2),
        font,
        font_scale,
        text_color,
        thickness,
        cv2.LINE_AA,
    )


def draw_top_banner(
    cv2: Any,
    frame: Any,
    *,
    style: VizStyle,
    camera_id: str,
    visible_vehicles_now: int,
    confirmed_tracks: int,
    total_crossed_all: int,
    occupancy_estimate: str,
    vehicles_per_min: float,
    frame_idx: int,
    tracking_status: str,
    new_crossings_frame: int = 0,
    flow_by_line: dict[str, int] | None = None,
) -> None:
    h, w = frame.shape[:2]
    m = style.edge_margin
    banner_h = min(style.banner_height, h // 3)
    blend_panel(cv2, frame, m, m, w - m, banner_h, alpha=style.panel_alpha)
    cv2.line(frame, (m, banner_h), (w - m, banner_h), (0, 200, 255), 2)

    font = cv2.FONT_HERSHEY_SIMPLEX
    fs = style.banner_font_scale
    th = style.banner_thickness
    accent = (0, 220, 255)
    white = (255, 255, 255)
    dim = (190, 190, 190)
    row_gap = int(30 * (fs / 0.72))

    lines: list[tuple[str, tuple[int, int, int], float]] = [
        (f"QVET.AI | {camera_id}", accent, fs + 0.1),
        (f"In zone now: {visible_vehicles_now}   Stable tracks: {confirmed_tracks}", white, fs),
        (
            f"Crossed detector (total): {total_crossed_all}   Rate: {vehicles_per_min:.1f} veh/min",
            white,
            fs - 0.05,
        ),
        (f"Occupancy (ROI): {occupancy_estimate}", dim, fs - 0.05),
    ]
    if new_crossings_frame > 0:
        lines.append((f"+{new_crossings_frame} crossing(s) this frame", (0, 200, 255), fs - 0.02))
    if flow_by_line and len(flow_by_line) > 1:
        for line_id, count in flow_by_line.items():
            lines.append((f"  {line_id}: {count} crossed", dim, fs - 0.12))
    lines.append((f"Frame {frame_idx} | {tracking_status}", dim, fs - 0.12))

    y = m + 28
    for text, color, scale in lines:
        cv2.putText(frame, text, (m + 12, y), font, scale, color, th, cv2.LINE_AA)
        y += row_gap


def draw_footer(cv2: Any, frame: Any, style: VizStyle) -> None:
    h, w = frame.shape[:2]
    m = style.edge_margin
    footer_h = style.footer_height
    y1 = h - footer_h - m
    blend_panel(cv2, frame, m, y1, w - m, h - m, alpha=style.panel_alpha)
    cv2.line(frame, (m, y1), (w - m, y1), (0, 200, 255), 1)

    text = "Real-world traffic state extraction for QVET.AI"
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = style.banner_font_scale * 0.62
    cv2.putText(
        frame,
        text,
        (m + 14, h - m - 14),
        font,
        scale,
        (230, 230, 230),
        style.banner_thickness,
        cv2.LINE_AA,
    )


def draw_bottom_legend(cv2: Any, frame: Any, style: VizStyle) -> None:
    """Bottom-right legend with color swatches."""
    h, w = frame.shape[:2]
    m = style.edge_margin
    footer_reserve = style.footer_height + m + 8
    legend_w = min(style.legend_width, w - 2 * m)
    legend_h = 100 if style.box_thickness >= 4 else 88
    x2 = w - m
    x1 = x2 - legend_w
    y2 = h - footer_reserve
    y1 = y2 - legend_h

    blend_panel(cv2, frame, x1, y1, x2, y2, alpha=style.panel_alpha)

    font = cv2.FONT_HERSHEY_SIMPLEX
    fs = style.banner_font_scale * 0.48
    th = 1
    pad_x = x1 + 14
    swatch = 14
    row_h = 24
    y = y1 + 22

    entries = [
        (DEFAULT_BOX_COLOR, "Box = stable vehicle track"),
        ((0, 140, 255), "Orange dot = counting point"),
        (COUNTING_LINE_COLOR, "Yellow line = virtual detector"),
    ]

    for idx, (color, label) in enumerate(entries):
        sy1 = y - swatch + 4
        sy2 = y + 4
        cv2.rectangle(frame, (pad_x, sy1), (pad_x + swatch, sy2), color, -1)
        if idx == 1:
            cv2.line(
                frame,
                (pad_x + 2, sy1 + swatch // 2),
                (pad_x + swatch - 2, sy1 + swatch // 2),
                COUNTING_LINE_ACCENT,
                3,
            )
        cv2.rectangle(frame, (pad_x, sy1), (pad_x + swatch, sy2), (255, 255, 255), 1)
        cv2.putText(
            frame,
            label,
            (pad_x + swatch + 10, y + 2),
            font,
            fs,
            (235, 235, 235),
            th,
            cv2.LINE_AA,
        )
        y += row_h


def draw_analytics_chrome(
    cv2: Any,
    frame: Any,
    *,
    style: VizStyle,
    profile: object,
    presentation_mode: bool,
    visible_vehicles_now: int,
    confirmed_tracks: int,
    total_crossed_all: int,
    occupancy_estimate: str,
    vehicles_per_min: float,
    frame_idx: int,
    tracking_status: str,
    flow_by_line: dict[str, int],
    lane_counts: dict[str, int],
    new_crossings_frame: int = 0,
) -> None:
    """Compose profile overlay + HUD."""
    from qvet_demo.config.camera_profile import CameraProfile

    assert isinstance(profile, CameraProfile)
    draw_camera_profile(
        cv2,
        frame,
        profile,
        flow_counts=flow_by_line,
        lane_counts=lane_counts,
        presentation_mode=presentation_mode,
    )
    draw_top_banner(
        cv2,
        frame,
        style=style,
        camera_id=profile.camera_id,
        visible_vehicles_now=visible_vehicles_now,
        confirmed_tracks=confirmed_tracks,
        total_crossed_all=total_crossed_all,
        occupancy_estimate=occupancy_estimate,
        vehicles_per_min=vehicles_per_min,
        frame_idx=frame_idx,
        tracking_status=tracking_status,
        new_crossings_frame=new_crossings_frame,
        flow_by_line=flow_by_line,
    )
    if presentation_mode and profile.is_custom:
        draw_profile_legend(
            cv2,
            frame,
            profile=profile,
            style_edge_margin=style.edge_margin,
            footer_reserve=style.footer_height + style.edge_margin + 8,
        )
    else:
        draw_bottom_legend(cv2, frame, style)
    draw_footer(cv2, frame, style)


def draw_counting_line(
    cv2: Any,
    frame: Any,
    line_y: int,
    frame_width: int,
    style: VizStyle,
) -> None:
    m = style.edge_margin
    thickness = style.line_thickness
    shadow_color = (0, 0, 0)

    cv2.line(
        frame,
        (m, line_y + 2),
        (frame_width - m, line_y + 2),
        shadow_color,
        thickness + 2,
    )
    cv2.line(
        frame,
        (m, line_y),
        (frame_width - m, line_y),
        COUNTING_LINE_COLOR,
        thickness,
    )
    cv2.line(
        frame,
        (m, line_y - 1),
        (frame_width - m, line_y - 1),
        COUNTING_LINE_ACCENT,
        max(1, thickness - 2),
    )

    label = "Counting Line"
    label_x = m + 12
    label_y = line_y - 14 if line_y > 50 else line_y + 36
    draw_filled_label(
        cv2,
        frame,
        label,
        (label_x, label_y),
        font_scale=0.65 if style.box_thickness >= 4 else 0.55,
        thickness=2,
        bg_color=(0, 0, 180),
        text_color=(255, 255, 255),
    )


def draw_debug_detection(
    cv2: Any,
    frame: Any,
    *,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    reason: str,
) -> None:
    color = (100, 100, 100)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 1)
    cv2.putText(
        frame,
        reason,
        (x1, max(y1 - 4, 12)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.4,
        color,
        1,
        cv2.LINE_AA,
    )


def draw_vehicle_detection(
    cv2: Any,
    frame: Any,
    *,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    class_name: str,
    conf: float,
    track_id: int | None,
    style: VizStyle,
    trail_points: list[tuple[int, int]] | None,
    count_x: int,
    count_y: int,
    confirmed: bool = True,
    just_crossed_line: str | None = None,
) -> None:
    color = CLASS_COLORS.get(class_name, DEFAULT_BOX_COLOR)
    if not confirmed:
        color = tuple(int(c * 0.65) for c in color)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, style.box_thickness)

    anchor_color = (0, 140, 255)
    cv2.circle(frame, (count_x, count_y), style.center_radius + 2, anchor_color, -1)
    cv2.circle(frame, (count_x, count_y), style.center_radius + 3, (255, 255, 255), 1)

    if trail_points and len(trail_points) >= 2:
        pts = trail_points[-style.trail_length :]
        for i in range(1, len(pts)):
            alpha = i / len(pts)
            trail_color = (
                int(color[0] * alpha),
                int(color[1] * alpha),
                int(color[2] * alpha),
            )
            cv2.line(frame, pts[i - 1], pts[i], trail_color, style.trail_thickness, cv2.LINE_AA)

    if track_id is not None:
        if not confirmed:
            label = f"#{track_id} confirming"
        elif just_crossed_line:
            label = f"#{track_id} {class_name} +1"
        else:
            label = f"#{track_id} {class_name}"
    else:
        label = class_name

    label_y = y1 - 8 if y1 > 40 else y2 + 28
    dark_bg = tuple(max(0, c // 3) for c in color)
    draw_filled_label(
        cv2,
        frame,
        label,
        (x1, label_y),
        font_scale=style.label_font_scale,
        thickness=style.label_thickness,
        text_color=(255, 255, 255),
        bg_color=dark_bg,
    )


def main() -> int:
    args = parse_args()

    try:
        import cv2
    except ModuleNotFoundError:
        return friendly_missing_deps()

    try:
        from ultralytics import YOLO
    except ModuleNotFoundError:
        return friendly_missing_deps()

    video_path = Path(args.video)
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    conf_threshold = resolve_conf_threshold(args)
    log = get_logger()

    log.boot(f"QVET.AI camera perception pipeline v{__version__}")
    profile_hint = str(args.camera_profile) if args.camera_profile else f"fallback:{args.roi_preset}"
    log.boot(
        f"model={args.model} video={video_path} profile={profile_hint} conf>={conf_threshold:.2f}"
    )
    log.perception(f"loading model={args.model}")
    model = YOLO(args.model)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if fps <= 0:
        fps = 30.0

    frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    if frame_width <= 0 or frame_height <= 0:
        raise RuntimeError("Could not determine video frame size.")

    style = VizStyle.from_flags(args.presentation_mode, frame_width * frame_height)
    min_box_area = max(int(args.min_box_area), 1)
    profile = resolve_profile(
        profile_path=args.camera_profile,
        frame_width=frame_width,
        frame_height=frame_height,
        roi_preset=args.roi_preset,
        count_line_ratio=args.count_line_ratio,
        count_direction=args.count_direction,
        video=str(video_path),
    )
    pipeline = CameraPerceptionPipeline(
        profile,
        min_track_age=max(int(args.min_track_age), 1),
        min_box_area=min_box_area,
        trail_length=style.trail_length,
    )
    debug_draw = args.debug_detections
    line_ids = [line.id for line in profile.counting_lines]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.annotated_output.parent.mkdir(parents=True, exist_ok=True)
    video_writer, used_codec = make_video_writer(
        cv2=cv2,
        output_path=args.annotated_output,
        fps=fps,
        frame_width=frame_width,
        frame_height=frame_height,
    )

    fieldnames = [
        "frame",
        "timestamp_sec",
        "visible_vehicles_now",
        "confirmed_tracks",
        "total_crossed_all",
        *[f"crossed_{lid}" for lid in line_ids],
        *[f"lane_{lid}_count" for lid in [lane.id for lane in profile.lanes]],
        "car",
        "bus",
        "truck",
        "motorcycle",
        "density_estimate",
        "occupancy_estimate",
        "vehicles_per_min",
        "new_crossings_frame",
        "state_confidence",
    ]

    frame_idx = 0
    visible_history: list[int] = []
    confirmed_history: list[int] = []
    last_visible = 0
    last_confirmed = 0
    last_density = "low"
    last_total_crossed = 0
    last_flow_by_line: dict[str, int] = {lid: 0 for lid in line_ids}
    last_lane_density: dict[str, str] = {}
    sum_visible = 0
    show_enabled = args.show
    tracking_enabled = True
    tracking_status = "Active"

    mode_label = "presentation" if args.presentation_mode else "standard"
    lines_desc = ", ".join(f"{ln.id}({ln.direction})" for ln in profile.counting_lines)
    log.tracking(
        f"camera_id={profile.camera_id} lines=[{lines_desc}] "
        f"min_track_age={args.min_track_age} min_box_area={min_box_area}"
    )
    log.perception(
        f"mode={mode_label} profile={profile.profile_source} custom={profile.is_custom} "
        f"conf>={conf_threshold:.2f} fps={fps:.1f} {frame_width}x{frame_height}"
    )
    log.artifact(f"counts_csv={args.output}")
    log.artifact(f"annotated_video={args.annotated_output} codec={used_codec}")

    with args.output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        while True:
            ok, frame = cap.read()
            if not ok:
                break

            if tracking_enabled:
                result = run_tracking(model, frame, conf_threshold)
            else:
                result = model(frame, conf=conf_threshold, verbose=False)[0]

            has_ids = (
                result.boxes is not None
                and result.boxes.id is not None
                and len(result.boxes.id) > 0
            )

            detections: list = []
            metrics = None

            if (
                result.boxes is not None
                and result.boxes.cls is not None
                and result.boxes.conf is not None
                and result.boxes.xyxy is not None
            ):
                classes = result.boxes.cls.tolist()
                confidences = result.boxes.conf.tolist()
                boxes = result.boxes.xyxy.tolist()
                track_ids = (
                    result.boxes.id.int().tolist() if has_ids else [None] * len(boxes)
                )
                detections, metrics = pipeline.process_detections(
                    boxes=boxes,
                    classes=classes,
                    confidences=confidences,
                    track_ids=track_ids,
                    model=model,
                    conf_threshold=conf_threshold,
                    is_vehicle_class_fn=is_vehicle_class,
                    debug_detections=debug_draw,
                )

            if metrics is None:
                from qvet_demo.perception.perception_pipeline import FrameMetrics as _FrameMetrics

                metrics = _FrameMetrics()

            if frame_idx == 0 and metrics.visible_vehicles_now > 0 and not has_ids and tracking_enabled:
                log.tracking("track IDs unavailable  -  switching to fallback detection mode")
                tracking_enabled = False
                tracking_status = "Fallback Detection Mode"

            for det in detections:
                if det.draw_as_debug and debug_draw:
                    draw_debug_detection(
                        cv2,
                        frame,
                        x1=det.x1,
                        y1=det.y1,
                        x2=det.x2,
                        y2=det.y2,
                        reason=det.rejected_reason or "ignored",
                    )
                    continue
                if not det.draw_as_valid:
                    continue

                confirmed = det.track_id is None or pipeline.track_ages.is_confirmed(det.track_id)
                if not debug_draw and det.track_id is not None and not confirmed:
                    continue

                draw_vehicle_detection(
                    cv2,
                    frame,
                    x1=det.x1,
                    y1=det.y1,
                    x2=det.x2,
                    y2=det.y2,
                    class_name=det.class_name,
                    conf=det.conf,
                    track_id=det.track_id,
                    style=style,
                    trail_points=det.trail,
                    count_x=det.count_x,
                    count_y=det.count_y,
                    confirmed=confirmed,
                    just_crossed_line=det.just_crossed_line,
                )

            timestamp_sec = frame_idx / fps
            elapsed_min = max(timestamp_sec / 60.0, 1.0 / max(fps, 1.0))
            vehicles_per_min = metrics.total_crossed_all / elapsed_min

            draw_analytics_chrome(
                cv2,
                frame,
                style=style,
                profile=profile,
                presentation_mode=args.presentation_mode,
                visible_vehicles_now=metrics.visible_vehicles_now,
                confirmed_tracks=metrics.confirmed_tracks,
                total_crossed_all=metrics.total_crossed_all,
                occupancy_estimate=metrics.occupancy_estimate,
                vehicles_per_min=vehicles_per_min,
                frame_idx=frame_idx,
                tracking_status=tracking_status,
                flow_by_line=metrics.crossed_by_line,
                lane_counts=metrics.lane_counts,
                new_crossings_frame=metrics.new_crossings,
            )
            video_writer.write(frame)

            if show_enabled:
                try:
                    cv2.imshow("QVET.AI Camera Input Demo", frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        print("[Camera Input] Live display interrupted by user (q).")
                        break
                except cv2.error:
                    show_enabled = False
                    print("[Camera Input] Live preview unavailable. Continuing without --show.")

            visible_history.append(metrics.visible_vehicles_now)
            confirmed_history.append(metrics.confirmed_tracks)
            frame_confidence = compute_state_confidence(
                confirmed_tracks=metrics.confirmed_tracks,
                visible_vehicles=metrics.visible_vehicles_now,
                tracking_status=tracking_status,
                roi_preset=args.roi_preset,
                visible_history=visible_history[-90:],
                confirmed_history=confirmed_history[-90:],
                custom_profile=profile.is_custom,
            )

            row = {
                "frame": frame_idx,
                "timestamp_sec": round(timestamp_sec, 3),
                "visible_vehicles_now": metrics.visible_vehicles_now,
                "confirmed_tracks": metrics.confirmed_tracks,
                "total_crossed_all": metrics.total_crossed_all,
                "car": metrics.class_counts["car"],
                "bus": metrics.class_counts["bus"],
                "truck": metrics.class_counts["truck"],
                "motorcycle": metrics.class_counts["motorcycle"],
                "density_estimate": metrics.density_estimate,
                "occupancy_estimate": metrics.occupancy_estimate,
                "vehicles_per_min": round(vehicles_per_min, 2),
                "new_crossings_frame": metrics.new_crossings,
                "state_confidence": frame_confidence,
            }
            for lid in line_ids:
                row[f"crossed_{lid}"] = metrics.crossed_by_line.get(lid, 0)
            for lane in profile.lanes:
                row[f"lane_{lane.id}_count"] = metrics.lane_counts.get(lane.id, 0)
            writer.writerow(row)

            if frame_idx % max(args.log_every, 1) == 0:
                log.perception(
                    f"model={args.model} video={video_path.name} frame={frame_idx} "
                    f"visible={metrics.visible_vehicles_now} confirmed={metrics.confirmed_tracks} "
                    f"crossed_all={metrics.total_crossed_all} density={metrics.density_estimate} "
                    f"confidence={frame_confidence}"
                )
                if metrics.crossed_by_line:
                    log.tracking(f"flow_by_line={metrics.crossed_by_line}")
                log.tracking(
                    f"active_tracks={len(metrics.active_track_ids)} profile={profile.camera_id} "
                    f"status={tracking_status}"
                )

            sum_visible += metrics.visible_vehicles_now
            last_visible = metrics.visible_vehicles_now
            last_confirmed = metrics.confirmed_tracks
            last_density = metrics.density_estimate
            last_total_crossed = metrics.total_crossed_all
            last_flow_by_line = dict(metrics.crossed_by_line)
            last_lane_density = dict(metrics.lane_density)
            frame_idx += 1

    cap.release()
    video_writer.release()
    if args.show:
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass

    avg_visible = round(sum_visible / frame_idx, 2) if frame_idx else 0.0
    final_confidence = compute_state_confidence(
        confirmed_tracks=last_confirmed,
        visible_vehicles=last_visible,
        tracking_status=tracking_status,
        roi_preset=args.roi_preset,
        visible_history=visible_history,
        confirmed_history=confirmed_history,
        custom_profile=profile.is_custom,
    )

    traffic_state = from_camera_frame(
        camera_id=profile.camera_id,
        visible_vehicles=last_visible,
        total_crossed=last_total_crossed,
        density=last_density,
        confirmed_tracks=last_confirmed,
        state_confidence=final_confidence,
        flow_by_line=last_flow_by_line,
        lane_density=last_lane_density,
    )
    log.section("Normalized traffic state")
    log.state(traffic_state.summary_line())
    rows = [tuple(line.split("=", 1)) for line in format_camera_state_example(traffic_state)]  # type: ignore[misc]
    log.state_block("Camera -> decision engine", [(k, v) for k, v in rows])
    log.artifact(f"output_video={args.annotated_output}")
    log.artifact(f"output_csv={args.output}")

    if os.environ.get("QVET_DEMO_SEQUENCE", "").strip() not in ("1", "true", "yes"):
        report_path = write_demo_report()
        log.artifact(f"demo_report={report_path}")
        log.print_run_summary(
            mode="Camera Perception (calibrated profile)",
            input_desc=f"model={args.model} | profile={profile.camera_id} | video={video_path}",
            artifacts=[str(args.annotated_output), str(args.output), str(report_path)],
            key_results=[
                f"frames_processed={frame_idx}",
                f"avg_visible_in_roi={avg_visible}",
                f"final_visible={last_visible} confirmed_tracks={last_confirmed}",
                f"flow_total={last_total_crossed} by_line={last_flow_by_line}",
                f"density_estimate={last_density}",
                f"profile_custom={profile.is_custom} conf={conf_threshold:.2f}",
                f"state_confidence={final_confidence}",
                f"tracking={tracking_status}",
            ],
            pilot_notes=[
                "Calibrate once per camera with camera-calibrate --output-profile",
                f"lane_density={last_lane_density or last_density} queue={last_confirmed}",
                "Each counting line counts a track once in its configured direction",
            ],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
