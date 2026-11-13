from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import h3

from qvet_autonomy.demo.bundle import build_demo_bundle, write_demo_bundle
from qvet_autonomy.replay.fixture import generate_deterministic_fixture


class DemoBundleTests(unittest.TestCase):
    def test_checked_in_browser_bundle_matches_generated_evidence(self) -> None:
        root = Path(__file__).resolve().parents[2]
        pinned = json.loads((root / "public/autonomy/demo-bundle.json").read_bytes())
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "canonical.mcap"
            generate_deterministic_fixture(session)
            current = build_demo_bundle(session)
        self.assertEqual(
            pinned["session_metadata"]["mcap_sha256"],
            current["session_metadata"]["mcap_sha256"],
        )
        self.assertEqual(
            pinned["mission_and_reward"]["reward_quote"],
            current["mission_and_reward"]["reward_quote"],
        )
        self.assertEqual(
            pinned["bundle_payload_sha256"], current["bundle_payload_sha256"]
        )

    def test_bundle_runs_complete_pipeline_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            session = root / "session.mcap"
            generate_deterministic_fixture(session, duration_s=10.0, seed=42)
            first = build_demo_bundle(session)
            second = build_demo_bundle(session)
            self.assertEqual(first, second)
            metadata = first["session_metadata"]
            self.assertIsInstance(metadata, dict)
            self.assertEqual(
                metadata["mcap_sha256"],
                hashlib.sha256(session.read_bytes()).hexdigest(),
            )
            target = first["target_h3_cell"]
            self.assertIsInstance(target, dict)
            cell = target["index"]
            self.assertIsInstance(cell, str)
            self.assertTrue(h3.is_valid_cell(cell))
            self.assertEqual(h3.get_resolution(cell), 9)
            self.assertEqual(cell, h3.latlng_to_cell(41.7151, 44.8271, 9))
            market = first["mission_and_reward"]
            self.assertIsInstance(market, dict)
            quote = market["reward_quote"]
            fees = market["fee_breakdown"]
            self.assertIsInstance(quote, dict)
            self.assertIsInstance(fees, dict)
            self.assertEqual(quote["amount_atomic"], 2_500_000)
            self.assertEqual(fees["contributor_payout_atomic"], 2_450_000)
            self.assertEqual(fees["treasury_fee_atomic"], 50_000)
            output = write_demo_bundle(first, root / "bundle.json")
            self.assertTrue(output.is_file())

    def test_demo_bundle_excludes_optional_boreas_artifacts(self) -> None:
        public_root = Path(__file__).resolve().parents[2] / "public" / "autonomy"
        self.assertFalse((public_root / "boreas-demo-bundle.json").exists())
        self.assertFalse((public_root / "boreas-ros-radar.json").exists())

    def test_bundle_reads_the_mcap_session_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session = Path(directory) / "session.mcap"
            generate_deterministic_fixture(session, duration_s=10.0, seed=42)
            from qvet_autonomy.demo import bundle as bundle_module

            with patch.object(
                bundle_module,
                "SessionReader",
                wraps=bundle_module.SessionReader,
            ) as reader_factory:
                build_demo_bundle(session)

            self.assertEqual(reader_factory.call_count, 1)


if __name__ == "__main__":
    unittest.main()
