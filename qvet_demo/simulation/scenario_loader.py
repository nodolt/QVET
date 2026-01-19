"""Load demo scenarios from config/demo_scenarios.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import yaml

from qvet_demo.config.settings import DEFAULT_SCENARIO_ID, REPO_ROOT, VENDOR_SUMO_RL

_SCENARIOS_PATH = Path(__file__).resolve().parents[1] / "config" / "demo_scenarios.yaml"
_SCENARIO_ALIASES = {"4x4": "grid_4x4_quick"}


def _resolve_asset_path(rel: str) -> Path:
    candidate = REPO_ROOT / rel
    if candidate.exists():
        return candidate
    vendored = VENDOR_SUMO_RL / rel
    if vendored.exists():
        return vendored
    if rel.startswith("sumo_rl/"):
        specification = find_spec("sumo_rl")
        locations = (
            specification.submodule_search_locations
            if specification is not None
            else None
        )
        if locations:
            installed = Path(next(iter(locations))) / rel.removeprefix("sumo_rl/")
            if installed.exists():
                return installed
    return vendored


@dataclass
class ScenarioConfig:
    scenario_id: str
    description: str
    net_file: Path
    route_file: Path
    sim_seconds: int
    delta_time: int
    min_green: int
    yellow_time: int
    seed: int | str
    gui_delay_ms: int = 65
    presentation: bool = False
    gui_hold_seconds: int = 0
    gui_zoom_factor: float = 1.0
    gui_delta_time: int | None = None
    adaptive_min_green: int | None = None
    max_green: int = 50
    pressure_min_delta: float = 0.02


def load_scenario(scenario_id: str | None = None) -> ScenarioConfig:
    requested = scenario_id or DEFAULT_SCENARIO_ID
    sid = _SCENARIO_ALIASES.get(requested, requested)
    path = _SCENARIOS_PATH
    if not path.exists():
        from qvet_demo.config.settings import DEFAULT_NET_FILE, DEFAULT_ROUTE_FILE

        return ScenarioConfig(
            scenario_id=sid,
            description="Default 4x4 Lucas grid",
            net_file=DEFAULT_NET_FILE,
            route_file=DEFAULT_ROUTE_FILE,
            sim_seconds=1800,
            delta_time=5,
            min_green=5,
            yellow_time=2,
            seed=42,
            max_green=50,
            pressure_min_delta=0.02,
        )

    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    scenarios = data.get("scenarios", {})
    if sid not in scenarios:
        raise KeyError(f"Unknown scenario '{sid}'. Available: {list(scenarios.keys())}")

    raw = scenarios[sid]
    net_rel = raw["net_file"]
    route_rel = raw["route_file"]
    min_green = int(raw.get("min_green", 5))
    max_green = int(raw.get("max_green", 50))
    if max_green <= min_green:
        max_green = min_green + 10
    return ScenarioConfig(
        scenario_id=sid,
        description=str(raw.get("description", sid)),
        net_file=_resolve_asset_path(net_rel),
        route_file=_resolve_asset_path(route_rel),
        sim_seconds=int(raw.get("sim_seconds", 1800)),
        delta_time=int(raw.get("delta_time", 5)),
        min_green=min_green,
        yellow_time=int(raw.get("yellow_time", 2)),
        seed=raw.get("seed", 42),
        gui_delay_ms=int(raw.get("gui_delay_ms", 65)),
        presentation=bool(raw.get("presentation", False)),
        gui_hold_seconds=int(raw.get("gui_hold_seconds", 0)),
        gui_zoom_factor=float(raw.get("gui_zoom_factor", 1.0)),
        gui_delta_time=(
            int(raw["gui_delta_time"])
            if raw.get("gui_delta_time") is not None
            else None
        ),
        adaptive_min_green=(
            int(raw["adaptive_min_green"])
            if raw.get("adaptive_min_green") is not None
            else None
        ),
        max_green=max_green,
        pressure_min_delta=float(raw.get("pressure_min_delta", 0.02)),
    )


def resolve_scenario_id(*, scenario: str | None, use_gui: bool) -> str | None:
    if scenario:
        return scenario
    from qvet_demo.simulation.sumo_runtime import gui_default_scenario_id

    return gui_default_scenario_id()
