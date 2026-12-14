from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

from solders.keypair import Keypair

from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import JsonValue, deterministic_id
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.rewards.capture_value import (
    CaptureIneligible,
    CellValue,
    price_atomic,
)
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from scripts.solana.test_capture_marketplace import prepare
from scripts.verify_capture_value import _verify_reward, verify

# The same point (41.7 N, 44.8 E) at H3 resolutions 7 and 8.
PARENT_CELL = "872c2aa95ffffff"
CHILD_CELL = "882c2aa959fffff"


class CaptureRewardTests(unittest.TestCase):
    def test_refresh_quote_binds_prior_cell_and_capture(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = prepare(root, "signed-refresh", 10_000_000, 2_500_000)
            proof = json.loads((root / "signed-capture-evidence.json").read_bytes())
            first = SignedCapture.model_validate(proof["signed_capture"])
            prior = _verify_reward(proof, first, "fixture")
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "chunks"
            ) as access:
                record = access.capture_attestation(
                    run["contributor_tenant"], run["refresh_session_id"]
                )
                dataset = access.get_capture_dataset_bytes(
                    run["contributor_tenant"], run["refresh_session_id"]
                )
            assert record is not None
            assert dataset is not None
            signed, key, source = record
            signed.verify(key)
            manifest = signed.manifest
            (baseline,) = prior.cells.values()
            cell = CellValue(
                baseline.h3_cell,
                int(manifest.observation_from_ns),
                10_000,
                baseline.observed_at_ns,
                baseline.quality_bps,
            )
            amount = price_atomic(prior.bounty, prior.target_count, (cell,))
            value: dict[str, JsonValue] = {
                **proof["value"],
                "cells": [cell.to_evidence()],
                "session_id": manifest.session_id,
                "capture_manifest_sha256": signed.sha256,
                "dataset_sha256": hashlib.sha256(dataset).hexdigest(),
                "amount_atomic": amount,
            }
            chunks = tuple(chunk.chunk_id for chunk in manifest.chunks)
            quote = replace(
                prior.quote,
                session_id=manifest.session_id,
                chunk_ids=chunks,
                contribution_id=deterministic_id(
                    "qvet.contribution/1",
                    {"session_id": manifest.session_id, "chunk_ids": list(chunks)},
                ),
                reward_quote_id=deterministic_id("qvet.capture_reward_quote/1", value),
                amount_atomic=amount,
            )
            review: dict[str, JsonValue] = {"quote": quote.to_dict(), "value": value}
            self.assertEqual(_verify_reward(review, signed, source, prior).quote, quote)
            for changed in (
                replace(quote, expires_at_ns=quote.expires_at_ns + 1),
                replace(quote, contribution_id=prior.quote.contribution_id),
                replace(quote, coverage_score=0.5),
            ):
                with self.assertRaisesRegex(ValueError, "quote do not agree"):
                    _verify_reward(
                        {**review, "quote": changed.to_dict()}, signed, source, prior
                    )
            for field, replacement, reason in (
                ("gain_bps", cell.gain_bps + 1, "marginal value"),
                (
                    "previous_at_ns",
                    str(baseline.observed_at_ns + 1),
                    "prior paid coverage",
                ),
            ):
                value["cells"] = [{**cell.to_evidence(), field: replacement}]
                with self.assertRaisesRegex(ValueError, reason):
                    _verify_reward(review, signed, source, prior)

    def test_local_review_proof_links_the_same_reserved_capture(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proof = prepare(
                root,
                "bound-capture",
                10_000_000,
                2_500_000,
                registered=("sr-" + "ab" * 32, Keypair()),
                useful_coverage=True,
            )
            audited = verify(root, public_key=None, dataset=None)
            self.assertEqual(
                audited["fixture_coverage"], "bound_to_mission_and_capture"
            )
            self.assertEqual(audited["reward_quote_id"], proof["reward_quote_id"])
            self.assertEqual(audited["settlement"], "not_supplied")

    def test_revoked_device_cannot_quote_an_already_published_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proof = prepare(root, "signed-capture", 10_000_000, 2_500_000)
            tenant = proof["contributor_tenant"]
            with (
                EnterpriseStore(root / "enterprise.sqlite3", root / "chunks") as access,
                AutonomyWorkflowStore(root / "workflow.sqlite3") as workflow,
            ):
                before = workflow.campaign_snapshot("signed-capture").reserved_atomic
                session_id = proof["refresh_session_id"]
                access.revoke_device_key(
                    tenant, access.capture_session(tenant, session_id).device_id, 1
                )
                with self.assertRaises(CaptureIneligible) as caught:
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id=tenant,
                        mission_id="local-validator-mission",
                        session_id=session_id,
                        now_ns=time.time_ns(),
                    )
                self.assertEqual(caught.exception.code, "INVALID_DEVICE_EVIDENCE")
                self.assertEqual(
                    workflow.campaign_snapshot("signed-capture").reserved_atomic, before
                )

    def test_one_signed_capture_cannot_reserve_two_customer_campaigns(self) -> None:
        now = 2_000_000_000
        cell = PARENT_CELL
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "workflow.db"
            with AutonomyWorkflowStore(db) as store:
                for campaign in ("first", "second"):
                    store.register_campaign(
                        campaign_id=campaign,
                        budget_atomic=2000,
                        max_bounty_atomic=1000,
                        created_at_ns=now,
                        expires_at_ns=now + 60_000_000_000,
                        owner_tenant_id=campaign,
                    )
                    store.register_mission(
                        MappingMissionV1(
                            mission_id=campaign,
                            campaign_id=campaign,
                            target_h3_cells=(cell,),
                            valid_from_ns=now,
                            valid_until_ns=now + 60_000_000_000,
                            minimum_quality=0.25,
                            currency="USDC",
                            budget_atomic=2000,
                            max_bounty_atomic=1000,
                            status="OPEN",
                            created_at_ns=now,
                        )
                    )
                    store.authorize_capture_contributor(
                        campaign, campaign, "fleet", str(Keypair().pubkey())
                    )

            def submit(
                store: AutonomyWorkflowStore, mission: str, coverage: str | None = None
            ) -> str:
                return store.register_verified_capture(
                    mission_id=mission,
                    tenant_id="fleet",
                    session_id="session-X",
                    chunk_ids=("chunk-X",),
                    dataset_sha256="a" * 64,
                    manifest_sha256="b" * 64,
                    source="fixture",
                    observed_at_ns=now,
                    now_ns=now,
                    coverage={cell: 9000},
                    fixture_coverage_sha256=coverage,
                ).reward_quote_id

            with AutonomyWorkflowStore(db) as store:
                quote = submit(store, "first", "c" * 64)
            with AutonomyWorkflowStore(db) as reopened:
                self.assertEqual(submit(reopened, "first", "c" * 64), quote)
                with self.assertRaisesRegex(CaptureIneligible, "CONFLICTING_CAPTURE"):
                    submit(reopened, "first", "d" * 64)
                with self.assertRaises(CaptureIneligible) as rejected:
                    submit(reopened, "second")
                self.assertEqual(rejected.exception.code, "CAPTURE_ALREADY_COMMITTED")
                self.assertEqual(
                    reopened.campaign_snapshot("second", now_ns=now).available_atomic,
                    2000,
                )

    def test_verified_campaign_does_not_count_the_same_area_at_two_resolutions(
        self,
    ) -> None:
        now = time.time_ns()
        expires = now + 60_000_000_000
        first = MappingMissionV1(
            mission_id="first",
            campaign_id="coverage-campaign",
            target_h3_cells=(PARENT_CELL,),
            valid_from_ns=now,
            valid_until_ns=expires,
            minimum_quality=0.25,
            currency="USDC",
            budget_atomic=1000,
            max_bounty_atomic=1000,
            status="OPEN",
            created_at_ns=now,
        )
        second = replace(
            first,
            mission_id="second",
            target_h3_cells=(CHILD_CELL,),
        )
        with (
            tempfile.TemporaryDirectory() as directory,
            AutonomyWorkflowStore(Path(directory) / "workflow.db") as store,
        ):
            store.register_campaign(
                campaign_id=first.campaign_id,
                budget_atomic=2000,
                max_bounty_atomic=1000,
                created_at_ns=now,
                expires_at_ns=expires,
                owner_tenant_id="sponsor",
            )
            store.register_mission(first)
            store.register_mission(second)
            recipient = str(Keypair().pubkey())
            store.authorize_capture_contributor(
                first.mission_id, "sponsor", "fleet", recipient
            )
            with self.assertRaisesRegex(ValueError, "share one H3 resolution"):
                store.authorize_capture_contributor(
                    second.mission_id, "sponsor", "fleet", recipient
                )

    def test_signed_workflow_qualifies_only_marginal_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proof = prepare(root, "signed-capture", 10_000_000, 2_500_000)
            self.assertEqual(proof.get("pricing_version"), "capture-value/1")
            self.assertRegex(proof["capture_manifest_sha256"], "^[0-9a-f]{64}$")
            self.assertNotEqual(proof["sponsor_tenant"], proof["contributor_tenant"])
            self.assertEqual(proof["repeat_outcome"], "REDUNDANT_COVERAGE")
            amount = int(proof["reward_amount_atomic"])
            self.assertGreater(amount, 0)
            with AutonomyWorkflowStore(root / "workflow.sqlite3") as store:
                snapshot = store.campaign_snapshot("signed-capture")
                self.assertEqual(snapshot.reserved_atomic, amount)
                self.assertEqual(snapshot.available_atomic, 10_000_000 - amount)
                expired = store.campaign_snapshot(
                    "signed-capture", now_ns=time.time_ns() + 3_600_000_000_000
                )
                self.assertEqual(expired.reserved_atomic, 0)
                decision = store.verified_capture_evidence(proof["reward_quote_id"])
                self.assertIsNotNone(decision)
                assert decision is not None
                unrelated = str(Keypair().pubkey())
                now = time.time_ns()

                def begin(network: str, recipient: str) -> None:
                    store.begin_settlement(
                        reward_quote_id=proof["reward_quote_id"],
                        settlement_id="fixture-attempt",
                        idempotency_key="fixture-attempt",
                        program_address=unrelated,
                        marketplace_config_address=unrelated,
                        campaign_address=unrelated,
                        campaign_vault_address=unrelated,
                        claim_address=unrelated,
                        contributor_token_account=unrelated,
                        treasury_token_account=unrelated,
                        mint=unrelated,
                        network=network,
                        recipient=recipient,
                        submitted_at_ns=now,
                    )

                with self.assertRaisesRegex(ValueError, "recipient does not match"):
                    begin("localnet", unrelated)
                with self.assertRaisesRegex(ValueError, "isolated local validator"):
                    begin("devnet", str(decision["recipient"]))
                begin("localnet", str(decision["recipient"]))
                self.assertEqual(
                    store.campaign_snapshot(
                        "signed-capture", now_ns=now + 3_600_000_000_000
                    ).reserved_atomic,
                    amount,
                )
            command = [sys.executable, "-m", "scripts.verify_capture_value", str(root)]
            result = subprocess.run(
                command, capture_output=True, text=True, check=False
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                json.loads(result.stdout)["reward_quote_id"], proof["reward_quote_id"]
            )
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "chunks"
            ) as access:
                self.assertIsNone(
                    access.get_capture_dataset_bytes(
                        "local-validator-sponsor", proof["capture_session_id"]
                    )
                )
                original = access.get_capture_dataset_bytes(
                    "local-validator-tenant", proof["capture_session_id"]
                )
            self.assertIsNotNone(original)
            assert original is not None
            dataset = root / "restricted.json"
            dataset.write_bytes(original)
            with_source = subprocess.run(
                [*command, "--dataset", str(dataset)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(with_source.returncode, 0, with_source.stderr)
            self.assertEqual(
                json.loads(with_source.stdout)["dataset"], "bytes_verified"
            )
            dataset.write_bytes(original + b"\n")
            substituted = subprocess.run(
                [*command, "--dataset", str(dataset)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(substituted.returncode, 0)
            self.assertIn("dataset digest", substituted.stderr)
            evidence = root / "signed-capture-evidence.json"
            changed = json.loads(evidence.read_text(encoding="utf-8"))
            changed["value"]["amount_atomic"] += 1
            evidence.write_text(json.dumps(changed), encoding="utf-8")
            rejected = subprocess.run(
                command, capture_output=True, text=True, check=False
            )
            self.assertNotEqual(rejected.returncode, 0)

    def test_capture_quote_replay_and_duplicate_cell_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            campaign = "test-capture-reward"
            proof = prepare(root, campaign, 10_000_000, 2_500_000, verified=False)
            with (
                EnterpriseStore(root / "enterprise.sqlite3", root / "chunks") as access,
                AutonomyWorkflowStore(root / "workflow.sqlite3") as workflow,
            ):
                quote = workflow.snapshot(campaign).reward_quotes[0]
                mission = workflow.mapping_mission(quote.mission_id)
                self.assertEqual(quote.reward_quote_id, proof["reward_quote_id"])
                self.assertEqual(quote.coverage_score, 1)
                self.assertGreater(quote.quality_score, 0)
                with self.assertRaisesRegex(ValueError, "VERIFIED_CAPTURE_REQUIRED"):
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="local-validator-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=time.time_ns(),
                    )
                self.assertEqual(
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="local-validator-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=time.time_ns(),
                        allow_unsigned_fixture=True,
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
                        allow_unsigned_fixture=True,
                    )
                with self.assertRaisesRegex(ValueError, "mission window"):
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id="local-validator-tenant",
                        mission_id=quote.mission_id,
                        session_id=quote.session_id,
                        now_ns=mission.valid_until_ns,
                        allow_unsigned_fixture=True,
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
