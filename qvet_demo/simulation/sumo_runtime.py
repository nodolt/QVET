"""SUMO / SUMO-RL runtime bootstrap."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from qvet_demo.config.settings import DEFAULT_NET_FILE, DEFAULT_ROUTE_FILE, SUMO_ASSETS_DIR, VENDOR_SUMO_RL

# Backward compatibility
OUTPUT_DIR = Path(__file__).resolve().parents[2] / "outputs"
REPO_ROOT = Path(__file__).resolve().parents[2]


class _SimulationDomain(Protocol):
    def getArrivedNumber(self) -> int: ...

    def getDepartedNumber(self) -> int: ...


class _VehicleDomain(Protocol):
    def getIDCount(self) -> int: ...


class SumoFlowApi(Protocol):
    simulation: _SimulationDomain
    vehicle: _VehicleDomain


@dataclass(slots=True)
class FlowCounters:
    """Cumulative vehicle flow collected directly from TraCI."""

    arrived: int = 0
    departed: int = 0


def enrich_flow_metrics(
    info: dict[str, Any], sumo: SumoFlowApi, counters: FlowCounters
) -> None:
    """Add exact route-flow counters missing from the SUMO-RL info payload."""

    counters.arrived += int(sumo.simulation.getArrivedNumber())
    counters.departed += int(sumo.simulation.getDepartedNumber())
    info["system_total_arrived"] = counters.arrived
    info["system_total_departed"] = counters.departed
    info["system_active_vehicles"] = int(sumo.vehicle.getIDCount())


def ensure_vendor_sumo_rl_importable() -> None:
    if str(VENDOR_SUMO_RL) not in sys.path:
        sys.path.insert(0, str(VENDOR_SUMO_RL))


def _temp_drive(path: Path) -> str:
    try:
        return path.drive.lower()
    except Exception:
        return ""


def _temp_low_on_space(path: Path, min_free_mb: int) -> bool:
    try:
        return shutil.disk_usage(path).free / (1024 * 1024) < min_free_mb
    except OSError:
        return True


def ensure_writable_tempdir(min_free_mb: int = 500) -> Path:
    """Keep SUMO off a full system temp drive.

    sumo-rl writes a temporary .sumocfg (and SUMO its own temp files) to the
    system temp dir. If that drive is (nearly) full  -  a recurring condition on
    this machine's C:  -  SUMO fails on launch with "Connection closed by SUMO".
    When temp is low on space, or when the repo lives on a different drive than
    a nearly-full C: temp, redirect TMP/TEMP/TMPDIR to repo-local `.tmp`.
    Respects an explicit QVET_TMPDIR override.
    """
    import tempfile

    override = os.environ.get("QVET_TMPDIR")
    current = Path(override) if override else Path(tempfile.gettempdir())
    target = Path(override) if override else (REPO_ROOT / ".tmp")

    redirect = bool(override)
    if not redirect:
        low_space = _temp_low_on_space(current, min_free_mb)
        cross_drive = (
            _temp_drive(current) == "c:"
            and _temp_drive(REPO_ROOT) not in ("", "c:")
        )
        redirect = low_space or cross_drive

    if not redirect:
        return current

    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return current
    for var in ("TMPDIR", "TEMP", "TMP"):
        os.environ[var] = str(target)
    # tempfile caches the dir on first use; reset so the new value takes effect.
    tempfile.tempdir = str(target)
    return target


def _valid_sumo_home(path: Path) -> bool:
    bin_dir = path / "bin"
    # A virtual environment also has bin/sumo, but only the installation has tools.
    if not (path / "tools").is_dir():
        return False
    return bin_dir.is_dir() and (
        (bin_dir / "sumo.exe").is_file()
        or (bin_dir / "sumo").is_file()
        or (bin_dir / "sumo-gui.exe").is_file()
        or (bin_dir / "sumo-gui").is_file()
    )


def ensure_sumo_home() -> Path:
    def set_sumo_home(path: Path) -> Path:
        os.environ["SUMO_HOME"] = str(path)
        sumo_bin = path / "bin"
        existing_path = os.environ.get("PATH", "")
        if str(sumo_bin) not in existing_path.split(os.pathsep):
            os.environ["PATH"] = str(sumo_bin) + os.pathsep + existing_path
        return path

    current = os.environ.get("SUMO_HOME")
    if current and _valid_sumo_home(Path(current)):
        return set_sumo_home(Path(current))

    binary = shutil.which("sumo") or shutil.which("sumo.exe")
    if binary:
        sumo_home = Path(binary).resolve().parent.parent
        if _valid_sumo_home(sumo_home):
            return set_sumo_home(sumo_home)

    try:
        import sumo as sumo_pkg

        candidate = Path(sumo_pkg.__file__).resolve().parent
        if _valid_sumo_home(candidate):
            return set_sumo_home(candidate)
    except ImportError:
        pass

    python_site_candidates = [
        Path(sys.prefix) / "Lib" / "site-packages" / "sumo",
        Path(sys.prefix) / "lib" / "site-packages" / "sumo",
    ]
    for candidate in python_site_candidates:
        if _valid_sumo_home(candidate):
            return set_sumo_home(candidate)

    windows_candidates = [
        Path(r"C:\Program Files (x86)\Eclipse\Sumo"),
        Path(r"C:\Program Files\Eclipse\Sumo"),
        Path.home() / "AppData" / "Local" / "sumo",
    ]
    for candidate in windows_candidates:
        if _valid_sumo_home(candidate):
            return set_sumo_home(candidate)

    raise RuntimeError(
        "SUMO not found. Install SUMO and set SUMO_HOME.\n"
        "  pip install eclipse-sumo traci sumolib\n"
        "  https://sumo.dlr.de/docs/Installing/index.html"
    )


def _quiet_sumo_for_recording() -> bool:
    return os.environ.get("QVET_DEMO_SEQUENCE", "").strip() in ("1", "true", "yes")


def _sumo_cli_path(path: Path, *, working_directory: Path | None = None) -> str:
    """Return one whitespace-safe token for SUMO-RL's plain string splitter."""

    base = (working_directory or Path.cwd()).resolve()
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(base).as_posix()
    except ValueError:
        relative = resolved.as_posix()
    if any(character.isspace() for character in relative):
        raise ValueError(
            "SUMO auxiliary paths must be inside the current working directory "
            "when that path contains spaces"
        )
    return relative


def close_stale_traci_connections() -> None:
    """Best-effort close of leftover TraCI sessions from an interrupted GUI run."""
    try:
        import traci
    except ImportError:
        return
    try:
        traci.close(wait=False)
    except Exception:
        pass


def close_environment_safely(env) -> None:
    """Close SUMO without raising when the GUI window was already closed."""
    if env is None:
        return
    try:
        env.close()
    except Exception:
        pass


def traci_disconnect_hint() -> str:
    tmp = ensure_writable_tempdir()
    return (
        "SUMO closed the TraCI connection. Common causes: closing the SUMO window "
        "before the run finishes, a leftover SUMO-GUI from a prior run, or temp "
        f"disk full (temp now: {tmp}). Close other SUMO windows and retry."
    )


def build_additional_sumo_cmd(
    *, use_gui: bool, presentation: bool, gui_delay_ms: int = 50
) -> str | None:
    parts: list[str] = []
    if _quiet_sumo_for_recording():
        parts.append("--no-step-log")

    if presentation or use_gui:
        gui_file = SUMO_ASSETS_DIR / "gui-settings.xml"
        blocks_file = SUMO_ASSETS_DIR / "blocks.add.xml"
        if use_gui:
            parts.append(f"--delay {max(gui_delay_ms, 0)}")
            error_log = REPO_ROOT / ".tmp" / "sumo-gui-errors.log"
            error_log.parent.mkdir(parents=True, exist_ok=True)
            parts.append(f"--error-log {_sumo_cli_path(error_log)}")
        if use_gui and gui_file.exists():
            parts.append(f"--gui-settings-file {_sumo_cli_path(gui_file)}")
        # Vehicle types are embedded in the route file; blocks are the cosmetic
        # city-block overlay and only matter for the GUI.
        if blocks_file.exists():
            parts.append(f"--additional-files {_sumo_cli_path(blocks_file)}")
        parts.extend(
            [
                "--lanechange.overtake-right",
                "false",
                "--collision.action",
                "warn",
            ]
        )

    return " ".join(parts) if parts else None


def create_environment(
    *,
    net_file: str | Path | None = None,
    route_file: str | Path | None = None,
    use_gui: bool,
    sim_seconds: int,
    delta_time: int,
    min_green: int,
    yellow_time: int,
    fixed_ts: bool,
    seed: str | int,
    presentation: bool = False,
    max_green: int = 50,
    gui_delay_ms: int = 50,
):
    # SUMO-RL tokenizes additional_sumo_cmd as a plain string. Running from the
    # package root keeps every auxiliary file token relative and safe when the
    # extracted demo folder itself contains spaces on macOS or Windows.
    os.chdir(REPO_ROOT)
    ensure_sumo_home()
    ensure_vendor_sumo_rl_importable()
    ensure_writable_tempdir()
    close_stale_traci_connections()
    if presentation or use_gui:
        os.environ["QVET_GUI_SCHEMA"] = "qvet_demo"
    else:
        os.environ.pop("QVET_GUI_SCHEMA", None)

    from sumo_rl import SumoEnvironment

    extra_cmd = build_additional_sumo_cmd(
        use_gui=use_gui,
        presentation=presentation,
        gui_delay_ms=gui_delay_ms,
    )

    # GUI runs: teleport stuck vehicles after 300s (visual demo only). Passed via
    # SumoEnvironment so we never duplicate --time-to-teleport on the CLI.
    time_to_teleport = 300 if use_gui else -1

    return SumoEnvironment(
        net_file=str(net_file or DEFAULT_NET_FILE),
        route_file=str(route_file or DEFAULT_ROUTE_FILE),
        use_gui=use_gui,
        num_seconds=sim_seconds,
        delta_time=delta_time,
        min_green=min_green,
        max_green=max(max_green, min_green + 1),
        yellow_time=yellow_time,
        time_to_teleport=time_to_teleport,
        fixed_ts=fixed_ts,
        sumo_seed=seed,
        add_system_info=True,
        add_per_agent_info=True,
        sumo_warnings=False,
        additional_sumo_cmd=extra_cmd,
    )


def gui_default_scenario_id() -> str:
    return "network_16_benchmark"
