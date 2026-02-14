"""Orchestrated screen-recording demo sequence for QVET.AI."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from qvet_demo.config.settings import (
    CAMERA_ANNOTATED_MP4,
    CAMERA_COUNTS_CSV,
    DECISION_REPLAY_MD,
    DECISION_TIMELINE_CSV,
    DEMO_REPORT,
    FIXED_TIME_METRICS,
    QVET_AI_DECISIONS,
    QVET_AI_METRICS,
    REPO_ROOT,
)
from qvet_demo.telemetry.demo_report import write_demo_report
from qvet_demo.telemetry.event_logger import get_logger
from qvet_demo.telemetry.metrics import compare_summaries
from qvet_demo.cli.preflight import collect_preflight_errors
from qvet_demo.telemetry.console_ui import get_console


TOTAL_STEPS = 6


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _load_metrics_row(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    df = pd.read_csv(path)
    if df.empty:
        return None
    return df.iloc[-1].to_dict()


def _artifact_row(label: str, path: Path) -> tuple[str, str, bool]:
    return label, _rel(path), path.exists()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="QVET.AI full demo sequence for screen recording.")
    parser.add_argument("--video", required=True, help="Camera input video")
    parser.add_argument(
        "--camera-profile",
        type=Path,
        required=True,
        help="YAML calibration profile",
    )
    parser.add_argument("--model", default="yolov8s.pt", help="YOLO model (default: yolov8s.pt)")
    parser.add_argument(
        "--presentation-mode",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Presentation-grade camera overlays (default: on)",
    )
    parser.add_argument(
        "--seconds",
        type=int,
        default=None,
        help="Optional SUMO duration override (shorter for quick rehearsal)",
    )
    parser.add_argument("--scenario", default=None, help="SUMO scenario id")
    return parser.parse_args(argv)


def _run_camera(args: argparse.Namespace) -> int:
    from qvet_demo.perception.camera_vehicle_count import main as cam_main

    argv = [
        "--video",
        str(args.video),
        "--model",
        args.model,
        "--camera-profile",
        str(args.camera_profile),
    ]
    if args.presentation_mode:
        argv.append("--presentation-mode")
    sys.argv = ["demo-sequence-camera", *argv]
    return int(cam_main() or 0)


def _run_simulation(*, mode: str, args: argparse.Namespace) -> None:
    argv: list[str] = []
    if args.seconds is not None:
        argv.extend(["--seconds", str(args.seconds)])
    if args.scenario:
        argv.extend(["--scenario", args.scenario])

    if mode == "fixed":
        from qvet_demo.simulation.run_fixed_time import main as run_main

        sys.argv = ["demo-sequence-fixed", *argv]
    else:
        from qvet_demo.simulation.run_qvet_ai import main as run_main

        sys.argv = ["demo-sequence-adaptive", *argv]
    run_main()


def run_demo_sequence(args: argparse.Namespace) -> int:
    os.environ["QVET_DEMO_SEQUENCE"] = "1"
    from qvet_demo.simulation.sumo_runtime import ensure_sumo_home

    ensure_sumo_home()
    ui = get_console()
    log = get_logger()

    preflight = collect_preflight_errors()
    if preflight:
        ui.print_demo_sequence_banner()
        ui.print_setup_errors(preflight)
        return 1

    ui.print_demo_sequence_banner()
    ui.print_architecture_layers()
    log.boot("demo-sequence started")
    log.pilot("SUMO GUI disabled for stable screen recording")

    # Step 1  -  Camera perception
    ui.print_step_header(1, TOTAL_STEPS, "Camera perception")
    log.perception(f"video={args.video} profile={args.camera_profile} model={args.model}")
    if _run_camera(args) != 0:
        log.pilot("Camera step failed  -  install deps and re-run (see messages above)")
        return 1

    camera_artifacts = [
        _artifact_row("Annotated video", CAMERA_ANNOTATED_MP4),
        _artifact_row("Per-frame counts CSV", CAMERA_COUNTS_CSV),
        _artifact_row("Calibration profile", Path(args.camera_profile)),
    ]
    ui.print_artifacts_table("Camera artifacts", camera_artifacts)

    # Step 2  -  Fixed-time baseline
    ui.print_step_header(2, TOTAL_STEPS, "Fixed-time baseline simulation")
    log.simulation("mode=fixed-time (traditional signal timing)")
    _run_simulation(mode="fixed", args=args)

    # Step 3  -  QVET adaptive
    ui.print_step_header(3, TOTAL_STEPS, "QVET adaptive simulation")
    log.simulation("mode=adaptive (queue-pressure decision engine)")
    _run_simulation(mode="adaptive", args=args)

    log.pilot("Decision replay available: python -m qvet_demo.cli.qvet decision-replay")
    try:
        from qvet_demo.telemetry.decision_replay import load_replay_bundle, write_replay_artifacts

        replay_bundle = load_replay_bundle()
        if replay_bundle.decisions:
            write_replay_artifacts(replay_bundle)
            log.artifact("decision_replay=outputs/decision_replay.md")
    except Exception:
        pass

    sim_artifacts = [
        _artifact_row("Fixed-time metrics", FIXED_TIME_METRICS),
        _artifact_row("QVET adaptive metrics", QVET_AI_METRICS),
        _artifact_row("Decision log", QVET_AI_DECISIONS),
        _artifact_row("Decision replay report", DECISION_REPLAY_MD),
        _artifact_row("Decision timeline CSV", DECISION_TIMELINE_CSV),
    ]
    ui.print_artifacts_table("Simulation artifacts", sim_artifacts)

    # Step 4  -  Demo report
    ui.print_step_header(4, TOTAL_STEPS, "Generate technical report")
    report_path = write_demo_report()
    log.artifact(f"demo_report={report_path}")

    # Step 5  -  KPI comparison
    ui.print_step_header(5, TOTAL_STEPS, "KPI comparison summary")
    fixed = _load_metrics_row(FIXED_TIME_METRICS)
    adaptive = _load_metrics_row(QVET_AI_METRICS)
    if fixed and adaptive:
        deltas = compare_summaries(fixed, adaptive)
        ui.print_comparison_summary(
            fixed={k: float(v) for k, v in fixed.items() if isinstance(v, (int, float))},
            adaptive={k: float(v) for k, v in adaptive.items() if isinstance(v, (int, float))},
            deltas=deltas,
        )
        log.metric(
            f"waiting_improvement={deltas['waiting_time_delta_pct']:.1f}% "
            f"queue_improvement={deltas['avg_queue_delta_pct']:.1f}%"
        )
    else:
        log.pilot("Simulation metrics missing  -  run both SUMO modes for full comparison")

    # Step 6  -  Recording checklist
    ui.print_step_header(6, TOTAL_STEPS, "Open for presentation")
    ui.print_next_steps(
        [
            f"Annotated video:  {_rel(CAMERA_ANNOTATED_MP4)}",
            f"Technical report:  {_rel(DEMO_REPORT)}",
            "Decision replay:  python -m qvet_demo.cli.qvet decision-replay",
            "Streamlit dashboard:  python -m qvet_demo.cli.qvet dashboard  (http://localhost:8501)",
        ]
    )
    log.pilot("demo-sequence complete  -  do not auto-launch Streamlit; open dashboard when ready")

    all_artifacts = camera_artifacts + sim_artifacts + [
        _artifact_row("Demo report", DEMO_REPORT),
    ]
    ui.print_artifacts_table("All generated artifacts", all_artifacts)

    return 0


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    video = Path(args.video)
    if not video.exists():
        raise FileNotFoundError(f"Video not found: {video}")
    if not Path(args.camera_profile).exists():
        raise FileNotFoundError(f"Camera profile not found: {args.camera_profile}")
    raise SystemExit(run_demo_sequence(args))


if __name__ == "__main__":
    main()
