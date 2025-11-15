"""Central configuration for the QVET.AI demo prototype."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_SUMO_RL = REPO_ROOT / "vendor" / "sumo-rl"
OUTPUT_DIR = REPO_ROOT / "outputs"
SAMPLE_VIDEOS_DIR = REPO_ROOT / "sample_videos"
DOCS_DIR = REPO_ROOT / "docs"

DEFAULT_NET_FILE = VENDOR_SUMO_RL / "sumo_rl" / "nets" / "4x4-Lucas" / "4x4.net.xml"
DEFAULT_ROUTE_FILE = VENDOR_SUMO_RL / "sumo_rl" / "nets" / "4x4-Lucas" / "4x4c1c2c1c2.rou.xml"
DEFAULT_SCENARIO_ID = "grid_4x4_lucas"
SUMO_ASSETS_DIR = REPO_ROOT / "qvet_demo" / "config" / "sumo_assets"

VEHICLE_CLASSES = frozenset({"car", "bus", "truck", "motorcycle"})

# Artifact paths
FIXED_TIME_METRICS = OUTPUT_DIR / "fixed_time_metrics.csv"
QVET_AI_METRICS = OUTPUT_DIR / "qvet_ai_metrics.csv"
FIXED_TIME_STEPS = OUTPUT_DIR / "fixed_time_steps.csv"
QVET_AI_STEPS = OUTPUT_DIR / "qvet_ai_steps.csv"
QVET_AI_DECISIONS = OUTPUT_DIR / "qvet_ai_decisions.log"
DECISION_REPLAY_MD = OUTPUT_DIR / "decision_replay.md"
DECISION_TIMELINE_CSV = OUTPUT_DIR / "decision_timeline.csv"
CAMERA_COUNTS_CSV = OUTPUT_DIR / "camera_vehicle_counts.csv"
CAMERA_ANNOTATED_MP4 = OUTPUT_DIR / "camera_vehicle_annotated.mp4"
DEMO_REPORT = OUTPUT_DIR / "demo_report.md"
CALIBRATION_FRAME_JPG = OUTPUT_DIR / "calibration_frame.jpg"
CALIBRATION_OVERLAY_JPG = OUTPUT_DIR / "calibration_overlay.jpg"
CALIBRATION_REPORT_MD = OUTPUT_DIR / "calibration_report.md"
