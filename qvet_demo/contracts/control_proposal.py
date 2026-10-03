"""Advisory AI proposals and safety-validated controller commands."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import require_contract_state, require_identifier, require_non_negative

_PROPOSAL_ACTIONS = frozenset(("REQUEST_STAGE", "HOLD_STAGE", "RELEASE_CONTROL"))


@dataclass(frozen=True, slots=True, kw_only=True)
class ControlProposalV1(JsonContract):
    schema: ClassVar[str] = "qvet.control_proposal/1"
    node_id: str
    input_seq: int
    proposal_seq: int
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    action: str
    target_stage_id: str | None
    desired_hold_ms: int
    horizon_ms: int
    ttl_ms: int
    policy_version: str
    reason_code: str
    expected_effect: Mapping[str, float] | None = None

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        require_identifier(self.policy_version, "policy_version")
        require_identifier(self.reason_code, "reason_code")
        if self.action not in _PROPOSAL_ACTIONS:
            raise ValueError(f"unsupported control proposal action: {self.action}")
        if self.action != "RELEASE_CONTROL" and not self.target_stage_id:
            raise ValueError("stage proposals require target_stage_id")
        for value, name in (
            (self.input_seq, "input_seq"),
            (self.proposal_seq, "proposal_seq"),
            (self.ts_monotonic_ns, "ts_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
            (self.desired_hold_ms, "desired_hold_ms"),
            (self.horizon_ms, "horizon_ms"),
        ):
            require_non_negative(value, name)
        if self.ttl_ms <= 0:
            raise ValueError("ttl_ms must be positive")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="control proposal",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> ControlProposalV1:
        cls._check_schema(payload)
        raw_effect = payload.get("expected_effect")
        effect = (
            {str(key): float(value) for key, value in raw_effect.items()}
            if isinstance(raw_effect, Mapping)
            else None
        )
        target = payload.get("target_stage_id")
        return cls(
            node_id=str(payload["node_id"]),
            input_seq=int(payload["input_seq"]),
            proposal_seq=int(payload["proposal_seq"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            action=str(payload["action"]),
            target_stage_id=None if target is None else str(target),
            desired_hold_ms=int(payload["desired_hold_ms"]),
            horizon_ms=int(payload["horizon_ms"]),
            ttl_ms=int(payload["ttl_ms"]),
            policy_version=str(payload["policy_version"]),
            reason_code=str(payload["reason_code"]),
            expected_effect=effect,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ControllerCommandV1(JsonContract):
    schema: ClassVar[str] = "qvet.controller_command/1"
    node_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    action: str
    target_stage_id: str | None
    desired_hold_ms: int
    yellow_ms: int
    all_red_ms: int

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        if self.action not in ("TRANSITION_STAGE", "HOLD_STAGE", "RELEASE_CONTROL"):
            raise ValueError(f"unsupported controller command action: {self.action}")
        if self.action != "RELEASE_CONTROL" and not self.target_stage_id:
            raise ValueError("controller command requires target_stage_id")
        for value, name in (
            (self.ts_monotonic_ns, "ts_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
            (self.desired_hold_ms, "desired_hold_ms"),
            (self.yellow_ms, "yellow_ms"),
            (self.all_red_ms, "all_red_ms"),
        ):
            require_non_negative(value, name)
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="controller command",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> ControllerCommandV1:
        cls._check_schema(payload)
        target = payload.get("target_stage_id")
        return cls(
            node_id=str(payload["node_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            action=str(payload["action"]),
            target_stage_id=None if target is None else str(target),
            desired_hold_ms=int(payload["desired_hold_ms"]),
            yellow_ms=int(payload["yellow_ms"]),
            all_red_ms=int(payload["all_red_ms"]),
        )
