from __future__ import annotations

import unittest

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
                "--stake-lamports",
                "2000000",
                "--mock",
            ]
        )

        self.assertEqual(args.solana_command, "register-node")
        self.assertEqual(args.intersection_id, "QVET-NODE-001")
        self.assertEqual(args.stake_lamports, 2_000_000)
        self.assertTrue(args.mock)


if __name__ == "__main__":
    unittest.main()
