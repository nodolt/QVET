"""SUMO-GUI presentation helpers for screen recording."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from typing import Any
from urllib.parse import quote

from qvet_demo.config.settings import REPO_ROOT

PRESENTATION_SCHEMA = "qvet_demo"
DASHBOARD_URL = "http://localhost:8501"
DASHBOARD_PORT = 8501
_dashboard_proc: subprocess.Popen | None = None
_dashboard_browser_opened = False


def _view_id(sumo: Any) -> str:
    if hasattr(sumo.gui, "DEFAULT_VIEW"):
        return sumo.gui.DEFAULT_VIEW
    return "View #0"


def _frame_network(sumo: Any, view: str, *, zoom_factor: float = 1.0) -> None:
    """Frame the whole network from its actual boundary, with margin."""
    try:
        (xmin, ymin), (xmax, ymax) = sumo.simulation.getNetBoundary()
    except Exception:
        return
    span = max((xmax - xmin), (ymax - ymin))
    # Tighter crop so moving vehicles read on camera at district scale.
    margin = span * 0.008 + 8.0
    sumo.gui.setBoundary(view, xmin - margin, ymin - margin, xmax + margin, ymax + margin)

    try:
        current_zoom = float(sumo.gui.getZoom(view))
        target_zoom = current_zoom * max(zoom_factor, 1.0)
        sumo.gui.setZoom(view, target_zoom)
    except Exception:
        pass


def _dashboard_disabled() -> bool:
    if os.environ.get("QVET_DEMO_SEQUENCE", "").strip() in ("1", "true", "yes"):
        return True
    return os.environ.get("QVET_NO_DASHBOARD", "").strip() in ("1", "true", "yes")


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def _wait_for_dashboard(timeout_s: float = 20.0) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if _port_open("127.0.0.1", DASHBOARD_PORT):
            return True
        time.sleep(0.25)
    return False


def _open_dashboard_browser(url: str) -> bool:
    try:
        webbrowser.open(url)
        return True
    except Exception:
        return False


def ensure_operations_dashboard(*, log: Any | None = None) -> bool:
    """Launch the Streamlit operations dashboard alongside SUMO-GUI."""
    global _dashboard_proc, _dashboard_browser_opened

    if _dashboard_disabled():
        return False

    already_running = _port_open("127.0.0.1", DASHBOARD_PORT)
    if not already_running:
        dashboard = REPO_ROOT / "qvet_demo" / "dashboard.py"
        if not dashboard.exists():
            return False

        if _dashboard_proc is not None and _dashboard_proc.poll() is None:
            already_running = _wait_for_dashboard(timeout_s=5.0)
        else:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
            _dashboard_proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    str(dashboard),
                    "--server.headless",
                    "true",
                    "--server.port",
                    str(DASHBOARD_PORT),
                    "--browser.gatherUsageStats",
                    "false",
                ],
                cwd=str(REPO_ROOT),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            already_running = _wait_for_dashboard()

    if not already_running:
        if log is not None:
            log.pilot(f"operations dashboard did not start  -  run: python -m qvet_demo.cli.qvet dashboard")
        return False

    if not _dashboard_browser_opened:
        _open_dashboard_browser(DASHBOARD_URL)
        _dashboard_browser_opened = True
        if log is not None:
            log.pilot(f"operations dashboard opened in browser ({DASHBOARD_URL})")
    elif log is not None:
        log.pilot(f"operations dashboard ready at {DASHBOARD_URL}")
    return True


def configure_sumo_gui(
    env: Any,
    *,
    scenario_id: str,
    delay_ms: int = 80,
    zoom_factor: float = 1.25,
    log: Any | None = None,
) -> None:
    """Apply cinematic camera, TLS visibility, and playback speed after reset."""
    if not getattr(env, "use_gui", False):
        return

    sumo = env.sumo
    view = _view_id(sumo)

    try:
        sumo.gui.setSchema(view, PRESENTATION_SCHEMA)
    except Exception:
        sumo.gui.setSchema(view, "real world")

    _frame_network(sumo, view, zoom_factor=zoom_factor)

    try:
        sumo.gui.toggleTLPhases(view, True)
    except Exception:
        pass

    try:
        sumo.gui.setAngle(view, 0)
    except Exception:
        pass

    ensure_operations_dashboard(log=log)

    # Playback delay is set via --delay and gui-settings.xml; TraCI has no setDelay().
    _ = (scenario_id, delay_ms)


def pause_for_recording(env: Any, seconds: float = 3.0, *, log: Any | None = None) -> None:
    """Hold the first frame so OBS can focus on the SUMO window."""
    if not getattr(env, "use_gui", False) or seconds <= 0:
        return
    if log is not None:
        log.pilot(
            f"SUMO-GUI ready  -  traffic starts in {seconds:.0f}s "
            "(press Play in SUMO if the clock is not advancing)"
        )
    time.sleep(seconds)


def _sumo_alive(env: Any) -> bool:
    try:
        env.sumo.simulation.getTime()
        return True
    except Exception:
        return False


def hold_gui_after_run(
    env: Any,
    *,
    seconds: float,
    delay_ms: int = 80,
    log: Any | None = None,
) -> None:
    """Keep SUMO-GUI open and stepping so traffic keeps moving for recording."""
    if not getattr(env, "use_gui", False) or seconds <= 0:
        return
    if not _sumo_alive(env):
        if log is not None:
            log.pilot("SUMO window already closed  -  skipping post-run hold")
        return

    step_delay = max(delay_ms, 40) / 1000.0
    end = time.monotonic() + seconds
    next_status = 0.0
    while time.monotonic() < end:
        if not _sumo_alive(env):
            if log is not None:
                log.pilot("SUMO window closed  -  ending hold early")
            return
        try:
            env.sumo.simulationStep()
        except Exception:
            if log is not None:
                log.pilot("SUMO stopped advancing  -  ending hold early")
            return
        now = time.monotonic()
        remaining = int(end - now)
        if log is not None and now >= next_status:
            log.pilot(f"live traffic hold  -  {remaining}s remaining (Ctrl+C to exit early)")
            next_status = now + (15 if remaining > 30 else 5)
        time.sleep(step_delay)
