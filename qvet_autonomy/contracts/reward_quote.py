"""Deterministic off-chain reward quote in integer atomic units."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import (
    require_confidence,
    require_identifier,
    require_non_negative,
    require_positive_atomic,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RewardQuoteV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.reward_quote/1"
    reward_quote_id: str
    contribution_id: str
    mission_id: str
    session_id: str
    chunk_ids: tuple[str, ...]
    currency: str
    coverage_score: float
    freshness_multiplier: float
    quality_score: float
    amount_atomic: int
    pricing_version: str
    created_at_ns: int
    expires_at_ns: int

    def __post_init__(self) -> None:
        for value, name in (
            (self.reward_quote_id, "reward_quote_id"),
            (self.contribution_id, "contribution_id"),
            (self.mission_id, "mission_id"),
            (self.session_id, "session_id"),
            (self.currency, "currency"),
            (self.pricing_version, "pricing_version"),
        ):
            require_identifier(value, name)
        if not self.chunk_ids or len(set(self.chunk_ids)) != len(self.chunk_ids):
            raise ValueError("chunk_ids must be non-empty and unique")
        for chunk_id in self.chunk_ids:
            require_identifier(chunk_id, "chunk_id")
        if self.currency != "USDC":
            raise ValueError("reward currency must be USDC")
        require_confidence(self.coverage_score, "coverage_score")
        require_confidence(self.quality_score, "quality_score")
        if not 0.5 <= self.freshness_multiplier <= 2.0:
            raise ValueError("freshness_multiplier must be within [0.5, 2.0]")
        require_positive_atomic(self.amount_atomic, "amount_atomic")
        require_non_negative(self.created_at_ns, "created_at_ns")
        require_non_negative(self.expires_at_ns, "expires_at_ns")
        if self.expires_at_ns <= self.created_at_ns:
            raise ValueError("reward quote expiration must follow creation")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RewardQuoteV1:
        cls.check_header(payload)
        amount = require_positive_atomic(payload["amount_atomic"], "amount_atomic")
        return cls(
            reward_quote_id=str(payload["reward_quote_id"]),
            contribution_id=str(payload["contribution_id"]),
            mission_id=str(payload["mission_id"]),
            session_id=str(payload["session_id"]),
            chunk_ids=tuple(str(item) for item in payload["chunk_ids"]),
            currency=str(payload["currency"]),
            coverage_score=float(payload["coverage_score"]),
            freshness_multiplier=float(payload["freshness_multiplier"]),
            quality_score=float(payload["quality_score"]),
            amount_atomic=amount,
            pricing_version=str(payload["pricing_version"]),
            created_at_ns=int(payload["created_at_ns"]),
            expires_at_ns=int(payload["expires_at_ns"]),
        )
