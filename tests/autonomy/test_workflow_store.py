from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.missions.manager import generate_mapping_mission
from qvet_autonomy.rewards.quoter import quote_reward
from qvet_autonomy.workflow import AutonomyWorkflowStore


class AutonomyWorkflowStoreTests(unittest.TestCase):
    def test_persists_one_idempotent_campaign_to_settlement_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory) / "workflow.sqlite3"
            mission = _mission()
            quote = _quote(mission)

            with AutonomyWorkflowStore(store_path) as store:
                store.register_campaign(
                    campaign_id=mission.campaign_id,
                    budget_atomic=mission.budget_atomic,
                    max_bounty_atomic=mission.max_bounty_atomic,
                    created_at_ns=mission.created_at_ns,
                    expires_at_ns=mission.valid_until_ns,
                )
                self.assertEqual(store.register_mission(mission), mission)
                self.assertEqual(store.register_mission(mission), mission)
                self.assertEqual(store.register_reward_quote(quote), quote)
                self.assertEqual(store.register_reward_quote(quote), quote)
                first = store.settle_mock(
                    reward_quote_id=quote.reward_quote_id,
                    keypair_path="offline-settlement-authority.json",
                    rpc_url="mock://localnet",
                    settled_at_ns=quote.created_at_ns + 1,
                )
                repeated = store.settle_mock(
                    reward_quote_id=quote.reward_quote_id,
                    keypair_path="offline-settlement-authority.json",
                    rpc_url="mock://localnet",
                    settled_at_ns=quote.created_at_ns + 2,
                )
                snapshot = store.snapshot(mission.campaign_id)

            self.assertFalse(first.replayed)
            self.assertTrue(repeated.replayed)
            self.assertEqual(repeated.receipt, first.receipt)
            self.assertEqual(first.receipt.campaign_id, mission.campaign_id)
            self.assertEqual(first.receipt.mission_id, mission.mission_id)
            self.assertEqual(first.receipt.contribution_id, quote.contribution_id)
            self.assertEqual(snapshot.campaign.allocated_atomic, mission.budget_atomic)
            self.assertEqual(snapshot.campaign.settled_atomic, quote.amount_atomic)
            self.assertEqual(snapshot.campaign.remaining_atomic, 7_500_000)
            self.assertEqual(snapshot.missions, (mission,))
            self.assertEqual(snapshot.reward_quotes, (quote,))
            self.assertEqual(snapshot.settlements, (first.receipt,))

            with AutonomyWorkflowStore(store_path) as reopened:
                self.assertEqual(
                    reopened.snapshot(mission.campaign_id).to_dict(),
                    snapshot.to_dict(),
                )

    def test_rejects_budget_overallocation_and_expired_settlement(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mission = _mission()
            quote = _quote(mission)
            with AutonomyWorkflowStore(Path(directory) / "workflow.sqlite3") as store:
                store.register_campaign(
                    campaign_id=mission.campaign_id,
                    budget_atomic=mission.budget_atomic,
                    max_bounty_atomic=mission.max_bounty_atomic,
                    created_at_ns=mission.created_at_ns,
                    expires_at_ns=mission.valid_until_ns,
                )
                store.register_mission(mission)
                conflicting = generate_mapping_mission(
                    campaign_id=mission.campaign_id,
                    target_cells=("8928308280fffff",),
                    valid_from_ns=mission.valid_from_ns,
                    valid_until_ns=mission.valid_until_ns,
                    minimum_quality=0.8,
                    budget_atomic=1,
                    max_bounty_atomic=1,
                    created_at_ns=mission.created_at_ns + 1,
                )
                with self.assertRaisesRegex(ValueError, "allocations"):
                    store.register_mission(conflicting)
                store.register_reward_quote(quote)
                with self.assertRaisesRegex(ValueError, "expired"):
                    store.settle_mock(
                        reward_quote_id=quote.reward_quote_id,
                        keypair_path="offline-settlement-authority.json",
                        rpc_url="mock://localnet",
                        settled_at_ns=quote.expires_at_ns + 1,
                    )
                self.assertEqual(store.snapshot(mission.campaign_id).settlements, ())

    def test_rolls_back_campaign_accounting_when_settlement_insert_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store_path = Path(directory) / "workflow.sqlite3"
            mission = _mission()
            quote = _quote(mission)
            with AutonomyWorkflowStore(store_path) as store:
                store.register_campaign(
                    campaign_id=mission.campaign_id,
                    budget_atomic=mission.budget_atomic,
                    max_bounty_atomic=mission.max_bounty_atomic,
                    created_at_ns=mission.created_at_ns,
                    expires_at_ns=mission.valid_until_ns,
                )
                store.register_mission(mission)
                store.register_reward_quote(quote)

            connection = sqlite3.connect(store_path)
            connection.execute(
                """
                CREATE TRIGGER reject_settlement BEFORE INSERT ON settlements
                BEGIN SELECT RAISE(ABORT, 'injected settlement failure'); END
                """
            )
            connection.commit()
            connection.close()

            with AutonomyWorkflowStore(store_path) as store:
                with self.assertRaisesRegex(sqlite3.IntegrityError, "injected"):
                    store.settle_mock(
                        reward_quote_id=quote.reward_quote_id,
                        keypair_path="offline-settlement-authority.json",
                        rpc_url="mock://localnet",
                        settled_at_ns=quote.created_at_ns + 1,
                    )
                snapshot = store.snapshot(mission.campaign_id)
                self.assertEqual(snapshot.campaign.settled_atomic, 0)
                self.assertEqual(snapshot.settlements, ())

    def test_rejects_conflicting_contribution_lineage_and_non_mock_replay(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mission = _mission()
            quote = _quote(mission)
            with AutonomyWorkflowStore(Path(directory) / "workflow.sqlite3") as store:
                store.register_campaign(
                    campaign_id=mission.campaign_id,
                    budget_atomic=mission.budget_atomic,
                    max_bounty_atomic=mission.max_bounty_atomic,
                    created_at_ns=mission.created_at_ns,
                    expires_at_ns=mission.valid_until_ns,
                )
                store.register_mission(mission)
                store.register_reward_quote(quote)
                conflicting = RewardQuoteV1(
                    reward_quote_id="quote-conflicting-lineage",
                    contribution_id=quote.contribution_id,
                    mission_id=quote.mission_id,
                    session_id="different-session",
                    chunk_ids=quote.chunk_ids,
                    currency=quote.currency,
                    coverage_score=quote.coverage_score,
                    freshness_multiplier=quote.freshness_multiplier,
                    quality_score=quote.quality_score,
                    amount_atomic=quote.amount_atomic,
                    pricing_version=quote.pricing_version,
                    created_at_ns=quote.created_at_ns,
                    expires_at_ns=quote.expires_at_ns,
                )
                with self.assertRaisesRegex(ValueError, "different lineage"):
                    store.register_reward_quote(conflicting)

                store.settle_mock(
                    reward_quote_id=quote.reward_quote_id,
                    keypair_path="offline-settlement-authority.json",
                    rpc_url="mock://localnet",
                    settled_at_ns=quote.created_at_ns + 1,
                )
                with self.assertRaisesRegex(ValueError, "mock://"):
                    store.settle_mock(
                        reward_quote_id=quote.reward_quote_id,
                        keypair_path="offline-settlement-authority.json",
                        rpc_url="https://api.devnet.solana.com",
                        settled_at_ns=quote.created_at_ns + 2,
                    )


def _mission() -> MappingMissionV1:
    return generate_mapping_mission(
        campaign_id="campaign-001",
        target_cells=("8928308280fffff",),
        valid_from_ns=1_800_000_000_000_000_000,
        valid_until_ns=1_800_086_400_000_000_000,
        minimum_quality=0.8,
        budget_atomic=10_000_000,
        max_bounty_atomic=2_500_000,
        created_at_ns=1_799_999_000_000_000_000,
    )


def _quote(mission: MappingMissionV1) -> RewardQuoteV1:
    return quote_reward(
        mission=mission,
        session_id="session-001",
        chunk_ids=("chunk-001", "chunk-002"),
        coverage_score=1.0,
        quality_score=0.9,
        freshness_multiplier=1.25,
        base_bounty_atomic=mission.max_bounty_atomic,
        created_at_ns=mission.valid_from_ns + 1,
    )


if __name__ == "__main__":
    unittest.main()
