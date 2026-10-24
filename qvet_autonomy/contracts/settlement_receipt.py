"""Idempotent link between reward approval and financial settlement."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import (
    require_identifier,
    require_non_negative,
    require_positive_atomic,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SettlementReceiptV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.settlement_receipt/1"
    settlement_id: str
    contribution_id: str
    campaign_id: str
    mission_id: str
    recipient: str
    mint: str
    amount_atomic: int
    network: str
    transaction_signature: str | None
    confirmation_status: str
    submitted_at_ns: int
    confirmed_at_ns: int | None
    idempotency_key: str
    slot: int | None = None

    def __post_init__(self) -> None:
        for value, name in (
            (self.settlement_id, "settlement_id"),
            (self.contribution_id, "contribution_id"),
            (self.campaign_id, "campaign_id"),
            (self.mission_id, "mission_id"),
            (self.recipient, "recipient"),
            (self.mint, "mint"),
            (self.network, "network"),
            (self.confirmation_status, "confirmation_status"),
            (self.idempotency_key, "idempotency_key"),
        ):
            require_identifier(value, name)
        require_positive_atomic(self.amount_atomic, "amount_atomic")
        require_non_negative(self.submitted_at_ns, "submitted_at_ns")
        if self.confirmation_status == "CONFIRMED":
            if self.transaction_signature is None or self.confirmed_at_ns is None:
                raise ValueError(
                    "confirmed settlement requires signature and confirmation time"
                )
        elif self.confirmed_at_ns is not None:
            raise ValueError("unconfirmed settlement cannot have confirmed_at_ns")
        if (
            self.confirmed_at_ns is not None
            and self.confirmed_at_ns < self.submitted_at_ns
        ):
            raise ValueError("settlement confirmation cannot precede submission")
        if self.slot is not None:
            require_non_negative(self.slot, "slot")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> SettlementReceiptV1:
        cls.check_header(payload)
        signature = payload.get("transaction_signature")
        confirmed = payload.get("confirmed_at_ns")
        slot = payload.get("slot")
        amount = require_positive_atomic(payload["amount_atomic"], "amount_atomic")
        return cls(
            settlement_id=str(payload["settlement_id"]),
            contribution_id=str(payload["contribution_id"]),
            campaign_id=str(payload["campaign_id"]),
            mission_id=str(payload["mission_id"]),
            recipient=str(payload["recipient"]),
            mint=str(payload["mint"]),
            amount_atomic=amount,
            network=str(payload["network"]),
            transaction_signature=(
                None if signature is None else str(signature)
            ),
            confirmation_status=str(payload["confirmation_status"]),
            submitted_at_ns=int(payload["submitted_at_ns"]),
            confirmed_at_ns=None if confirmed is None else int(confirmed),
            idempotency_key=str(payload["idempotency_key"]),
            slot=None if slot is None else int(slot),
        )
