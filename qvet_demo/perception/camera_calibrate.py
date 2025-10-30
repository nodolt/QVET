"""Camera calibration: interactive profile authoring + overlay images."""

from __future__ import annotations

import argparse
from pathlib import Path

from qvet_demo.config.camera_profile import build_default_profile, resolve_profile
from qvet_demo.config.settings import (
    CALIBRATION_FRAME_JPG,
    CALIBRATION_OVERLAY_JPG,
    CALIBRATION_REPORT_MD,
)
from qvet_demo.perception.calibration_artifact import write_calibration_artifacts
from qvet_demo.perception.interactive_calibrate import (
    default_camera_id_from_path,
    run_interactive_calibration,
)
from qvet_demo.perception.roi import ROI_PRESETS
from qvet_demo.telemetry.artifacts import ensure_output_dir
from qvet_demo.telemetry.event_logger import get_logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="QVET.AI camera calibration (profile + images).")
    parser.add_argument("--video", required=True, help="Path to input video file")
    parser.add_argument(
        "--output-profile",
        type=Path,
        default=None,
        help="Save interactive calibration to this YAML path",
    )
    parser.add_argument(
        "--camera-profile",
        type=Path,
        default=None,
        help="Load existing profile to render overlay (skip interactive clicks)",
    )
    parser.add_argument("--camera-id", default=None, help="camera_id in saved profile")
    parser.add_argument("--roi-preset", choices=ROI_PRESETS, default="center-road")
    parser.add_argument("--count-line-ratio", type=float, default=0.55)
    parser.add_argument("--count-direction", choices=("any", "up", "down"), default="any")
    parser.add_argument("--frame-output", type=Path, default=CALIBRATION_FRAME_JPG)
    parser.add_argument("--overlay-output", type=Path, default=CALIBRATION_OVERLAY_JPG)
    return parser.parse_args()


def print_calibration_instructions(profile_path: Path | None, frame_path: Path, overlay_path: Path) -> None:
    print()
    print("=" * 60)
    print("QVET.AI CAMERA CALIBRATION COMPLETE")
    print("=" * 60)
    print(f"  Frame:   {frame_path}")
    print(f"  Overlay: {overlay_path}")
    print(f"  Report:  outputs/calibration_report.md")
    if profile_path:
        print(f"  Profile: {profile_path}")
    print()
    print("Each real camera is calibrated once. The saved profile contains:")
    print("  - ROI polygon (traffic-relevant road area)")
    print("  - One or more counting lines (with direction for mixed traffic)")
    print("  - Optional lane polygons for lane-level density")
    print()
    print("Run perception with your profile:")
    print(
        "  python -m qvet_demo.cli.qvet camera --video <video> --presentation-mode "
        f"--camera-profile {profile_path or 'qvet_demo/config/camera_profiles/street.yaml'}"
    )
    print()


def main() -> None:
    args = parse_args()
    log = get_logger()

    try:
        import cv2
    except ModuleNotFoundError:
        print("[Calibration] pip install opencv-python")
        return

    video_path = Path(args.video)
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    ensure_output_dir()
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        raise RuntimeError("Could not read first frame")

    h, w = frame.shape[:2]

    if args.output_profile is not None:
        cam_id = args.camera_id or default_camera_id_from_path(video_path, args.output_profile)
        profile = run_interactive_calibration(
            frame,
            camera_id=cam_id,
            video_path=str(video_path),
        )
        profile.save(args.output_profile)
        log.artifact(f"camera_profile={args.output_profile}")
    elif args.camera_profile is not None:
        profile = resolve_profile(
            profile_path=args.camera_profile,
            frame_width=w,
            frame_height=h,
            roi_preset=args.roi_preset,
            count_line_ratio=args.count_line_ratio,
            count_direction=args.count_direction,
            video=str(video_path),
        )
    else:
        profile = build_default_profile(
            w,
            h,
            roi_preset=args.roi_preset,
            count_line_ratio=args.count_line_ratio,
            count_direction=args.count_direction,
            video=str(video_path),
        )
        print("No --output-profile: using default ROI preset for overlay only.")
        print("For operator demonstrations, run: --output-profile qvet_demo/config/camera_profiles/street.yaml")

    args.frame_output.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.frame_output), frame)

    profile_path = args.output_profile or args.camera_profile
    overlay_path, report_path = write_calibration_artifacts(
        cv2,
        frame,
        profile,
        overlay_path=args.overlay_output,
        report_path=CALIBRATION_REPORT_MD,
        video_path=str(video_path),
        profile_path=profile_path,
    )

    log.boot("camera calibration complete")
    log.artifact(f"calibration_frame={args.frame_output}")
    log.artifact(f"calibration_overlay={overlay_path}")
    log.artifact(f"calibration_report={report_path}")
    print_calibration_instructions(profile_path, args.frame_output, overlay_path)
    print(f"  Report:  {report_path}")


if __name__ == "__main__":
    main()
