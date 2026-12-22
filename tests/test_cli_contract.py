from __future__ import annotations

import unittest
from pathlib import Path

from qvet_demo.cli.qvet import build_parser
from qvet_demo.simulation.scenario_loader import load_scenario


class CliContractTests(unittest.TestCase):
    def test_required_simulation_command_defaults_to_adaptive(self) -> None:
        args = build_parser().parse_args(
            ["simulate", "--scenario", "4x4", "--duration", "60"]
        )

        self.assertEqual(args.mode, "adaptive")
        self.assertEqual(args.seconds, 60)
        scenario = load_scenario(args.scenario)
        self.assertEqual(scenario.scenario_id, "grid_4x4_quick")
        self.assertTrue(scenario.net_file.is_file())
        self.assertTrue(scenario.route_file.is_file())

    def test_attestation_command_accepts_verify_path(self) -> None:
        args = build_parser().parse_args(["attest", "--verify", "epoch.json"])
        self.assertEqual(str(args.artifact), "epoch.json")

    def test_solana_registration_command_accepts_offline_mock_mode(self) -> None:
        args = build_parser().parse_args(
            [
                "solana",
                "register-node",
                "--rpc",
                "mock://localnet",
                "--intersection-id",
                "QVET-NODE-001",
                "--stake-amount",
                "2000000",
                "--mock",
            ]
        )

        self.assertEqual(args.solana_command, "register-node")
        self.assertEqual(args.intersection_id, "QVET-NODE-001")
        self.assertEqual(args.stake_amount, 2_000_000)
        self.assertTrue(args.mock)

    def test_mesh_command_groups_expose_run_benchmark_and_emergency_modes(self) -> None:
        run = build_parser().parse_args(
            ["mesh", "run", "--nodes", "64", "--topology", "grid", "--duration", "120"]
        )
        benchmark = build_parser().parse_args(
            ["mesh", "benchmark-scalability", "--nodes", "16,32,64,128"]
        )
        emergency = build_parser().parse_args(
            ["mesh", "emergency-demo", "--route", "NODE-01,NODE-05,NODE-09"]
        )

        self.assertEqual(run.mesh_command, "run")
        self.assertEqual(run.nodes, 64)
        self.assertEqual(benchmark.node_counts, (16, 32, 64, 128))
        self.assertEqual(emergency.route, ("NODE-01", "NODE-05", "NODE-09"))

    def test_corridor_commit_command_defaults_to_mock_localnet(self) -> None:
        args = build_parser().parse_args(
            [
                "solana",
                "commit-corridor",
                "--nodes",
                "16",
                "--artifact",
                "outputs/corridor_mesh_commitment.json",
                "--mock",
            ]
        )

        self.assertEqual(args.rpc, "mock://localnet")
        self.assertEqual(args.nodes, 16)
        self.assertTrue(args.mock)

    def test_field_pilot_command_groups_expose_hil_calibration_and_tokenomics(self) -> None:
        hil = build_parser().parse_args(
            ["hil", "run", "--hours", "72", "--fail-safe-check"]
        )
        calibration = build_parser().parse_args(
            [
                "calibrate",
                "--mounting-height",
                "7.0",
                "--auto-align",
                "--output",
                "outputs/calibration_profile.json",
            ]
        )
        tokenomics = build_parser().parse_args(
            [
                "tokenomics",
                "simulate",
                "--nodes",
                "64",
                "--epochs",
                "1440",
                "--municipal-burn",
                "500",
            ]
        )

        self.assertEqual(hil.hil_command, "run")
        self.assertEqual(hil.hours, 72)
        self.assertTrue(hil.fail_safe_check)
        self.assertEqual(calibration.mounting_height, 7.0)
        self.assertTrue(calibration.auto_align)
        self.assertEqual(tokenomics.tokenomics_command, "simulate")
        self.assertEqual(tokenomics.nodes, 64)
        self.assertEqual(tokenomics.epochs, 1440)
        self.assertEqual(tokenomics.municipal_burn, "500")

    def test_field_preflight_and_stream_commands_expose_hardware_options(self) -> None:
        preflight = build_parser().parse_args(
            [
                "preflight",
                "--field",
                "--simulated-sensor",
                "--rpc",
                "mock://localnet",
                "--output",
                "outputs/preflight_report.json",
            ]
        )
        stream = build_parser().parse_args(
            ["stream", "--port", "8765", "--scenario", "4x4", "--simulated-sensor"]
        )

        self.assertTrue(preflight.field)
        self.assertTrue(preflight.simulated_sensor)
        self.assertEqual(preflight.output, Path("outputs/preflight_report.json"))
        self.assertEqual(stream.port, 8765)
        self.assertEqual(stream.scenario, "4x4")
        self.assertTrue(stream.simulated_sensor)


if __name__ == "__main__":
    unittest.main()
