from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.missions.manager import (
    MappingCampaignManager,
    USDC_ATOMIC_UNITS,
    generate_mapping_mission,
    is_mission_expired,
    load_mapping_mission,
    write_mapping_mission,
)


SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "schemas"
    / "autonomy"
    / "qvet.mission.v1.json"
)


def _mission(
    *, budget_atomic: int = 5_000_000, max_bounty_atomic: int = 500_000
) -> MappingMissionV1:
    return generate_mapping_mission(
        campaign_id="campaign-001",
        target_cells=("cell-b", "cell-a"),
        valid_from_ns=1_800_000_000_000_000_000,
        valid_until_ns=1_800_086_400_000_000_000,
        minimum_quality=0.8,
        budget_atomic=budget_atomic,
        max_bounty_atomic=max_bounty_atomic,
        created_at_ns=1_799_999_000_000_000_000,
    )


class MappingMissionTests(unittest.TestCase):
    def test_generation_is_deterministic_canonical_and_schema_valid(self) -> None:
        mission = _mission()
        repeated = _mission()
        expected_id = hashlib.sha256(
            (
                "campaign-001"
                + "cell-a"
                + "cell-b"
                + "1800000000000000000"
            ).encode("utf-8")
        ).hexdigest()[:16]

        self.assertEqual(mission, repeated)
        self.assertEqual(mission.mission_id, expected_id)
        self.assertEqual(mission.target_h3_cells, ("cell-a", "cell-b"))
        self.assertEqual(mission.currency, "USDC")
        self.assertEqual(USDC_ATOMIC_UNITS, 1_000_000)
        self.assertIs(type(mission.budget_atomic), int)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(mission.to_dict())

    def test_contract_rejects_budget_and_expiration_invariants(self) -> None:
        with self.assertRaisesRegex(ValueError, "budget"):
            _mission(budget_atomic=100, max_bounty_atomic=101)
        with self.assertRaisesRegex(ValueError, "expiration"):
            generate_mapping_mission(
                campaign_id="campaign-001",
                target_cells=("cell-a",),
                valid_from_ns=100,
                valid_until_ns=100,
                minimum_quality=0.8,
                budget_atomic=100,
                max_bounty_atomic=10,
                created_at_ns=90,
            )

    def test_campaign_manager_reserves_only_available_atomic_budget(self) -> None:
        manager = MappingCampaignManager(
            campaign_id="campaign-001", total_budget_atomic=5_000_000
        )
        first = manager.dispatch(
            target_cells=("cell-a",),
            valid_from_ns=100,
            valid_until_ns=200,
            minimum_quality=0.8,
            budget_atomic=3_000_000,
            max_bounty_atomic=500_000,
            created_at_ns=90,
        )
        manager.dispatch(
            target_cells=("cell-b",),
            valid_from_ns=100,
            valid_until_ns=200,
            minimum_quality=0.8,
            budget_atomic=2_000_000,
            max_bounty_atomic=500_000,
            created_at_ns=90,
        )

        self.assertEqual(manager.remaining_budget_atomic, 0)
        self.assertFalse(is_mission_expired(first, 199))
        self.assertTrue(is_mission_expired(first, 200))
        with self.assertRaisesRegex(ValueError, "campaign budget"):
            manager.dispatch(
                target_cells=("cell-c",),
                valid_from_ns=100,
                valid_until_ns=200,
                minimum_quality=0.8,
                budget_atomic=1,
                max_bounty_atomic=1,
                created_at_ns=90,
            )

    def test_mission_persistence_round_trip_is_canonical(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "mission.json"
            mission = _mission()
            write_mapping_mission(mission, output)

            self.assertEqual(load_mapping_mission(output), mission)
            self.assertEqual(output.read_text(encoding="utf-8"), mission.to_json() + "\n")


if __name__ == "__main__":
    unittest.main()
