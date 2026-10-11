from __future__ import annotations

import subprocess
import sys
import os
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from qvet_demo.cli.qvet import RECORDING_HOLD_SECONDS, build_parser
from qvet_demo.simulation.scenario_loader import load_scenario
from qvet_demo.simulation.sumo_runtime import (
    FlowCounters,
    _sumo_cli_path,
    build_additional_sumo_cmd,
    enrich_flow_metrics,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


class SimulationRunnerTests(unittest.TestCase):
    def test_sumo_auxiliary_paths_survive_package_directory_spaces(self) -> None:
        package_root = Path("/Applications/QVET Demo/QVET-Demo")
        asset = package_root / "qvet_demo" / "config" / "gui-settings.xml"

        token = _sumo_cli_path(asset, working_directory=package_root)

        self.assertEqual(token, "qvet_demo/config/gui-settings.xml")
        self.assertNotIn(" ", token)

    def test_gui_command_contains_no_quote_fragments(self) -> None:
        command = build_additional_sumo_cmd(
            use_gui=True,
            presentation=True,
            gui_delay_ms=65,
        )

        self.assertIsNotNone(command)
        self.assertNotIn('"', command or "")
        self.assertIn("--gui-settings-file", command or "")
        self.assertIn("--additional-files", command or "")

    def test_gui_command_resolves_relative_to_package_root_with_spaces(self) -> None:
        previous = Path.cwd()
        try:
            os.chdir(REPO_ROOT)
            command = build_additional_sumo_cmd(
                use_gui=True,
                presentation=True,
                gui_delay_ms=65,
            )
        finally:
            os.chdir(previous)

        self.assertIsNotNone(command)
        self.assertNotIn(str(REPO_ROOT), command or "")
        self.assertNotIn('"', command or "")

    def test_traci_flow_counters_track_real_departures_and_arrivals(self) -> None:
        class SimulationDomain:
            def __init__(self) -> None:
                self.arrived = (0, 3)
                self.departed = (5, 2)
                self.index = 0

            def getArrivedNumber(self) -> int:
                return self.arrived[self.index]

            def getDepartedNumber(self) -> int:
                value = self.departed[self.index]
                self.index += 1
                return value

        class VehicleDomain:
            def getIDCount(self) -> int:
                return 4

        class SumoApi:
            def __init__(self) -> None:
                self.simulation = SimulationDomain()
                self.vehicle = VehicleDomain()

        info: dict[str, object] = {}
        counters = FlowCounters()
        sumo = SumoApi()

        enrich_flow_metrics(info, sumo, counters)
        enrich_flow_metrics(info, sumo, counters)

        self.assertEqual(info["system_total_arrived"], 3)
        self.assertEqual(info["system_total_departed"], 7)
        self.assertEqual(info["system_active_vehicles"], 4)

    def test_recording_profile_uses_extended_capture_hold(self) -> None:
        args = build_parser().parse_args(
            ["simulate", "--scenario", "network_16_benchmark", "--gui", "--recording-mode"]
        )
        scenario = load_scenario(args.scenario)

        self.assertTrue(args.recording_mode)
        self.assertEqual(RECORDING_HOLD_SECONDS, 120)
        self.assertGreaterEqual(scenario.gui_hold_seconds, RECORDING_HOLD_SECONDS)
        self.assertGreaterEqual(scenario.sim_seconds, 180)
        self.assertGreaterEqual(scenario.adaptive_min_green or 0, 7)
        self.assertLessEqual(scenario.adaptive_min_green or 100, 15)
        self.assertLessEqual(scenario.max_green, 60)

    def test_ingolstadt_demand_has_realistic_vehicle_dynamics(self) -> None:
        assets = REPO_ROOT / "qvet_demo" / "config" / "sumo_assets"
        route_root = ET.parse(assets / "city_ingolstadt.rou.xml").getroot()
        route_text = (assets / "city_ingolstadt.rou.xml").read_text(encoding="utf-8")
        vehicles = route_root.findall("vehicle")
        vehicle_types = route_root.findall("vType")

        self.assertGreaterEqual(len(vehicle_types), 8)
        self.assertNotIn("GuramAdmin", route_text)
        self.assertNotIn("<!-- generated", route_text)
        self.assertGreaterEqual(len(vehicles), 2_000)
        self.assertLessEqual(len(vehicles), 3_500)
        self.assertTrue(all(vehicle.get("departLane") == "best" for vehicle in vehicles))
        self.assertTrue(all(vehicle.get("departSpeed") == "max" for vehicle in vehicles))
        self.assertTrue(
            all(vehicle_type.get("carFollowModel") == "Krauss" for vehicle_type in vehicle_types)
        )
        self.assertTrue(all(float(vehicle_type.get("tau", "0")) >= 0.9 for vehicle_type in vehicle_types))
        self.assertTrue(
            all(float(vehicle_type.get("emergencyDecel", "0")) > float(vehicle_type.get("decel", "0")) for vehicle_type in vehicle_types)
        )
        departure_times = [float(vehicle.get("depart", "0")) for vehicle in vehicles]
        departure_gaps = {
            round(later - earlier, 2)
            for earlier, later in zip(departure_times, departure_times[1:])
        }
        self.assertGreater(len(departure_gaps), 2)

    def test_plain_cli_executes_both_recording_scenarios_and_report(self) -> None:
        commands = (
            (
                "simulate",
                "--scenario",
                "4x4",
                "--duration",
                "10",
                "--plain",
            ),
            (
                "simulate",
                "--scenario",
                "network_16_benchmark",
                "--duration",
                "10",
                "--plain",
            ),
            ("report", "--plain"),
        )
        for command in commands:
            with self.subTest(command=command):
                completed = subprocess.run(
                    (sys.executable, "-m", "qvet_demo.cli.qvet", *command),
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                self.assertEqual(
                    completed.returncode,
                    0,
                    msg=f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}",
                )
        self.assertTrue((REPO_ROOT / "outputs" / "demo_report.md").is_file())


if __name__ == "__main__":
    unittest.main()
