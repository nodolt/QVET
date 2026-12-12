"""SQLite-backed state for autonomy campaigns and contributor settlement."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

import h3  # type: ignore[import-untyped]
from solders.pubkey import Pubkey

from qvet_autonomy.contracts._base import JsonValue, canonical_json, deterministic_id
from qvet_autonomy.contracts._validation import (
    require_identifier,
    require_non_negative,
    require_positive_atomic,
)
from qvet_autonomy.contracts.device_admission import DeviceAdmission
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.contracts.settlement_receipt import SettlementReceiptV1
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.rewards.capture_value import (
    BPS,
    MIN_GAIN_BPS,
    POLICY,
    CaptureIneligible,
    CellValue,
    price_atomic,
)
from qvet_autonomy.rewards.quoter import QUOTE_LIFETIME_NS
from qvet_autonomy.rewards.settlement import create_mock_settlement_receipt

WORKFLOW_SCHEMA_VERSION = 4
_PENDING_SETTLEMENT_STATUSES = ("SUBMITTED", "CONFIRMED")


@dataclass(frozen=True, slots=True)
class CampaignSnapshot:
    campaign_id: str
    budget_atomic: int
    max_bounty_atomic: int
    allocated_atomic: int
    settled_atomic: int
    reserved_atomic: int
    created_at_ns: int
    expires_at_ns: int

    @property
    def remaining_atomic(self) -> int:
        return self.budget_atomic - self.settled_atomic

    @property
    def available_atomic(self) -> int:
        return self.remaining_atomic - self.reserved_atomic

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "campaign_id": self.campaign_id,
            "budget_atomic": self.budget_atomic,
            "max_bounty_atomic": self.max_bounty_atomic,
            "allocated_atomic": self.allocated_atomic,
            "settled_atomic": self.settled_atomic,
            "reserved_atomic": self.reserved_atomic,
            "remaining_atomic": self.remaining_atomic,
            "available_atomic": self.available_atomic,
            "created_at_ns": self.created_at_ns,
            "expires_at_ns": self.expires_at_ns,
        }


@dataclass(frozen=True, slots=True)
class SettlementResult:
    receipt: SettlementReceiptV1
    replayed: bool


@dataclass(frozen=True, slots=True)
class SettlementAttempt:
    settlement_id: str
    reward_quote_id: str
    idempotency_key: str
    network: str
    program_address: str | None
    marketplace_config_address: str | None
    campaign_address: str | None
    campaign_vault_address: str | None
    claim_address: str | None
    recipient: str
    contributor_token_account: str | None
    treasury_token_account: str | None
    mint: str
    status: str
    submitted_at_ns: int
    transaction_signature: str | None
    confirmed_at_ns: int | None
    confirmation_slot: int | None
    finalized_at_ns: int | None
    failed_at_ns: int | None
    failure_code: str | None
    reconcile_attempts: int
    next_reconcile_at_ns: int | None
    last_reconciled_at_ns: int | None
    last_reconcile_error: str | None
    lease_owner: str | None
    lease_expires_at_ns: int | None
    device_admission: DeviceAdmission | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "settlement_id": self.settlement_id,
            "reward_quote_id": self.reward_quote_id,
            "idempotency_key": self.idempotency_key,
            "network": self.network,
            "program_address": self.program_address,
            "marketplace_config_address": self.marketplace_config_address,
            "campaign_address": self.campaign_address,
            "campaign_vault_address": self.campaign_vault_address,
            "claim_address": self.claim_address,
            "recipient": self.recipient,
            "contributor_token_account": self.contributor_token_account,
            "treasury_token_account": self.treasury_token_account,
            "mint": self.mint,
            "status": self.status,
            "submitted_at_ns": self.submitted_at_ns,
            "transaction_signature": self.transaction_signature,
            "confirmed_at_ns": self.confirmed_at_ns,
            "confirmation_slot": self.confirmation_slot,
            "finalized_at_ns": self.finalized_at_ns,
            "failed_at_ns": self.failed_at_ns,
            "failure_code": self.failure_code,
            "reconcile_attempts": self.reconcile_attempts,
            "next_reconcile_at_ns": self.next_reconcile_at_ns,
            "last_reconciled_at_ns": self.last_reconciled_at_ns,
            "last_reconcile_error": self.last_reconcile_error,
            "lease_owner": self.lease_owner,
            "lease_expires_at_ns": self.lease_expires_at_ns,
        }


@dataclass(frozen=True, slots=True)
class SettlementEvent:
    event_id: int
    idempotency_key: str
    event_type: str
    occurred_at_ns: int
    details: dict[str, JsonValue]


@dataclass(frozen=True, slots=True)
class SettlementAttemptResult:
    attempt: SettlementAttempt
    replayed: bool


@dataclass(frozen=True, slots=True)
class WorkflowSnapshot:
    campaign: CampaignSnapshot
    missions: tuple[MappingMissionV1, ...]
    reward_quotes: tuple[RewardQuoteV1, ...]
    settlement_attempts: tuple[SettlementAttempt, ...]
    settlements: tuple[SettlementReceiptV1, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema": "qvet.autonomy_workflow_snapshot/3",
            "schema_version": 3,
            "execution_mode": "deterministic_local",
            "campaign": self.campaign.to_dict(),
            "missions": [mission.to_dict() for mission in self.missions],
            "reward_quotes": [quote.to_dict() for quote in self.reward_quotes],
            "settlement_attempts": [
                attempt.to_dict() for attempt in self.settlement_attempts
            ],
            "settlements": [receipt.to_dict() for receipt in self.settlements],
        }


class AutonomyWorkflowStore:
    """Own the durable, transactional state of a local autonomy workflow."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, timeout=5.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
        self._initialize_schema()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._connection.close()

    def register_campaign(
        self,
        *,
        campaign_id: str,
        budget_atomic: int,
        max_bounty_atomic: int,
        created_at_ns: int,
        expires_at_ns: int,
        owner_tenant_id: str | None = None,
        legacy_owner_tenant_id: str | None = None,
    ) -> CampaignSnapshot:
        require_identifier(campaign_id, "campaign_id")
        budget = require_positive_atomic(budget_atomic, "budget_atomic")
        bounty = require_positive_atomic(max_bounty_atomic, "max_bounty_atomic")
        require_non_negative(created_at_ns, "created_at_ns")
        require_non_negative(expires_at_ns, "expires_at_ns")
        if bounty > budget:
            raise ValueError("campaign maximum bounty cannot exceed its budget")
        if expires_at_ns <= created_at_ns:
            raise ValueError("campaign expiration must follow creation")

        expected = (budget, bounty, created_at_ns, expires_at_ns)
        if owner_tenant_id is not None:
            require_identifier(owner_tenant_id, "owner_tenant_id")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            existing = self._connection.execute(
                """
                SELECT budget_atomic, max_bounty_atomic, created_at_ns, expires_at_ns
                FROM campaigns WHERE campaign_id = ?
                """,
                (campaign_id,),
            ).fetchone()
            if owner_tenant_id is not None:
                owner = self.campaign_owner(campaign_id) or legacy_owner_tenant_id
                if (owner is not None and owner != owner_tenant_id) or (
                    existing is not None and owner is None
                ):
                    raise ValueError("Campaign is not available to this tenant")
            if existing is None:
                self._connection.execute(
                    """
                    INSERT INTO campaigns (
                        campaign_id, budget_atomic, max_bounty_atomic,
                        created_at_ns, expires_at_ns, settled_atomic
                    ) VALUES (?, ?, ?, ?, ?, 0)
                    """,
                    (campaign_id, *expected),
                )
            elif tuple(existing) != expected:
                raise ValueError("campaign ID already exists with different terms")
            if owner_tenant_id is not None:
                self._connection.execute(
                    """INSERT INTO campaign_tenants (campaign_id, tenant_id) VALUES (?, ?)
                       ON CONFLICT (campaign_id) DO NOTHING""",
                    (campaign_id, owner_tenant_id),
                )
        return self.campaign_snapshot(campaign_id)

    def campaign_owner(self, campaign_id: str) -> str | None:
        row = self._connection.execute(
            "SELECT tenant_id FROM campaign_tenants WHERE campaign_id = ?",
            (campaign_id,),
        ).fetchone()
        return None if row is None else str(row["tenant_id"])

    def register_mission(
        self, mission: MappingMissionV1, *, owner: str | None = None
    ) -> MappingMissionV1:
        payload = mission.to_json()
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            if owner is not None and self.campaign_owner(mission.campaign_id) != owner:
                raise PermissionError("campaign is not accessible")
            campaign = self._campaign_row(mission.campaign_id)
            if owner is not None and mission.valid_from_ns < int(
                campaign["created_at_ns"]
            ):
                raise ValueError("mission window starts before the campaign")
            if mission.max_bounty_atomic > int(campaign["max_bounty_atomic"]):
                raise ValueError("mission bounty exceeds the campaign maximum")
            if mission.created_at_ns < int(campaign["created_at_ns"]):
                raise ValueError("mission predates its campaign")
            if mission.valid_until_ns > int(campaign["expires_at_ns"]):
                raise ValueError("mission window exceeds campaign expiration")
            existing = self._connection.execute(
                "SELECT payload_json FROM missions WHERE mission_id = ?",
                (mission.mission_id,),
            ).fetchone()
            if existing is not None:
                if str(existing["payload_json"]) != payload:
                    raise ValueError("mission ID already exists with different terms")
                self._connection.commit()
                return mission
            allocated = self._allocated_budget(mission.campaign_id)
            if allocated + mission.budget_atomic > int(campaign["budget_atomic"]):
                raise ValueError("mission allocations exceed the campaign budget")
            self._connection.execute(
                """
                INSERT INTO missions (mission_id, campaign_id, payload_json)
                VALUES (?, ?, ?)
                """,
                (mission.mission_id, mission.campaign_id, payload),
            )
            self._connection.commit()
        except BaseException:
            self._connection.rollback()
            raise
        return mission

    def mapping_mission(self, mission_id: str) -> MappingMissionV1:
        return self._mission(mission_id)

    def collection_baseline(
        self, mission_id: str, owner: str, *, now_ns: int
    ) -> tuple[MappingMissionV1, dict[str, tuple[int, int]], int]:
        with self._connection:
            self._connection.execute("BEGIN")
            mission = self._mission(mission_id)
            if self.campaign_owner(mission.campaign_id) != owner:
                raise PermissionError("mapping mission is not accessible")
            if (
                mission.status != "OPEN"
                or not mission.valid_from_ns <= now_ns < mission.valid_until_ns
            ):
                raise ValueError("mapping mission is not active")
            indexed = self._connection.execute(
                """SELECT h3_cell, observed_at_ns, quality_bps FROM (
                       SELECT c.h3_cell, c.observed_at_ns, c.quality_bps,
                              ROW_NUMBER() OVER (
                                  PARTITION BY c.h3_cell ORDER BY c.observed_at_ns DESC, c.reward_quote_id
                              ) AS rank
                       FROM verified_reward_cells AS c JOIN settlement_attempts AS a USING (reward_quote_id)
                       WHERE c.campaign_id = ? AND a.status = 'FINALIZED' AND a.finalized_at_ns <= ?
                         AND c.observed_at_ns <= ? AND c.h3_cell IN (SELECT value FROM json_each(?))
                   ) WHERE rank = 1""",
                (
                    mission.campaign_id,
                    now_ns,
                    now_ns,
                    canonical_json(list(mission.target_h3_cells)),
                ),
            ).fetchall()
            coverage = {
                str(row["h3_cell"]): (
                    int(row["observed_at_ns"]),
                    int(row["quality_bps"]),
                )
                for row in indexed
            }
            budget = min(
                self.campaign_snapshot(
                    mission.campaign_id, now_ns=now_ns
                ).available_atomic,
                mission.budget_atomic
                - self._verified_mission_commitment(mission_id, now_ns),
            )
        return mission, coverage, max(0, budget)

    def _verified_mission_commitment(self, mission_id: str, now_ns: int) -> int:
        return int(
            self._connection.execute(
                """SELECT COALESCE(SUM(v.amount_atomic), 0)
               FROM verified_capture_rewards AS v LEFT JOIN settlement_attempts AS a USING (reward_quote_id)
               WHERE v.mission_id = ? AND (
                   a.status IN ('SUBMITTED', 'CONFIRMED', 'FINALIZED')
                   OR (a.status IS NULL AND v.expires_at_ns > ?))""",
                (mission_id, now_ns),
            ).fetchone()[0]
        )

    def authorize_capture_contributor(
        self,
        mission_id: str,
        sponsor_tenant: str,
        contributor_tenant: str,
        recipient: str,
    ) -> None:
        require_identifier(contributor_tenant, "contributor_tenant")
        if Pubkey.from_string(recipient) == Pubkey.default():
            raise ValueError("invalid contributor payout recipient")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            mission = self._mission(mission_id)
            if self.campaign_owner(mission.campaign_id) != sponsor_tenant:
                raise ValueError("mapping mission is not assigned to the sponsor")
            resolution = mission_target_resolution(mission)
            existing_mission = self._connection.execute(
                """SELECT c.mission_id FROM capture_contributors AS c JOIN missions AS m USING (mission_id)
                   WHERE m.campaign_id = ? LIMIT 1""",
                (mission.campaign_id,),
            ).fetchone()
            if (
                existing_mission is not None
                and mission_target_resolution(
                    self._mission(str(existing_mission["mission_id"]))
                )
                != resolution
            ):
                raise ValueError(
                    "verified missions in a campaign must share one H3 resolution"
                )
            if (
                self._connection.execute(
                    """SELECT 1 FROM reward_quotes AS q JOIN missions AS m USING (mission_id)
                   LEFT JOIN verified_capture_rewards AS v USING (reward_quote_id)
                   WHERE m.campaign_id = ? AND v.reward_quote_id IS NULL LIMIT 1""",
                    (mission.campaign_id,),
                ).fetchone()
                is not None
            ):
                raise ValueError(
                    "legacy campaign quotes cannot become verified capture rewards"
                )
            self._connection.execute(
                "INSERT OR IGNORE INTO capture_contributors VALUES (?, ?, ?)",
                (mission_id, contributor_tenant, recipient),
            )
            registered = self._connection.execute(
                "SELECT recipient FROM capture_contributors WHERE mission_id = ? AND tenant_id = ?",
                (mission_id, contributor_tenant),
            ).fetchone()
            if registered["recipient"] != recipient:
                raise ValueError("contributor payout recipient is already assigned")

    def verified_capture_evidence(self, quote_id: str) -> dict[str, JsonValue] | None:
        row = self._connection.execute(
            "SELECT evidence_json FROM verified_capture_rewards WHERE reward_quote_id = ?",
            (quote_id,),
        ).fetchone()
        return (
            None
            if row is None
            else _json_value_object(row["evidence_json"], "capture reward evidence")
        )

    def register_verified_capture(
        self,
        *,
        mission_id: str,
        tenant_id: str,
        session_id: str,
        chunk_ids: tuple[str, ...],
        dataset_sha256: str,
        manifest_sha256: str,
        source: str,
        observed_at_ns: int,
        now_ns: int,
        coverage: dict[str, int],
        fixture_coverage_sha256: str | None = None,
    ) -> RewardQuoteV1:
        if any(
            re.fullmatch(r"[a-f0-9]{64}", value) is None
            for value in (dataset_sha256, manifest_sha256)
        ):
            raise ValueError("capture rewards require immutable evidence digests")
        if source not in ("fixture", "operational"):
            raise ValueError("unknown verified capture evidence source")
        if fixture_coverage_sha256 is not None and (
            source != "fixture"
            or re.fullmatch(r"[a-f0-9]{64}", fixture_coverage_sha256) is None
        ):
            raise ValueError(
                "fixture coverage commitments require signed local evidence"
            )
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            mission = self._mission(mission_id)
            participant = self._connection.execute(
                "SELECT recipient FROM capture_contributors WHERE mission_id = ? AND tenant_id = ?",
                (mission_id, tenant_id),
            ).fetchone()
            if participant is None:
                raise CaptureIneligible("CONTRIBUTOR_NOT_AUTHORIZED")
            conflict = self._connection.execute(
                """SELECT 1 FROM verified_capture_rewards
                   WHERE (manifest_sha256 = ? OR (tenant_id = ? AND session_id = ?))
                     AND NOT (campaign_id = ? AND session_id = ?)
                   LIMIT 1""",
                (
                    manifest_sha256,
                    tenant_id,
                    session_id,
                    mission.campaign_id,
                    session_id,
                ),
            ).fetchone()
            if conflict is not None:
                raise CaptureIneligible("CAPTURE_ALREADY_COMMITTED")
            previous = self._connection.execute(
                """SELECT reward_quote_id, dataset_sha256, manifest_sha256, mission_id, tenant_id,
                          json_extract(evidence_json, '$.fixture_coverage_sha256')
                   FROM verified_capture_rewards WHERE campaign_id = ? AND session_id = ?""",
                (mission.campaign_id, session_id),
            ).fetchone()
            if previous is not None:
                if tuple(previous)[1:] != (
                    dataset_sha256,
                    manifest_sha256,
                    mission_id,
                    tenant_id,
                    fixture_coverage_sha256,
                ):
                    raise CaptureIneligible("CONFLICTING_CAPTURE")
                return self._reward_quote(str(previous["reward_quote_id"]))
            if (
                mission.status != "OPEN"
                or not mission.valid_from_ns
                <= observed_at_ns
                <= now_ns
                < mission.valid_until_ns
            ):
                raise CaptureIneligible("MISSION_WINDOW_CLOSED")
            if not set(coverage).issubset(mission.target_h3_cells) or any(
                type(quality) is not int or not 0 <= quality <= BPS
                for quality in coverage.values()
            ):
                raise ValueError("invalid mission cell quality")
            minimum = max(MIN_GAIN_BPS, math.ceil(mission.minimum_quality * BPS))
            qualified: list[CellValue] = []
            held = False
            for cell, quality in sorted(coverage.items()):
                if quality < minimum:
                    continue
                prior = self._connection.execute(
                    """SELECT c.observed_at_ns, c.quality_bps, a.status
                       FROM verified_reward_cells AS c
                       JOIN verified_capture_rewards AS v USING (reward_quote_id)
                       LEFT JOIN settlement_attempts AS a USING (reward_quote_id)
                       WHERE c.campaign_id = ? AND c.h3_cell = ?
                         AND (a.status IN ('SUBMITTED', 'CONFIRMED', 'FINALIZED')
                              OR (a.status IS NULL AND v.expires_at_ns > ?))
                       ORDER BY c.observed_at_ns DESC, c.reward_quote_id LIMIT 1""",
                    (mission.campaign_id, cell, now_ns),
                ).fetchone()
                value = CellValue(
                    cell,
                    observed_at_ns,
                    quality,
                    None if prior is None else int(prior["observed_at_ns"]),
                    0 if prior is None else int(prior["quality_bps"]),
                )
                if value.gain_bps < MIN_GAIN_BPS:
                    continue
                if prior is not None and prior["status"] != "FINALIZED":
                    held = True
                    continue
                qualified.append(value)
            if not qualified:
                if held:
                    raise CaptureIneligible("CELL_RESERVED")
                if not any(quality >= minimum for quality in coverage.values()):
                    raise CaptureIneligible("LOW_QUALITY")
                raise CaptureIneligible("REDUNDANT_COVERAGE")
            cells = tuple(qualified)
            amount = price_atomic(
                mission.max_bounty_atomic, len(mission.target_h3_cells), cells
            )
            if (
                amount <= 0
                or amount
                > self.campaign_snapshot(
                    mission.campaign_id, now_ns=now_ns
                ).available_atomic
            ):
                raise CaptureIneligible("BUDGET_EXHAUSTED")
            mission_committed = self._verified_mission_commitment(mission_id, now_ns)
            if amount + mission_committed > mission.budget_atomic:
                raise CaptureIneligible("BUDGET_EXHAUSTED")
            expires = min(mission.valid_until_ns, now_ns + QUOTE_LIFETIME_NS)
            contribution = deterministic_id(
                "qvet.contribution/1",
                {"session_id": session_id, "chunk_ids": list(chunk_ids)},
            )
            evidence: dict[str, JsonValue] = {
                "policy": POLICY,
                "campaign_id": mission.campaign_id,
                "mission_id": mission_id,
                "recipient": str(participant["recipient"]),
                "session_id": session_id,
                "capture_source": source,
                "dataset_sha256": dataset_sha256,
                "capture_manifest_sha256": manifest_sha256,
                "created_at_ns": str(now_ns),
                "expires_at_ns": str(expires),
                "amount_atomic": amount,
                "max_bounty_atomic": mission.max_bounty_atomic,
                "target_cell_count": len(mission.target_h3_cells),
                "cells": [cell.to_evidence() for cell in cells],
            }
            if fixture_coverage_sha256 is not None:
                evidence["fixture_coverage_sha256"] = fixture_coverage_sha256
            quote_id = deterministic_id("qvet.capture_reward_quote/1", evidence)
            quote = RewardQuoteV1(
                reward_quote_id=quote_id,
                contribution_id=contribution,
                mission_id=mission_id,
                session_id=session_id,
                chunk_ids=chunk_ids,
                currency="USDC",
                coverage_score=len(cells) / len(mission.target_h3_cells),
                quality_score=sum(cell.quality_bps for cell in cells)
                / (BPS * len(cells)),
                freshness_multiplier=1.0,
                amount_atomic=amount,
                pricing_version=POLICY,
                created_at_ns=now_ns,
                expires_at_ns=expires,
            )
            self._connection.execute(
                "INSERT INTO contributions VALUES (?, ?, ?, ?, 'QUOTED')",
                (mission_id, contribution, session_id, canonical_json(list(chunk_ids))),
            )
            self._connection.execute(
                "INSERT INTO reward_quotes VALUES (?, ?, ?, ?, 'APPROVED')",
                (quote_id, mission_id, contribution, quote.to_json()),
            )
            self._connection.execute(
                "INSERT INTO verified_capture_rewards VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    quote_id,
                    mission.campaign_id,
                    mission_id,
                    tenant_id,
                    session_id,
                    dataset_sha256,
                    manifest_sha256,
                    expires,
                    amount,
                    canonical_json(evidence),
                ),
            )
            self._connection.executemany(
                "INSERT INTO verified_reward_cells VALUES (?, ?, ?, ?, ?)",
                (
                    (
                        quote_id,
                        mission.campaign_id,
                        c.h3_cell,
                        c.observed_at_ns,
                        c.quality_bps,
                    )
                    for c in cells
                ),
            )
            return quote

    def register_reward_quote(
        self,
        quote: RewardQuoteV1,
        *,
        dataset_sha256: str | None = None,
        covered_cells: tuple[str, ...] = (),
    ) -> RewardQuoteV1:
        if quote.pricing_version == POLICY:
            raise ValueError(
                "capture-value quotes must originate from a verified capture decision"
            )
        if (dataset_sha256 is None) != (not covered_cells):
            raise ValueError(
                "capture reward evidence requires a digest and covered cells"
            )
        payload = quote.to_json()
        chunk_ids_json = canonical_json(list(quote.chunk_ids))
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            mission = self._mission(quote.mission_id)
            if quote.amount_atomic > mission.max_bounty_atomic:
                raise ValueError("reward quote exceeds the mission bounty cap")
            if (
                not mission.valid_from_ns
                <= quote.created_at_ns
                < mission.valid_until_ns
            ):
                raise ValueError("reward quote time is outside the mission window")
            if quote.expires_at_ns > mission.valid_until_ns:
                raise ValueError("reward quote expiration exceeds the mission window")
            existing = self._connection.execute(
                "SELECT payload_json FROM reward_quotes WHERE reward_quote_id = ?",
                (quote.reward_quote_id,),
            ).fetchone()
            if existing is not None:
                if str(existing["payload_json"]) != payload:
                    raise ValueError(
                        "reward quote ID already exists with different terms"
                    )
                if dataset_sha256 is not None:
                    evidence = self._connection.execute(
                        """SELECT h3_cell, dataset_sha256 FROM capture_reward_coverage
                           WHERE reward_quote_id = ? ORDER BY h3_cell""",
                        (quote.reward_quote_id,),
                    ).fetchall()
                    if [tuple(row) for row in evidence] != [
                        (cell, dataset_sha256) for cell in sorted(covered_cells)
                    ]:
                        raise ValueError(
                            "reward quote already exists with different capture evidence"
                        )
                self._connection.commit()
                return quote
            if (
                self._connection.execute(
                    """SELECT 1 FROM capture_contributors AS c JOIN missions AS m USING (mission_id)
                   WHERE m.campaign_id = ? LIMIT 1""",
                    (mission.campaign_id,),
                ).fetchone()
                is not None
            ):
                raise CaptureIneligible("VERIFIED_CAPTURE_REQUIRED")
            if dataset_sha256 is not None:
                if len(covered_cells) != len(set(covered_cells)) or not set(
                    covered_cells
                ).issubset(mission.target_h3_cells):
                    raise ValueError(
                        "capture reward cells must be unique mission targets"
                    )
                conflict = self._connection.execute(
                    """SELECT 1 FROM capture_reward_coverage
                       WHERE mission_id = ? AND (session_id = ? OR h3_cell IN (
                           SELECT value FROM json_each(?)
                       )) LIMIT 1""",
                    (
                        mission.mission_id,
                        quote.session_id,
                        canonical_json(list(covered_cells)),
                    ),
                ).fetchone()
                if conflict is not None:
                    raise ValueError("mission coverage was already quoted")
            contribution = self._connection.execute(
                """
                SELECT session_id, chunk_ids_json FROM contributions
                WHERE mission_id = ? AND contribution_id = ?
                """,
                (quote.mission_id, quote.contribution_id),
            ).fetchone()
            if contribution is None:
                self._connection.execute(
                    """
                    INSERT INTO contributions (
                        mission_id, contribution_id, session_id, chunk_ids_json, status
                    ) VALUES (?, ?, ?, ?, 'QUOTED')
                    """,
                    (
                        quote.mission_id,
                        quote.contribution_id,
                        quote.session_id,
                        chunk_ids_json,
                    ),
                )
            elif (
                str(contribution["session_id"]) != quote.session_id
                or str(contribution["chunk_ids_json"]) != chunk_ids_json
            ):
                raise ValueError(
                    "contribution ID already exists with different lineage"
                )
            self._connection.execute(
                """
                INSERT INTO reward_quotes (
                    reward_quote_id, mission_id, contribution_id, payload_json, status
                ) VALUES (?, ?, ?, ?, 'APPROVED')
                """,
                (
                    quote.reward_quote_id,
                    quote.mission_id,
                    quote.contribution_id,
                    payload,
                ),
            )
            if dataset_sha256 is not None:
                self._connection.executemany(
                    """INSERT INTO capture_reward_coverage (
                           mission_id, h3_cell, session_id, reward_quote_id, dataset_sha256
                       ) VALUES (?, ?, ?, ?, ?)""",
                    (
                        (
                            mission.mission_id,
                            cell,
                            quote.session_id,
                            quote.reward_quote_id,
                            dataset_sha256,
                        )
                        for cell in covered_cells
                    ),
                )
            self._connection.commit()
        except BaseException:
            self._connection.rollback()
            raise
        return quote

    def settle_mock(
        self,
        *,
        reward_quote_id: str,
        keypair_path: str,
        rpc_url: str,
        settled_at_ns: int,
    ) -> SettlementResult:
        require_identifier(reward_quote_id, "reward_quote_id")
        require_non_negative(settled_at_ns, "settled_at_ns")
        if not keypair_path.strip():
            raise ValueError("keypair path must not be empty")
        if not rpc_url.startswith("mock://"):
            raise ValueError("mock settlement requires a mock:// RPC URL")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self._connection.execute(
                "SELECT receipt_json FROM settlements WHERE reward_quote_id = ?",
                (reward_quote_id,),
            ).fetchone()
            if existing is not None:
                receipt = SettlementReceiptV1.from_dict(
                    _json_object(str(existing["receipt_json"]), "settlement receipt")
                )
                self._connection.commit()
                return SettlementResult(receipt=receipt, replayed=True)

            quote_row = self._connection.execute(
                "SELECT payload_json FROM reward_quotes WHERE reward_quote_id = ?",
                (reward_quote_id,),
            ).fetchone()
            if quote_row is None:
                raise ValueError("reward quote does not exist")
            quote = RewardQuoteV1.from_dict(
                _json_object(str(quote_row["payload_json"]), "reward quote")
            )
            if quote.pricing_version == POLICY:
                raise ValueError(
                    "verified capture rewards require validator settlement"
                )
            if settled_at_ns > quote.expires_at_ns:
                raise ValueError("reward quote has expired")
            mission = self._mission(quote.mission_id)
            if mission.status != "OPEN":
                raise ValueError("mission is not open for settlement")
            campaign = self._campaign_row(mission.campaign_id)
            if settled_at_ns > int(campaign["expires_at_ns"]):
                raise ValueError("campaign has expired")
            remaining = int(campaign["budget_atomic"]) - int(campaign["settled_atomic"])
            if quote.amount_atomic > remaining:
                raise ValueError("reward exceeds the remaining campaign budget")

            receipt = create_mock_settlement_receipt(
                quote=quote,
                campaign_id=mission.campaign_id,
                keypair_path=keypair_path,
                rpc_url=rpc_url,
                settled_at_ns=settled_at_ns,
            )
            self._connection.execute(
                """
                INSERT INTO settlements (
                    settlement_id, reward_quote_id, idempotency_key, receipt_json
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    receipt.settlement_id,
                    quote.reward_quote_id,
                    receipt.idempotency_key,
                    receipt.to_json(),
                ),
            )
            self._connection.execute(
                """
                INSERT INTO settlement_attempts (
                    settlement_id, reward_quote_id, idempotency_key, network,
                    claim_address, recipient, mint, status, transaction_signature,
                    submitted_at_ns, confirmed_at_ns, confirmation_slot,
                    finalized_at_ns, receipt_json
                ) VALUES (?, ?, ?, ?, NULL, ?, ?, 'FINALIZED', ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.settlement_id,
                    quote.reward_quote_id,
                    receipt.idempotency_key,
                    receipt.network,
                    receipt.recipient,
                    receipt.mint,
                    receipt.transaction_signature,
                    receipt.submitted_at_ns,
                    receipt.confirmed_at_ns,
                    receipt.slot,
                    receipt.confirmed_at_ns,
                    receipt.to_json(),
                ),
            )
            self._connection.execute(
                """
                UPDATE campaigns SET settled_atomic = settled_atomic + ?
                WHERE campaign_id = ?
                """,
                (quote.amount_atomic, mission.campaign_id),
            )
            self._connection.execute(
                "UPDATE reward_quotes SET status = 'SETTLED' WHERE reward_quote_id = ?",
                (quote.reward_quote_id,),
            )
            self._connection.execute(
                """
                UPDATE contributions SET status = 'SETTLED'
                WHERE mission_id = ? AND contribution_id = ?
                """,
                (quote.mission_id, quote.contribution_id),
            )
            self._connection.commit()
            return SettlementResult(receipt=receipt, replayed=False)
        except BaseException:
            self._connection.rollback()
            raise

    def begin_settlement(
        self,
        *,
        reward_quote_id: str,
        settlement_id: str,
        idempotency_key: str,
        network: str,
        program_address: str,
        marketplace_config_address: str,
        campaign_address: str,
        campaign_vault_address: str,
        claim_address: str,
        recipient: str,
        contributor_token_account: str,
        treasury_token_account: str,
        mint: str,
        submitted_at_ns: int,
        device_admission: DeviceAdmission | None = None,
    ) -> SettlementAttemptResult:
        for value, name in (
            (reward_quote_id, "reward_quote_id"),
            (settlement_id, "settlement_id"),
            (idempotency_key, "idempotency_key"),
            (network, "network"),
            (program_address, "program_address"),
            (marketplace_config_address, "marketplace_config_address"),
            (campaign_address, "campaign_address"),
            (campaign_vault_address, "campaign_vault_address"),
            (claim_address, "claim_address"),
            (recipient, "recipient"),
            (contributor_token_account, "contributor_token_account"),
            (treasury_token_account, "treasury_token_account"),
            (mint, "mint"),
        ):
            require_identifier(value, name)
        require_non_negative(submitted_at_ns, "submitted_at_ns")

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            existing = self._connection.execute(
                "SELECT * FROM settlement_attempts WHERE reward_quote_id = ?",
                (reward_quote_id,),
            ).fetchone()
            if existing is not None:
                attempt = _settlement_attempt(existing)
                expected = (
                    settlement_id,
                    idempotency_key,
                    network,
                    program_address,
                    marketplace_config_address,
                    campaign_address,
                    campaign_vault_address,
                    claim_address,
                    recipient,
                    contributor_token_account,
                    treasury_token_account,
                    mint,
                    submitted_at_ns,
                    device_admission,
                )
                actual = (
                    attempt.settlement_id,
                    attempt.idempotency_key,
                    attempt.network,
                    attempt.program_address,
                    attempt.marketplace_config_address,
                    attempt.campaign_address,
                    attempt.campaign_vault_address,
                    attempt.claim_address,
                    attempt.recipient,
                    attempt.contributor_token_account,
                    attempt.treasury_token_account,
                    attempt.mint,
                    attempt.submitted_at_ns,
                    attempt.device_admission,
                )
                if actual != expected:
                    raise ValueError(
                        "reward quote already has a different settlement attempt"
                    )
                self._connection.commit()
                return SettlementAttemptResult(attempt=attempt, replayed=True)

            quote = self._reward_quote(reward_quote_id)
            evidence = self.verified_capture_evidence(reward_quote_id)
            if evidence is not None:
                if time.time_ns() >= quote.expires_at_ns:
                    raise ValueError("verified capture quote is no longer reservable")
                if evidence["recipient"] != recipient:
                    raise ValueError(
                        "settlement recipient does not match the verified capture grant"
                    )
                if evidence["capture_source"] == "fixture" and network != "localnet":
                    raise ValueError(
                        "fixture rewards require the isolated local validator"
                    )
            elif quote.pricing_version == POLICY:
                raise ValueError(
                    "verified capture quote is missing its immutable decision"
                )
            elif (
                network != "localnet"
                and self._connection.execute(
                    "SELECT 1 FROM capture_reward_coverage WHERE reward_quote_id = ? LIMIT 1",
                    (reward_quote_id,),
                ).fetchone()
                is not None
            ):
                raise ValueError(
                    "unsigned capture quotes require the isolated local validator"
                )
            mission, campaign = self._validate_settlement_eligibility(
                quote=quote,
                event_time_ns=submitted_at_ns,
            )
            if device_admission is not None:
                a = device_admission
                grant = self._connection.execute(
                    "SELECT tenant_id FROM verified_capture_rewards WHERE reward_quote_id = ?",
                    (reward_quote_id,),
                ).fetchone()
                if (
                    evidence is None
                    or grant is None
                    or a.tenant != grant["tenant_id"]
                    or a.marketplace_program != program_address
                    or a.campaign != campaign_address
                    or a.campaign_id != mission.campaign_id
                    or a.claim != claim_address
                    or a.quote_id != reward_quote_id
                    or a.mission_id != quote.mission_id
                    or a.recipient != recipient
                    or a.device_key == recipient
                    or a.mint != mint
                    or a.amount_atomic != quote.amount_atomic
                    or a.expires_at_unix != quote.expires_at_ns // 1_000_000_000
                    or a.manifest_sha256 != evidence["capture_manifest_sha256"]
                    or a.dataset_sha256 != evidence["dataset_sha256"]
                ):
                    raise ValueError(
                        "device admission does not bind the verified reward intent"
                    )
            pending_atomic = self._pending_settlement_budget(mission.campaign_id)
            available_atomic = (
                int(campaign["budget_atomic"])
                - int(campaign["settled_atomic"])
                - pending_atomic
            )
            if quote.amount_atomic > available_atomic:
                raise ValueError("reward exceeds the available campaign budget")

            self._connection.execute(
                """
                INSERT INTO settlement_attempts (
                    settlement_id, reward_quote_id, idempotency_key, network,
                    program_address, marketplace_config_address,
                    campaign_address, campaign_vault_address, claim_address,
                    recipient, contributor_token_account, treasury_token_account,
                    mint, status, submitted_at_ns, device_admission_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SUBMITTED', ?, ?)
                """,
                (
                    settlement_id,
                    reward_quote_id,
                    idempotency_key,
                    network,
                    program_address,
                    marketplace_config_address,
                    campaign_address,
                    campaign_vault_address,
                    claim_address,
                    recipient,
                    contributor_token_account,
                    treasury_token_account,
                    mint,
                    submitted_at_ns,
                    device_admission.canonical()
                    if device_admission is not None
                    else None,
                ),
            )
            attempt = self._settlement_attempt(idempotency_key)
            self._connection.commit()
            return SettlementAttemptResult(attempt=attempt, replayed=False)
        except BaseException:
            self._connection.rollback()
            raise

    def record_settlement_submission(
        self, *, idempotency_key: str, transaction_signature: str
    ) -> SettlementAttempt:
        require_identifier(idempotency_key, "idempotency_key")
        require_identifier(transaction_signature, "transaction_signature")
        with self._connection:
            attempt = self._settlement_attempt(idempotency_key)
            if attempt.status not in (*_PENDING_SETTLEMENT_STATUSES, "FINALIZED"):
                raise ValueError("failed settlement cannot receive a signature")
            if (
                attempt.transaction_signature is not None
                and attempt.transaction_signature != transaction_signature
            ):
                raise ValueError("settlement already has a different signature")
            if attempt.transaction_signature is None:
                self._connection.execute(
                    """
                    UPDATE settlement_attempts SET transaction_signature = ?
                    WHERE idempotency_key = ?
                    """,
                    (transaction_signature, idempotency_key),
                )
        return self._settlement_attempt(idempotency_key)

    def confirm_settlement(
        self,
        *,
        idempotency_key: str,
        transaction_signature: str,
        confirmation_slot: int,
        confirmed_at_ns: int,
    ) -> SettlementAttempt:
        require_identifier(idempotency_key, "idempotency_key")
        require_identifier(transaction_signature, "transaction_signature")
        require_non_negative(confirmation_slot, "confirmation_slot")
        require_non_negative(confirmed_at_ns, "confirmed_at_ns")
        with self._connection:
            attempt = self._settlement_attempt(idempotency_key)
            if attempt.status == "FAILED":
                raise ValueError("failed settlement cannot be confirmed")
            if attempt.transaction_signature not in (None, transaction_signature):
                raise ValueError("settlement signature does not match submission")
            if confirmed_at_ns < attempt.submitted_at_ns:
                raise ValueError("settlement confirmation cannot precede submission")
            if attempt.status in ("CONFIRMED", "FINALIZED"):
                if (
                    attempt.transaction_signature != transaction_signature
                    or attempt.confirmation_slot != confirmation_slot
                    or attempt.confirmed_at_ns != confirmed_at_ns
                ):
                    raise ValueError(
                        "settlement already has different confirmation data"
                    )
                return attempt
            self._connection.execute(
                """
                UPDATE settlement_attempts
                SET status = 'CONFIRMED', transaction_signature = ?,
                    confirmation_slot = ?, confirmed_at_ns = ?
                WHERE idempotency_key = ? AND status = 'SUBMITTED'
                """,
                (
                    transaction_signature,
                    confirmation_slot,
                    confirmed_at_ns,
                    idempotency_key,
                ),
            )
        return self._settlement_attempt(idempotency_key)

    def finalize_settlement(
        self,
        *,
        receipt: SettlementReceiptV1,
        finalized_at_ns: int,
        chain_block_time_seconds: int | None = None,
    ) -> SettlementAttempt:
        require_non_negative(finalized_at_ns, "finalized_at_ns")
        if chain_block_time_seconds is not None:
            require_non_negative(chain_block_time_seconds, "chain_block_time_seconds")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            attempt = self._settlement_attempt(receipt.idempotency_key)
            if attempt.status == "FINALIZED":
                existing = self._connection.execute(
                    "SELECT receipt_json FROM settlements WHERE idempotency_key = ?",
                    (receipt.idempotency_key,),
                ).fetchone()
                if (
                    existing is None
                    or str(existing["receipt_json"]) != receipt.to_json()
                ):
                    raise ValueError("finalized settlement receipt does not match")
                self._connection.commit()
                return attempt
            if attempt.status != "CONFIRMED":
                raise ValueError("settlement must be confirmed before finalization")
            if (
                attempt.settlement_id != receipt.settlement_id
                or attempt.network != receipt.network
                or attempt.recipient != receipt.recipient
                or attempt.mint != receipt.mint
                or attempt.transaction_signature != receipt.transaction_signature
                or attempt.confirmation_slot != receipt.slot
                or attempt.confirmed_at_ns != receipt.confirmed_at_ns
            ):
                raise ValueError("settlement receipt does not match confirmed state")
            if (
                attempt.confirmed_at_ns is None
                or finalized_at_ns < attempt.confirmed_at_ns
            ):
                raise ValueError("settlement finalization cannot precede confirmation")

            quote = self._reward_quote(attempt.reward_quote_id)
            mission = self._mission(quote.mission_id)
            if (
                receipt.contribution_id != quote.contribution_id
                or receipt.mission_id != quote.mission_id
                or receipt.campaign_id != mission.campaign_id
                or receipt.amount_atomic != quote.amount_atomic
            ):
                raise ValueError("settlement receipt does not match reward lineage")

            self._connection.execute(
                """
                INSERT INTO settlements (
                    settlement_id, reward_quote_id, idempotency_key, receipt_json
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    receipt.settlement_id,
                    quote.reward_quote_id,
                    receipt.idempotency_key,
                    receipt.to_json(),
                ),
            )
            updated = self._connection.execute(
                """
                UPDATE campaigns SET settled_atomic = settled_atomic + ?
                WHERE campaign_id = ?
                  AND settled_atomic + ? <= budget_atomic
                """,
                (quote.amount_atomic, mission.campaign_id, quote.amount_atomic),
            )
            if updated.rowcount != 1:
                raise ValueError("finalized reward exceeds campaign budget")
            self._connection.execute(
                """
                UPDATE settlement_attempts
                SET status = 'FINALIZED', finalized_at_ns = ?, receipt_json = ?,
                    lease_owner = NULL, lease_expires_at_ns = NULL,
                    next_reconcile_at_ns = NULL, last_reconcile_error = NULL
                WHERE idempotency_key = ? AND status = 'CONFIRMED'
                """,
                (finalized_at_ns, receipt.to_json(), receipt.idempotency_key),
            )
            self._connection.execute(
                "UPDATE reward_quotes SET status = 'SETTLED' WHERE reward_quote_id = ?",
                (quote.reward_quote_id,),
            )
            self._connection.execute(
                """
                UPDATE contributions SET status = 'SETTLED'
                WHERE mission_id = ? AND contribution_id = ?
                """,
                (quote.mission_id, quote.contribution_id),
            )
            self._append_settlement_event(
                idempotency_key=receipt.idempotency_key,
                event_type="RECONCILIATION_FINALIZED",
                occurred_at_ns=finalized_at_ns,
                details={"chain_block_time_seconds": chain_block_time_seconds},
            )
            finalized = self._settlement_attempt(receipt.idempotency_key)
            self._connection.commit()
            return finalized
        except BaseException:
            self._connection.rollback()
            raise

    def fail_settlement(
        self,
        *,
        idempotency_key: str,
        failure_code: str,
        failed_at_ns: int,
        failure_details: dict[str, JsonValue] | None = None,
    ) -> SettlementAttempt:
        require_identifier(idempotency_key, "idempotency_key")
        require_identifier(failure_code, "failure_code")
        require_non_negative(failed_at_ns, "failed_at_ns")
        with self._connection:
            attempt = self._settlement_attempt(idempotency_key)
            if attempt.status == "FINALIZED":
                raise ValueError("finalized settlement cannot fail")
            if attempt.status == "CONFIRMED":
                raise ValueError("confirmed settlement cannot fail")
            if failed_at_ns < attempt.submitted_at_ns:
                raise ValueError("settlement failure cannot precede submission")
            if attempt.status == "FAILED":
                if (
                    attempt.failure_code != failure_code
                    or attempt.failed_at_ns != failed_at_ns
                ):
                    raise ValueError("settlement already has different failure data")
                return attempt
            self._connection.execute(
                """
                UPDATE settlement_attempts
                SET status = 'FAILED', failure_code = ?, failed_at_ns = ?,
                    lease_owner = NULL, lease_expires_at_ns = NULL,
                    next_reconcile_at_ns = NULL
                WHERE idempotency_key = ?
                """,
                (failure_code, failed_at_ns, idempotency_key),
            )
            self._append_settlement_event(
                idempotency_key=idempotency_key,
                event_type="RECONCILIATION_FAILED",
                occurred_at_ns=failed_at_ns,
                details={
                    "failure_code": failure_code,
                    **(failure_details or {}),
                },
            )
        return self._settlement_attempt(idempotency_key)

    def pending_settlements(self) -> tuple[SettlementAttempt, ...]:
        return tuple(
            _settlement_attempt(row)
            for row in self._connection.execute(
                """
                SELECT * FROM settlement_attempts
                WHERE status IN ('SUBMITTED', 'CONFIRMED')
                ORDER BY submitted_at_ns, idempotency_key
                """
            )
        )

    def lease_pending_settlements(
        self,
        *,
        worker_id: str,
        now_ns: int,
        lease_duration_ns: int,
        limit: int,
    ) -> tuple[SettlementAttempt, ...]:
        require_identifier(worker_id, "worker_id")
        require_non_negative(now_ns, "now_ns")
        if lease_duration_ns <= 0:
            raise ValueError("lease_duration_ns must be positive")
        if limit <= 0:
            raise ValueError("limit must be positive")
        lease_expires_at_ns = now_ns + lease_duration_ns
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            rows = tuple(
                self._connection.execute(
                    """
                    SELECT idempotency_key FROM settlement_attempts
                    WHERE status IN ('SUBMITTED', 'CONFIRMED')
                      AND transaction_signature IS NOT NULL
                      AND (
                        next_reconcile_at_ns IS NULL
                        OR next_reconcile_at_ns <= ?
                      )
                      AND (
                        lease_owner IS NULL
                        OR lease_expires_at_ns IS NULL
                        OR lease_expires_at_ns <= ?
                      )
                    ORDER BY submitted_at_ns, idempotency_key
                    LIMIT ?
                    """,
                    (now_ns, now_ns, limit),
                )
            )
            leased: list[SettlementAttempt] = []
            for row in rows:
                idempotency_key = str(row["idempotency_key"])
                updated = self._connection.execute(
                    """
                    UPDATE settlement_attempts
                    SET lease_owner = ?, lease_expires_at_ns = ?
                    WHERE idempotency_key = ?
                      AND status IN ('SUBMITTED', 'CONFIRMED')
                      AND (
                        lease_owner IS NULL
                        OR lease_expires_at_ns IS NULL
                        OR lease_expires_at_ns <= ?
                      )
                    """,
                    (
                        worker_id,
                        lease_expires_at_ns,
                        idempotency_key,
                        now_ns,
                    ),
                )
                if updated.rowcount == 1:
                    leased.append(self._settlement_attempt(idempotency_key))
            self._connection.commit()
            return tuple(leased)
        except BaseException:
            self._connection.rollback()
            raise

    def record_reconciliation_retry(
        self,
        *,
        idempotency_key: str,
        worker_id: str,
        reconciled_at_ns: int,
        next_reconcile_at_ns: int,
        error_code: str | None,
    ) -> SettlementAttempt:
        require_identifier(idempotency_key, "idempotency_key")
        require_identifier(worker_id, "worker_id")
        require_non_negative(reconciled_at_ns, "reconciled_at_ns")
        require_non_negative(next_reconcile_at_ns, "next_reconcile_at_ns")
        if next_reconcile_at_ns <= reconciled_at_ns:
            raise ValueError("next reconciliation must follow the current attempt")
        if error_code is not None:
            require_identifier(error_code, "error_code")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            attempt = self._settlement_attempt(idempotency_key)
            if attempt.status not in _PENDING_SETTLEMENT_STATUSES:
                raise ValueError("only pending settlements can schedule reconciliation")
            if attempt.lease_owner != worker_id:
                raise ValueError(
                    "settlement reconciliation lease is not owned by worker"
                )
            self._connection.execute(
                """
                UPDATE settlement_attempts
                SET reconcile_attempts = reconcile_attempts + 1,
                    next_reconcile_at_ns = ?, last_reconciled_at_ns = ?,
                    last_reconcile_error = ?, lease_owner = NULL,
                    lease_expires_at_ns = NULL
                WHERE idempotency_key = ? AND lease_owner = ?
                """,
                (
                    next_reconcile_at_ns,
                    reconciled_at_ns,
                    error_code,
                    idempotency_key,
                    worker_id,
                ),
            )
            self._append_settlement_event(
                idempotency_key=idempotency_key,
                event_type="RECONCILIATION_RETRY_SCHEDULED",
                occurred_at_ns=reconciled_at_ns,
                details={
                    "error_code": error_code,
                    "next_reconcile_at_ns": next_reconcile_at_ns,
                },
            )
            updated = self._settlement_attempt(idempotency_key)
            self._connection.commit()
            return updated
        except BaseException:
            self._connection.rollback()
            raise

    def settlement_lineage(
        self, idempotency_key: str
    ) -> tuple[RewardQuoteV1, MappingMissionV1]:
        require_identifier(idempotency_key, "idempotency_key")
        attempt = self._settlement_attempt(idempotency_key)
        quote = self._reward_quote(attempt.reward_quote_id)
        return quote, self._mission(quote.mission_id)

    def settlement_events(self, idempotency_key: str) -> tuple[SettlementEvent, ...]:
        require_identifier(idempotency_key, "idempotency_key")
        return tuple(
            SettlementEvent(
                event_id=int(row["event_id"]),
                idempotency_key=str(row["idempotency_key"]),
                event_type=str(row["event_type"]),
                occurred_at_ns=int(row["occurred_at_ns"]),
                details=_json_value_object(str(row["detail_json"]), "settlement event"),
            )
            for row in self._connection.execute(
                """
                SELECT * FROM settlement_events
                WHERE idempotency_key = ? ORDER BY event_id
                """,
                (idempotency_key,),
            )
        )

    def _append_settlement_event(
        self,
        *,
        idempotency_key: str,
        event_type: str,
        occurred_at_ns: int,
        details: dict[str, JsonValue],
    ) -> None:
        self._connection.execute(
            """
            INSERT INTO settlement_events (
                idempotency_key, event_type, occurred_at_ns, detail_json
            ) VALUES (?, ?, ?, ?)
            """,
            (
                idempotency_key,
                event_type,
                occurred_at_ns,
                canonical_json(details),
            ),
        )

    def campaign_snapshot(
        self, campaign_id: str, *, now_ns: int | None = None
    ) -> CampaignSnapshot:
        campaign = self._campaign_row(campaign_id)
        now_ns = time.time_ns() if now_ns is None else now_ns
        holds = self._connection.execute(
            """SELECT COALESCE(SUM(v.amount_atomic), 0)
               FROM verified_capture_rewards AS v LEFT JOIN settlement_attempts AS a USING (reward_quote_id)
               WHERE v.campaign_id = ? AND v.expires_at_ns > ? AND a.status IS NULL""",
            (campaign_id, now_ns),
        ).fetchone()
        return CampaignSnapshot(
            campaign_id=str(campaign["campaign_id"]),
            budget_atomic=int(campaign["budget_atomic"]),
            max_bounty_atomic=int(campaign["max_bounty_atomic"]),
            allocated_atomic=self._allocated_budget(campaign_id),
            settled_atomic=int(campaign["settled_atomic"]),
            reserved_atomic=self._pending_settlement_budget(campaign_id)
            + int(holds[0]),
            created_at_ns=int(campaign["created_at_ns"]),
            expires_at_ns=int(campaign["expires_at_ns"]),
        )

    def snapshot(self, campaign_id: str) -> WorkflowSnapshot:
        missions = tuple(
            MappingMissionV1.from_dict(
                _json_object(str(row["payload_json"]), "mapping mission")
            )
            for row in self._connection.execute(
                """
                SELECT payload_json FROM missions
                WHERE campaign_id = ? ORDER BY mission_id
                """,
                (campaign_id,),
            )
        )
        quotes = tuple(
            RewardQuoteV1.from_dict(
                _json_object(str(row["payload_json"]), "reward quote")
            )
            for row in self._connection.execute(
                """
                SELECT reward_quotes.payload_json
                FROM reward_quotes
                JOIN missions USING (mission_id)
                WHERE missions.campaign_id = ?
                ORDER BY reward_quote_id
                """,
                (campaign_id,),
            )
        )
        settlements = tuple(
            SettlementReceiptV1.from_dict(
                _json_object(str(row["receipt_json"]), "settlement receipt")
            )
            for row in self._connection.execute(
                """
                SELECT settlements.receipt_json
                FROM settlements
                JOIN reward_quotes USING (reward_quote_id)
                JOIN missions USING (mission_id)
                WHERE missions.campaign_id = ?
                ORDER BY settlement_id
                """,
                (campaign_id,),
            )
        )
        settlement_attempts = tuple(
            _settlement_attempt(row)
            for row in self._connection.execute(
                """
                SELECT settlement_attempts.*
                FROM settlement_attempts
                JOIN reward_quotes USING (reward_quote_id)
                JOIN missions USING (mission_id)
                WHERE missions.campaign_id = ?
                ORDER BY settlement_attempts.submitted_at_ns,
                         settlement_attempts.idempotency_key
                """,
                (campaign_id,),
            )
        )
        return WorkflowSnapshot(
            campaign=self.campaign_snapshot(campaign_id),
            missions=missions,
            reward_quotes=quotes,
            settlement_attempts=settlement_attempts,
            settlements=settlements,
        )

    def _initialize_schema(self) -> None:
        with self._connection:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS workflow_metadata (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    schema_version INTEGER NOT NULL
                );
                INSERT OR IGNORE INTO workflow_metadata (singleton, schema_version)
                VALUES (1, 3);

                CREATE TABLE IF NOT EXISTS campaigns (
                    campaign_id TEXT PRIMARY KEY,
                    budget_atomic INTEGER NOT NULL CHECK (budget_atomic > 0),
                    max_bounty_atomic INTEGER NOT NULL CHECK (max_bounty_atomic > 0),
                    created_at_ns INTEGER NOT NULL CHECK (created_at_ns >= 0),
                    expires_at_ns INTEGER NOT NULL CHECK (expires_at_ns > created_at_ns),
                    settled_atomic INTEGER NOT NULL DEFAULT 0 CHECK (settled_atomic >= 0),
                    CHECK (max_bounty_atomic <= budget_atomic),
                    CHECK (settled_atomic <= budget_atomic)
                );

                CREATE TABLE IF NOT EXISTS campaign_tenants (
                    campaign_id TEXT PRIMARY KEY REFERENCES campaigns(campaign_id),
                    tenant_id TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS missions (
                    mission_id TEXT PRIMARY KEY,
                    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS missions_campaign_idx
                    ON missions(campaign_id);

                CREATE TABLE IF NOT EXISTS contributions (
                    mission_id TEXT NOT NULL REFERENCES missions(mission_id),
                    contribution_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    chunk_ids_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('QUOTED', 'SETTLED')),
                    PRIMARY KEY (mission_id, contribution_id)
                );

                CREATE TABLE IF NOT EXISTS reward_quotes (
                    reward_quote_id TEXT PRIMARY KEY,
                    mission_id TEXT NOT NULL,
                    contribution_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('APPROVED', 'SETTLED')),
                    FOREIGN KEY (mission_id, contribution_id)
                        REFERENCES contributions(mission_id, contribution_id)
                );
                CREATE TABLE IF NOT EXISTS capture_reward_coverage (
                    mission_id TEXT NOT NULL REFERENCES missions(mission_id),
                    h3_cell TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    reward_quote_id TEXT NOT NULL REFERENCES reward_quotes(reward_quote_id),
                    dataset_sha256 TEXT NOT NULL,
                    PRIMARY KEY (mission_id, h3_cell)
                );
                CREATE INDEX IF NOT EXISTS capture_reward_coverage_quote_idx
                    ON capture_reward_coverage (reward_quote_id);
                CREATE TABLE IF NOT EXISTS capture_contributors (
                    mission_id TEXT NOT NULL REFERENCES missions(mission_id),
                    tenant_id TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    PRIMARY KEY (mission_id, tenant_id)
                );
                CREATE TABLE IF NOT EXISTS verified_capture_rewards (
                    reward_quote_id TEXT PRIMARY KEY REFERENCES reward_quotes(reward_quote_id),
                    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
                    mission_id TEXT NOT NULL REFERENCES missions(mission_id),
                    tenant_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    dataset_sha256 TEXT NOT NULL,
                    manifest_sha256 TEXT NOT NULL,
                    expires_at_ns INTEGER NOT NULL,
                    amount_atomic INTEGER NOT NULL CHECK (amount_atomic > 0),
                    evidence_json TEXT NOT NULL,
                    UNIQUE (campaign_id, session_id)
                );
                CREATE INDEX IF NOT EXISTS verified_capture_manifest_lookup
                    ON verified_capture_rewards (manifest_sha256);
                CREATE INDEX IF NOT EXISTS verified_capture_session_lookup
                    ON verified_capture_rewards (tenant_id, session_id);
                CREATE TABLE IF NOT EXISTS verified_reward_cells (
                    reward_quote_id TEXT NOT NULL REFERENCES verified_capture_rewards(reward_quote_id),
                    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
                    h3_cell TEXT NOT NULL,
                    observed_at_ns INTEGER NOT NULL,
                    quality_bps INTEGER NOT NULL CHECK (quality_bps BETWEEN 0 AND 10000),
                    PRIMARY KEY (reward_quote_id, h3_cell)
                );
                CREATE INDEX IF NOT EXISTS verified_cells_history
                    ON verified_reward_cells (campaign_id, h3_cell, observed_at_ns DESC);

                CREATE TABLE IF NOT EXISTS settlements (
                    settlement_id TEXT NOT NULL UNIQUE,
                    reward_quote_id TEXT NOT NULL UNIQUE
                        REFERENCES reward_quotes(reward_quote_id),
                    idempotency_key TEXT PRIMARY KEY,
                    receipt_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settlement_attempts (
                    settlement_id TEXT NOT NULL UNIQUE,
                    reward_quote_id TEXT NOT NULL UNIQUE
                        REFERENCES reward_quotes(reward_quote_id),
                    idempotency_key TEXT PRIMARY KEY,
                    network TEXT NOT NULL,
                    program_address TEXT,
                    marketplace_config_address TEXT,
                    campaign_address TEXT,
                    campaign_vault_address TEXT,
                    claim_address TEXT,
                    recipient TEXT NOT NULL,
                    contributor_token_account TEXT,
                    treasury_token_account TEXT,
                    mint TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('SUBMITTED', 'CONFIRMED', 'FINALIZED', 'FAILED')
                    ),
                    transaction_signature TEXT UNIQUE,
                    submitted_at_ns INTEGER NOT NULL CHECK (submitted_at_ns >= 0),
                    confirmed_at_ns INTEGER CHECK (confirmed_at_ns >= submitted_at_ns),
                    confirmation_slot INTEGER CHECK (confirmation_slot >= 0),
                    finalized_at_ns INTEGER CHECK (finalized_at_ns >= confirmed_at_ns),
                    failed_at_ns INTEGER CHECK (failed_at_ns >= submitted_at_ns),
                    failure_code TEXT,
                    reconcile_attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (reconcile_attempts >= 0),
                    next_reconcile_at_ns INTEGER CHECK (next_reconcile_at_ns >= 0),
                    last_reconciled_at_ns INTEGER CHECK (last_reconciled_at_ns >= 0),
                    last_reconcile_error TEXT,
                    lease_owner TEXT,
                    lease_expires_at_ns INTEGER CHECK (lease_expires_at_ns >= 0),
                    receipt_json TEXT
                );
                CREATE INDEX IF NOT EXISTS settlement_attempts_status_idx
                    ON settlement_attempts(status, submitted_at_ns);

                CREATE TABLE IF NOT EXISTS settlement_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key TEXT NOT NULL
                        REFERENCES settlement_attempts(idempotency_key),
                    event_type TEXT NOT NULL,
                    occurred_at_ns INTEGER NOT NULL CHECK (occurred_at_ns >= 0),
                    detail_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS settlement_events_attempt_idx
                    ON settlement_events(idempotency_key, event_id);
                """
            )
            version = self._connection.execute(
                "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
            ).fetchone()
            if version is not None and int(version["schema_version"]) == 1:
                self._migrate_v1_to_v2()
                version = self._connection.execute(
                    "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
                ).fetchone()
            if version is not None and int(version["schema_version"]) == 2:
                self._migrate_v2_to_v3()
                version = self._connection.execute(
                    "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
                ).fetchone()
            if version is not None and int(version["schema_version"]) == 3:
                if not self._connection.in_transaction:
                    self._connection.execute("BEGIN IMMEDIATE")
                    version = self._connection.execute(
                        "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
                    ).fetchone()
                if version is not None and int(version["schema_version"]) == 3:
                    self._connection.execute(
                        "ALTER TABLE settlement_attempts ADD COLUMN device_admission_json TEXT"
                    )
                    self._connection.execute(
                        "UPDATE workflow_metadata SET schema_version = 4 WHERE singleton = 1"
                    )
                version = self._connection.execute(
                    "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
                ).fetchone()
            if (
                version is None
                or int(version["schema_version"]) != WORKFLOW_SCHEMA_VERSION
            ):
                raise RuntimeError("unsupported autonomy workflow database version")

    def _migrate_v1_to_v2(self) -> None:
        self._connection.execute(
            """
            INSERT OR IGNORE INTO settlement_attempts (
                settlement_id, reward_quote_id, idempotency_key, network,
                recipient, mint, status, transaction_signature, submitted_at_ns,
                confirmed_at_ns, confirmation_slot, finalized_at_ns,
                receipt_json
            )
            SELECT settlement_id, reward_quote_id, idempotency_key,
                   json_extract(receipt_json, '$.network'),
                   json_extract(receipt_json, '$.recipient'),
                   json_extract(receipt_json, '$.mint'),
                   'FINALIZED',
                   json_extract(receipt_json, '$.transaction_signature'),
                   CAST(json_extract(receipt_json, '$.submitted_at_ns') AS INTEGER),
                   CAST(json_extract(receipt_json, '$.confirmed_at_ns') AS INTEGER),
                   CAST(json_extract(receipt_json, '$.slot') AS INTEGER),
                   CAST(json_extract(receipt_json, '$.confirmed_at_ns') AS INTEGER),
                   receipt_json
            FROM settlements
            """
        )
        self._connection.execute(
            "UPDATE workflow_metadata SET schema_version = 3 WHERE singleton = 1"
        )

    def _migrate_v2_to_v3(self) -> None:
        for definition in (
            "program_address TEXT",
            "marketplace_config_address TEXT",
            "campaign_address TEXT",
            "campaign_vault_address TEXT",
            "contributor_token_account TEXT",
            "treasury_token_account TEXT",
            "reconcile_attempts INTEGER NOT NULL DEFAULT 0 CHECK (reconcile_attempts >= 0)",
            "next_reconcile_at_ns INTEGER CHECK (next_reconcile_at_ns >= 0)",
            "last_reconciled_at_ns INTEGER CHECK (last_reconciled_at_ns >= 0)",
            "last_reconcile_error TEXT",
            "lease_owner TEXT",
            "lease_expires_at_ns INTEGER CHECK (lease_expires_at_ns >= 0)",
        ):
            self._connection.execute(
                f"ALTER TABLE settlement_attempts ADD COLUMN {definition}"
            )
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS settlement_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                idempotency_key TEXT NOT NULL
                    REFERENCES settlement_attempts(idempotency_key),
                event_type TEXT NOT NULL,
                occurred_at_ns INTEGER NOT NULL CHECK (occurred_at_ns >= 0),
                detail_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS settlement_events_attempt_idx
                ON settlement_events(idempotency_key, event_id);
            UPDATE workflow_metadata SET schema_version = 3 WHERE singleton = 1;
            """
        )

    def _campaign_row(self, campaign_id: str) -> sqlite3.Row:
        row: object = self._connection.execute(
            "SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,)
        ).fetchone()
        if row is None:
            raise ValueError("campaign does not exist")
        if not isinstance(row, sqlite3.Row):
            raise TypeError("workflow storage returned an invalid campaign row")
        return row

    def _mission(self, mission_id: str) -> MappingMissionV1:
        row = self._connection.execute(
            "SELECT payload_json FROM missions WHERE mission_id = ?", (mission_id,)
        ).fetchone()
        if row is None:
            raise ValueError("mission does not exist")
        return MappingMissionV1.from_dict(
            _json_object(str(row["payload_json"]), "mapping mission")
        )

    def _reward_quote(self, reward_quote_id: str) -> RewardQuoteV1:
        row = self._connection.execute(
            "SELECT payload_json FROM reward_quotes WHERE reward_quote_id = ?",
            (reward_quote_id,),
        ).fetchone()
        if row is None:
            raise ValueError("reward quote does not exist")
        return RewardQuoteV1.from_dict(
            _json_object(str(row["payload_json"]), "reward quote")
        )

    def _settlement_attempt(self, idempotency_key: str) -> SettlementAttempt:
        row = self._connection.execute(
            "SELECT * FROM settlement_attempts WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row is None:
            raise ValueError("settlement attempt does not exist")
        return _settlement_attempt(row)

    def _validate_settlement_eligibility(
        self, *, quote: RewardQuoteV1, event_time_ns: int
    ) -> tuple[MappingMissionV1, sqlite3.Row]:
        if event_time_ns > quote.expires_at_ns:
            raise ValueError("reward quote has expired")
        mission = self._mission(quote.mission_id)
        if mission.status != "OPEN":
            raise ValueError("mission is not open for settlement")
        campaign = self._campaign_row(mission.campaign_id)
        if event_time_ns > int(campaign["expires_at_ns"]):
            raise ValueError("campaign has expired")
        return mission, campaign

    def _pending_settlement_budget(self, campaign_id: str) -> int:
        row = self._connection.execute(
            """
            SELECT COALESCE(SUM(
                CAST(json_extract(reward_quotes.payload_json, '$.amount_atomic') AS INTEGER)
            ), 0) AS pending_atomic
            FROM settlement_attempts
            JOIN reward_quotes USING (reward_quote_id)
            JOIN missions USING (mission_id)
            WHERE missions.campaign_id = ?
              AND settlement_attempts.status IN ('SUBMITTED', 'CONFIRMED')
            """,
            (campaign_id,),
        ).fetchone()
        return 0 if row is None else int(row["pending_atomic"])

    def _allocated_budget(self, campaign_id: str) -> int:
        row = self._connection.execute(
            """
            SELECT COALESCE(SUM(
                CAST(json_extract(payload_json, '$.budget_atomic') AS INTEGER)
            ), 0) AS allocated_atomic
            FROM missions WHERE campaign_id = ?
            """,
            (campaign_id,),
        ).fetchone()
        if row is None:
            return 0
        return int(row["allocated_atomic"])


def mission_target_resolution(mission: MappingMissionV1) -> int:
    if not all(h3.is_valid_cell(cell) for cell in mission.target_h3_cells):
        raise ValueError("verified mission requires valid H3 cells")
    resolutions = {int(h3.get_resolution(cell)) for cell in mission.target_h3_cells}
    if len(resolutions) != 1:
        raise ValueError("verified mission requires one H3 resolution")
    return resolutions.pop()


def _json_value_object(payload: str, name: str) -> dict[str, JsonValue]:
    raw: object = json.loads(payload)
    normalized = normalize_json_value(raw)
    if not isinstance(normalized, dict):
        raise TypeError(f"{name} must contain a JSON object")
    return normalized


def _json_object(payload: str, name: str) -> dict[str, object]:
    return dict(_json_value_object(payload, name))


def _settlement_attempt(row: sqlite3.Row) -> SettlementAttempt:
    return SettlementAttempt(
        device_admission=(
            None
            if row["device_admission_json"] is None
            else DeviceAdmission.model_validate_json(row["device_admission_json"])
        ),
        settlement_id=str(row["settlement_id"]),
        reward_quote_id=str(row["reward_quote_id"]),
        idempotency_key=str(row["idempotency_key"]),
        network=str(row["network"]),
        program_address=(
            None if row["program_address"] is None else str(row["program_address"])
        ),
        marketplace_config_address=(
            None
            if row["marketplace_config_address"] is None
            else str(row["marketplace_config_address"])
        ),
        campaign_address=(
            None if row["campaign_address"] is None else str(row["campaign_address"])
        ),
        campaign_vault_address=(
            None
            if row["campaign_vault_address"] is None
            else str(row["campaign_vault_address"])
        ),
        claim_address=(
            None if row["claim_address"] is None else str(row["claim_address"])
        ),
        recipient=str(row["recipient"]),
        contributor_token_account=(
            None
            if row["contributor_token_account"] is None
            else str(row["contributor_token_account"])
        ),
        treasury_token_account=(
            None
            if row["treasury_token_account"] is None
            else str(row["treasury_token_account"])
        ),
        mint=str(row["mint"]),
        status=str(row["status"]),
        submitted_at_ns=int(row["submitted_at_ns"]),
        transaction_signature=(
            None
            if row["transaction_signature"] is None
            else str(row["transaction_signature"])
        ),
        confirmed_at_ns=(
            None if row["confirmed_at_ns"] is None else int(row["confirmed_at_ns"])
        ),
        confirmation_slot=(
            None if row["confirmation_slot"] is None else int(row["confirmation_slot"])
        ),
        finalized_at_ns=(
            None if row["finalized_at_ns"] is None else int(row["finalized_at_ns"])
        ),
        failed_at_ns=(
            None if row["failed_at_ns"] is None else int(row["failed_at_ns"])
        ),
        failure_code=(
            None if row["failure_code"] is None else str(row["failure_code"])
        ),
        reconcile_attempts=int(row["reconcile_attempts"]),
        next_reconcile_at_ns=(
            None
            if row["next_reconcile_at_ns"] is None
            else int(row["next_reconcile_at_ns"])
        ),
        last_reconciled_at_ns=(
            None
            if row["last_reconciled_at_ns"] is None
            else int(row["last_reconciled_at_ns"])
        ),
        last_reconcile_error=(
            None
            if row["last_reconcile_error"] is None
            else str(row["last_reconcile_error"])
        ),
        lease_owner=(None if row["lease_owner"] is None else str(row["lease_owner"])),
        lease_expires_at_ns=(
            None
            if row["lease_expires_at_ns"] is None
            else int(row["lease_expires_at_ns"])
        ),
    )
