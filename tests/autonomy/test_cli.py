from __future__ import annotations

import json
import subprocess
import sys
import unittest


class AutonomyCliTests(unittest.TestCase):
    def run_cli(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "qvet_autonomy.cli", *arguments],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_help_lists_every_phase_command(self) -> None:
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for command in (
            "status",
            "capture-fixture",
            "replay",
            "build-world",
            "extract-behavior",
            "dispatch-mission",
            "quote-reward",
            "settle-reward",
            "export-ros",
            "export-geojson",
            "missions",
        ):
            self.assertIn(command, result.stdout)

    def test_status_emits_machine_readable_package_state(self) -> None:
        result = self.run_cli("status")
        self.assertEqual(result.returncode, 0, result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(status["product"], "QVET Autonomy")
        self.assertEqual(status["radar_primary_band_ghz"], "76-81")
        self.assertEqual(
            status["registered_adapters"],
            [
                "qvet_radar_v1",
                "ros2_radar_msgs_v1",
                "geojson_world_tile_v1",
            ],
        )
        self.assertEqual(len(status["schema_versions"]), 8)


if __name__ == "__main__":
    unittest.main()
