from __future__ import annotations

import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from scripts.solana.test_capture_marketplace import prepare


class CaptureRewardTests(unittest.TestCase):
    def test_capture_quote_replay_and_duplicate_cell_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            campaign = "test-capture-reward"
            proof = prepare(root, campaign, 10_000_000, 2_500_000)
            with (
                EnterpriseStore(root / "enterprise.sqlite3", root / "chunks") as access,
                AutonomyWorkflowStore(root / "workflow.sqlite3") as workflow,
            ):
                quote = workflow.snapshot(campaign).reward_quotes[0]
                mission = workflow.mapping_mission(quote.mission_id)
                self.assertEqual(quote.reward_quote_id, proof["reward_quote_id"])
                self.assertEqual(quote.coverage_score, 1)
                self.assertGreater(quote.quality_score, 0)
                self.assertEqual(
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="local-validator-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=time.time_ns(),
                    ),
                    quote,
                )
                with self.assertRaisesRegex(ValueError, "not assigned"):
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="other-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=time.time_ns(),
                    )
                with self.assertRaisesRegex(ValueError, "mission window"):
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="local-validator-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=mission.valid_until_ns,
                    )
                with self.assertRaisesRegex(ValueError, "different capture evidence"):
                    workflow.register_reward_quote(
                        quote,
                        dataset_sha256="a" * 64,
                        covered_cells=mission.target_h3_cells,
                    )
                with self.assertRaisesRegex(ValueError, "coverage was already quoted"):
                    workflow.register_reward_quote(
                        replace(
                            quote,
                            reward_quote_id="second-quote",
                            session_id="second-session",
                            contribution_id="second-contribution",
                        ),
                        dataset_sha256="b" * 64,
                        covered_cells=mission.target_h3_cells,
                    )
                self.assertEqual(workflow.snapshot(campaign).reward_quotes, (quote,))
