"""Environment checks before long demo runs."""

from __future__ import annotations

import sys
from pathlib import Path

from qvet_demo.config.settings import REPO_ROOT


def _in_project_venv() -> bool:
    return hasattr(sys, "base_prefix") and sys.prefix != sys.base_prefix


def venv_hint() -> str | None:
    venv_python = REPO_ROOT / ".venv" / "Scripts" / "python.exe"
    if _in_project_venv() or not venv_python.exists():
        return None
    return (
        "You are not using the project virtual environment.\n"
        "  CMD:        .\\.venv\\Scripts\\activate.bat\n"
        "  PowerShell: .\\.venv\\Scripts\\Activate.ps1\n"
        f"  Or run:     {venv_python} -m qvet_demo.cli.qvet demo-sequence ..."
    )


def check_camera_deps() -> str | None:
    try:
        import cv2  # noqa: F401
        from ultralytics import YOLO  # noqa: F401
    except ModuleNotFoundError:
        return (
            "Camera dependencies missing (ultralytics, opencv-python).\n"
            "  .\\.venv\\Scripts\\activate.bat\n"
            "  pip install ultralytics opencv-python"
        )
    return None


def check_sumo() -> str | None:
    try:
        from qvet_demo.simulation.sumo_runtime import ensure_sumo_home

        ensure_sumo_home()
        return None
    except RuntimeError as exc:
        return (
            f"{exc}\n"
            "  After activating .venv: pip install eclipse-sumo traci sumolib\n"
            "  Or install SUMO from https://sumo.dlr.de/docs/Installing/index.html\n"
            "  CMD example: set SUMO_HOME=C:\\Program Files (x86)\\Eclipse\\Sumo"
        )


def collect_preflight_errors() -> list[str]:
    errors: list[str] = []
    hint = venv_hint()
    if hint:
        errors.append(hint)
    cam = check_camera_deps()
    if cam:
        errors.append(cam)
    sumo = check_sumo()
    if sumo:
        errors.append(sumo)
    return errors
