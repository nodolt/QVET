from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from qvet_demo.cli.preflight import (
    FieldPreflightConfiguration,
    run_field_preflight,
    verify_preflight_report,
)


class FieldPreflightTests(unittest.TestCase):
    def test_six_field_gates_pass_in_deterministic_commissioning_loopback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "preflight_report.json"
            report = asyncio.run(
                run_field_preflight(
                    FieldPreflightConfiguration(
                        output_path=destination,
                        signing_seed=bytes(range(32)),
                        simulated_sensor=True,
                        rpc_url="mock://localnet",
                        seed=7,
                    )
                )
            )

            self.assertEqual(len(report.gates), 6)
            self.assertTrue(report.passed)
            self.assertFalse(report.field_ready)
            self.assertTrue(all(gate.passed for gate in report.gates))
            self.assertEqual(
                tuple(gate.gate_id for gate in report.gates),
                (
                    "sensor_link",
                    "optical_volatile_memory",
                    "cabinet_io_loopback",
                    "mesh_gossip_ping",
                    "solana_rpc_gateway",
                    "mmu_conflict_interlock",
                ),
            )
            self.assertTrue(destination.is_file())
            artifact = json.loads(destination.read_text(encoding="utf-8"))
            self.assertTrue(verify_preflight_report(artifact))

    def test_preflight_signature_rejects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "report.json"
            asyncio.run(
                run_field_preflight(
                    FieldPreflightConfiguration(
                        output_path=report_path,
                        signing_seed=bytes(reversed(range(32))),
                        simulated_sensor=True,
                        rpc_url="mock://localnet",
                    )
                )
            )
            artifact = json.loads(report_path.read_text(encoding="utf-8"))
            artifact["gates"][0]["measurements"]["operatingFrequencyGhz"] = 76.0

            self.assertFalse(verify_preflight_report(artifact))

    def test_sensor_gate_rejects_non_77_ghz_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            report = asyncio.run(
                run_field_preflight(
                    FieldPreflightConfiguration(
                        output_path=Path(directory) / "failed.json",
                        signing_seed=bytes(32),
                        simulated_sensor=True,
                        rpc_url="mock://localnet",
                        sensor_frequency_ghz=76.0,
                    )
                )
            )

            sensor_gate = report.gates[0]
            self.assertFalse(sensor_gate.passed)
            self.assertFalse(report.passed)


if __name__ == "__main__":
    unittest.main()
