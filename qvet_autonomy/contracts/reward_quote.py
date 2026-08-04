"""Deterministic off-chain reward quote in integer atomic units."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import (
    require_atomic,
    require_confidence,
    require_identifier,
    require_non_negative,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RewardQuoteV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.reward_quote/1"
    reward_quote_id: str
    contribution_id: str
    mission_id: str
    currency: str
    coverage_score: float
    freshness_multiplier: float
    quality_score: float
    amount_atomic: int
    pricing_version: str
    expires_at_ns: int

    def __post_init__(self) -> None:
        for value, name in (
            (self.reward_quote_id, "reward_quote_id"),
            (self.contribution_id, "contribution_id"),
            (self.mission_id, "mission_id"),
            (self.currency, "currency"),
            (self.pricing_version, "pricing_version"),
        ):
            require_identifier(value, name)
        require_confidence(self.coverage_score, "coverage_score")
        require_confidence(self.quality_score, "quality_score")
        require_non_negative(self.freshness_multiplier, "freshness_multiplier")
        require_atomic(self.amount_atomic, "amount_atomic")
        require_non_negative(self.expires_at_ns, "expires_at_ns")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RewardQuoteV1:
        cls.check_header(payload)
        amount = require_atomic(payload["amount_atomic"], "amount_atomic")
        return cls(
            reward_quote_id=str(payload["reward_quote_id"]),
            contribution_id=str(payload["contribution_id"]),
            mission_id=str(payload["mission_id"]),
            currency=str(payload["currency"]),
            coverage_score=float(payload["coverage_score"]),
            freshness_multiplier=float(payload["freshness_multiplier"]),
            quality_score=float(payload["quality_score"]),
            amount_atomic=amount,
            pricing_version=str(payload["pricing_version"]),
            expires_at_ns=int(payload["expires_at_ns"]),
        )
