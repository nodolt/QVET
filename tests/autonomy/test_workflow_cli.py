from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.workflow import AutonomyWorkflowStore


class AutonomyWorkflowCliTests(unittest.TestCase):
    def test_reconcile_settlements_reports_an_empty_bounded_batch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "workflow.sqlite3"
            with AutonomyWorkflowStore(database):
                pass

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "reconcile-settlements",
                    "--state-db",
                    str(database),
                    "--rpc-url",
                    "http://127.0.0.1:1",
                    "--worker-id",
                    "cli-test-worker",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "failed": 0,
                "finalized": 0,
                "pending": 0,
                "rpc_errors": 0,
                "scanned": 0,
            },
        )

    def test_runs_and_resumes_the_persisted_product_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture = root / "session.mcap"
            database = root / "workflow.sqlite3"
            output = root / "execution.json"
            generate_deterministic_fixture(capture, duration_s=1.0, seed=42)

            first = _run_workflow(capture, database, output)
            repeated = _run_workflow(capture, database, output)
            status = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "workflow-status",
                    "--state-db",
                    str(database),
                    "--campaign-id",
                    "qvet-demo-campaign",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(repeated.returncode, 0, repeated.stderr)
            self.assertEqual(status.returncode, 0, status.stderr)
            first_payload = json.loads(first.stdout)
            repeated_payload = json.loads(repeated.stdout)
            status_payload = json.loads(status.stdout)
            self.assertFalse(first_payload["settlement_replayed"])
            self.assertTrue(repeated_payload["settlement_replayed"])
            self.assertEqual(
                first_payload["workflow"]["settlements"],
                repeated_payload["workflow"]["settlements"],
            )
            self.assertEqual(
                status_payload["campaign"]["settled_atomic"],
                first_payload["workflow"]["campaign"]["settled_atomic"],
            )
            self.assertEqual(
                json.loads(output.read_text(encoding="utf-8")), repeated_payload
            )


def _run_workflow(
    capture: Path, database: Path, output: Path
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "qvet_autonomy.cli",
            "run-workflow",
            "--input",
            str(capture),
            "--state-db",
            str(database),
            "--output",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )


if __name__ == "__main__":
    unittest.main()
