from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.missions.manager import generate_mapping_mission
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.rewards.quoter import quote_reward


SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "schemas"
    / "autonomy"
    / "qvet.reward_quote.v1.json"
)


def _mission(max_bounty_atomic: int = 2_000_000) -> MappingMissionV1:
    return generate_mapping_mission(
        campaign_id="campaign-001",
        target_cells=("tile:enu:41.715100:44.827100",),
        valid_from_ns=1_800_000_000_000_000_000,
        valid_until_ns=1_800_086_400_000_000_000,
        minimum_quality=0.8,
        budget_atomic=10_000_000,
        max_bounty_atomic=max_bounty_atomic,
        created_at_ns=1_799_999_000_000_000_000,
    )


class RewardQuoteTests(unittest.TestCase):
    def test_quote_is_deterministic_integer_and_schema_valid(self) -> None:
        mission = _mission()
        kwargs = {
            "mission": mission,
            "session_id": "session-001",
            "chunk_ids": ("chunk-001", "chunk-002"),
            "coverage_score": 0.8,
            "quality_score": 0.9,
            "freshness_multiplier": 1.5,
            "base_bounty_atomic": 1_000_000,
            "created_at_ns": 1_800_000_100_000_000_000,
        }

        quote = quote_reward(**kwargs)
        repeated = quote_reward(**kwargs)
        self.assertEqual(quote, repeated)
        self.assertEqual(len(quote.reward_quote_id), 32)
        self.assertEqual(len(quote.contribution_id), 32)
        self.assertEqual(quote.amount_atomic, 1_080_000)
        self.assertIs(type(quote.amount_atomic), int)
        self.assertEqual(quote.session_id, "session-001")
        self.assertEqual(quote.chunk_ids, ("chunk-001", "chunk-002"))
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(quote.to_dict())

    def test_quote_clamps_to_mission_maximum_and_rounds_without_float_currency(self) -> None:
        clamped = quote_reward(
            mission=_mission(max_bounty_atomic=500_000),
            session_id="session-001",
            chunk_ids=("chunk-001",),
            coverage_score=1.0,
            quality_score=1.0,
            freshness_multiplier=2.0,
            base_bounty_atomic=1_000_000,
            created_at_ns=1_800_000_100_000_000_000,
        )
        self.assertEqual(clamped.amount_atomic, 500_000)
        with self.assertRaisesRegex(ValueError, "positive atomic amount"):
            quote_reward(
                mission=_mission(max_bounty_atomic=10),
                session_id="session-001",
                chunk_ids=("chunk-001",),
                coverage_score=0.5,
                quality_score=1.0,
                freshness_multiplier=1.0,
                base_bounty_atomic=1,
                created_at_ns=1_800_000_100_000_000_000,
            )

    def test_quote_rejects_factor_and_eligibility_violations(self) -> None:
        with self.assertRaisesRegex(ValueError, "freshness_multiplier"):
            quote_reward(
                mission=_mission(),
                session_id="session-001",
                chunk_ids=("chunk-001",),
                coverage_score=1.0,
                quality_score=1.0,
                freshness_multiplier=2.1,
                base_bounty_atomic=1,
                created_at_ns=1_800_000_100_000_000_000,
            )

    def test_quote_identity_binds_chunk_lineage(self) -> None:
        common = {
            "mission": _mission(),
            "coverage_score": 1.0,
            "quality_score": 1.0,
            "freshness_multiplier": 1.0,
            "base_bounty_atomic": 100,
            "created_at_ns": 1_800_000_100_000_000_000,
        }
        first = quote_reward(session_id="ab", chunk_ids=("c",), **common)
        second = quote_reward(session_id="a", chunk_ids=("bc",), **common)
        changed = quote_reward(
            session_id="ab", chunk_ids=("different",), **common
        )

        self.assertNotEqual(first.contribution_id, second.contribution_id)
        self.assertNotEqual(first.reward_quote_id, changed.reward_quote_id)
        with self.assertRaisesRegex(ValueError, "minimum quality"):
            quote_reward(
                mission=_mission(),
                session_id="session-001",
                chunk_ids=("chunk-001",),
                coverage_score=1.0,
                quality_score=0.7,
                freshness_multiplier=1.0,
                base_bounty_atomic=1,
                created_at_ns=1_800_000_100_000_000_000,
            )

    def test_dispatch_and_quote_cli_complete_the_off_chain_economic_flow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            mission_path = Path(directory) / "mission.json"
            quote_path = Path(directory) / "quote.json"
            generate_deterministic_fixture(capture, duration_s=1.0, seed=42)

            dispatched = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "dispatch-mission",
                    "--output",
                    str(mission_path),
                    "--json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            quoted = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "quote-reward",
                    "--input",
                    str(capture),
                    "--mission",
                    str(mission_path),
                    "--output",
                    str(quote_path),
                    "--json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(dispatched.returncode, 0, dispatched.stderr)
            self.assertEqual(quoted.returncode, 0, quoted.stderr)
            summary = json.loads(quoted.stdout)
            payload = json.loads(quote_path.read_text(encoding="utf-8"))
            self.assertIs(type(payload["amount_atomic"]), int)
            self.assertEqual(summary["amount_atomic"], payload["amount_atomic"])
            self.assertEqual(summary["session_id"], payload["session_id"])
            self.assertGreater(len(payload["chunk_ids"]), 0)


if __name__ == "__main__":
    unittest.main()
