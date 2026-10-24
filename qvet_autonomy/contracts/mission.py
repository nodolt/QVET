"""Customer-funded off-chain mapping mission contract."""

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

MISSION_STATUSES = frozenset(("DRAFT", "OPEN", "PAUSED", "COMPLETED", "CANCELLED"))


@dataclass(frozen=True, slots=True, kw_only=True)
class MappingMissionV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.mapping_mission/1"
    mission_id: str
    campaign_id: str
    target_h3_cells: tuple[str, ...]
    valid_from_ns: int
    valid_until_ns: int
    minimum_quality: float
    currency: str
    budget_atomic: int
    max_bounty_atomic: int
    status: str
    created_at_ns: int

    def __post_init__(self) -> None:
        for value, name in (
            (self.mission_id, "mission_id"),
            (self.campaign_id, "campaign_id"),
            (self.currency, "currency"),
            (self.status, "status"),
        ):
            require_identifier(value, name)
        if self.currency != "USDC":
            raise ValueError("mission currency must be USDC")
        if self.status not in MISSION_STATUSES:
            raise ValueError("mission status is not supported")
        if not self.target_h3_cells or len(set(self.target_h3_cells)) != len(
            self.target_h3_cells
        ):
            raise ValueError("target_h3_cells must be non-empty and unique")
        if any(not cell.strip() for cell in self.target_h3_cells):
            raise ValueError("target_h3_cells must not contain empty values")
        require_non_negative(self.valid_from_ns, "valid_from_ns")
        require_non_negative(self.valid_until_ns, "valid_until_ns")
        require_non_negative(self.created_at_ns, "created_at_ns")
        if self.valid_until_ns <= self.valid_from_ns:
            raise ValueError("mission expiration must follow its start")
        require_confidence(self.minimum_quality, "minimum_quality")
        require_positive_atomic(self.budget_atomic, "budget_atomic")
        require_positive_atomic(self.max_bounty_atomic, "max_bounty_atomic")
        if self.max_bounty_atomic > self.budget_atomic:
            raise ValueError("max_bounty_atomic cannot exceed mission budget")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MappingMissionV1:
        cls.check_header(payload)
        budget = require_positive_atomic(payload["budget_atomic"], "budget_atomic")
        bounty = require_positive_atomic(
            payload["max_bounty_atomic"], "max_bounty_atomic"
        )
        return cls(
            mission_id=str(payload["mission_id"]),
            campaign_id=str(payload["campaign_id"]),
            target_h3_cells=tuple(str(item) for item in payload["target_h3_cells"]),
            valid_from_ns=int(payload["valid_from_ns"]),
            valid_until_ns=int(payload["valid_until_ns"]),
            minimum_quality=float(payload["minimum_quality"]),
            currency=str(payload["currency"]),
            budget_atomic=budget,
            max_bounty_atomic=bounty,
            status=str(payload["status"]),
            created_at_ns=int(payload["created_at_ns"]),
        )
