"""Artifact path registry for demo outputs."""

from __future__ import annotations

from pathlib import Path

from qvet_demo.config.settings import (
    CALIBRATION_FRAME_JPG,
    CALIBRATION_OVERLAY_JPG,
    CAMERA_ANNOTATED_MP4,
    CAMERA_COUNTS_CSV,
    DEMO_REPORT,
    FIXED_TIME_METRICS,
    FIXED_TIME_STEPS,
    OUTPUT_DIR,
    QVET_AI_DECISIONS,
    QVET_AI_METRICS,
    QVET_AI_STEPS,
)


def ensure_output_dir() -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR


def list_standard_artifacts() -> dict[str, Path]:
    return {
        "fixed_time_metrics": FIXED_TIME_METRICS,
        "qvet_ai_metrics": QVET_AI_METRICS,
        "fixed_time_steps": FIXED_TIME_STEPS,
        "qvet_ai_steps": QVET_AI_STEPS,
        "qvet_ai_decisions": QVET_AI_DECISIONS,
        "camera_vehicle_counts": CAMERA_COUNTS_CSV,
        "camera_vehicle_annotated": CAMERA_ANNOTATED_MP4,
        "demo_report": DEMO_REPORT,
        "calibration_frame": CALIBRATION_FRAME_JPG,
        "calibration_overlay": CALIBRATION_OVERLAY_JPG,
    }
