"""SQLite-backed state for autonomy campaigns and contributor settlement."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts._validation import (
    require_identifier,
    require_non_negative,
    require_positive_atomic,
)
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.contracts.settlement_receipt import SettlementReceiptV1
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.rewards.settlement import create_mock_settlement_receipt

WORKFLOW_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class CampaignSnapshot:
    campaign_id: str
    budget_atomic: int
    max_bounty_atomic: int
    allocated_atomic: int
    settled_atomic: int
    created_at_ns: int
    expires_at_ns: int

    @property
    def remaining_atomic(self) -> int:
        return self.budget_atomic - self.settled_atomic

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "campaign_id": self.campaign_id,
            "budget_atomic": self.budget_atomic,
            "max_bounty_atomic": self.max_bounty_atomic,
            "allocated_atomic": self.allocated_atomic,
            "settled_atomic": self.settled_atomic,
            "remaining_atomic": self.remaining_atomic,
            "created_at_ns": self.created_at_ns,
            "expires_at_ns": self.expires_at_ns,
        }


@dataclass(frozen=True, slots=True)
class SettlementResult:
    receipt: SettlementReceiptV1
    replayed: bool


@dataclass(frozen=True, slots=True)
class WorkflowSnapshot:
    campaign: CampaignSnapshot
    missions: tuple[MappingMissionV1, ...]
    reward_quotes: tuple[RewardQuoteV1, ...]
    settlements: tuple[SettlementReceiptV1, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema": "qvet.autonomy_workflow_snapshot/1",
            "schema_version": 1,
            "execution_mode": "deterministic_local",
            "campaign": self.campaign.to_dict(),
            "missions": [mission.to_dict() for mission in self.missions],
            "reward_quotes": [quote.to_dict() for quote in self.reward_quotes],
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

    def __enter__(self) -> AutonomyWorkflowStore:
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
        with self._connection:
            existing = self._connection.execute(
                """
                SELECT budget_atomic, max_bounty_atomic, created_at_ns, expires_at_ns
                FROM campaigns WHERE campaign_id = ?
                """,
                (campaign_id,),
            ).fetchone()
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
        return self.campaign_snapshot(campaign_id)

    def register_mission(self, mission: MappingMissionV1) -> MappingMissionV1:
        payload = mission.to_json()
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            campaign = self._campaign_row(mission.campaign_id)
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

    def register_reward_quote(self, quote: RewardQuoteV1) -> RewardQuoteV1:
        payload = quote.to_json()
        chunk_ids_json = canonical_json(list(quote.chunk_ids))
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            mission = self._mission(quote.mission_id)
            if quote.amount_atomic > mission.max_bounty_atomic:
                raise ValueError("reward quote exceeds the mission bounty cap")
            if not mission.valid_from_ns <= quote.created_at_ns < mission.valid_until_ns:
                raise ValueError("reward quote time is outside the mission window")
            if quote.expires_at_ns > mission.valid_until_ns:
                raise ValueError("reward quote expiration exceeds the mission window")
            existing = self._connection.execute(
                "SELECT payload_json FROM reward_quotes WHERE reward_quote_id = ?",
                (quote.reward_quote_id,),
            ).fetchone()
            if existing is not None:
                if str(existing["payload_json"]) != payload:
                    raise ValueError("reward quote ID already exists with different terms")
                self._connection.commit()
                return quote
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
            if settled_at_ns > quote.expires_at_ns:
                raise ValueError("reward quote has expired")
            mission = self._mission(quote.mission_id)
            if mission.status != "OPEN":
                raise ValueError("mission is not open for settlement")
            campaign = self._campaign_row(mission.campaign_id)
            if settled_at_ns > int(campaign["expires_at_ns"]):
                raise ValueError("campaign has expired")
            remaining = int(campaign["budget_atomic"]) - int(
                campaign["settled_atomic"]
            )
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

    def campaign_snapshot(self, campaign_id: str) -> CampaignSnapshot:
        campaign = self._campaign_row(campaign_id)
        return CampaignSnapshot(
            campaign_id=str(campaign["campaign_id"]),
            budget_atomic=int(campaign["budget_atomic"]),
            max_bounty_atomic=int(campaign["max_bounty_atomic"]),
            allocated_atomic=self._allocated_budget(campaign_id),
            settled_atomic=int(campaign["settled_atomic"]),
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
        return WorkflowSnapshot(
            campaign=self.campaign_snapshot(campaign_id),
            missions=missions,
            reward_quotes=quotes,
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
                VALUES (1, 1);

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

                CREATE TABLE IF NOT EXISTS settlements (
                    settlement_id TEXT NOT NULL UNIQUE,
                    reward_quote_id TEXT NOT NULL UNIQUE
                        REFERENCES reward_quotes(reward_quote_id),
                    idempotency_key TEXT PRIMARY KEY,
                    receipt_json TEXT NOT NULL
                );
                """
            )
            version = self._connection.execute(
                "SELECT schema_version FROM workflow_metadata WHERE singleton = 1"
            ).fetchone()
            if version is None or int(version["schema_version"]) != WORKFLOW_SCHEMA_VERSION:
                raise RuntimeError("unsupported autonomy workflow database version")

    def _campaign_row(self, campaign_id: str) -> sqlite3.Row:
        row = self._connection.execute(
            "SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,)
        ).fetchone()
        if row is None:
            raise ValueError("campaign does not exist")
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


def _json_object(payload: str, name: str) -> dict[str, object]:
    raw: object = json.loads(payload)
    normalized = normalize_json_value(raw)
    if not isinstance(normalized, dict):
        raise ValueError(f"{name} must contain a JSON object")
    return normalized
