"""Observed controller state as authoritative cabinet feedback."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import require_contract_state, require_identifier, require_non_negative


@dataclass(frozen=True, slots=True, kw_only=True)
class ControllerFeedbackV1(JsonContract):
    schema: ClassVar[str] = "qvet.controller_feedback/1"
    controller_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    active_stage_id: str
    stage_elapsed_ms: int
    green_movements: tuple[str, ...] = ()
    yellow_movements: tuple[str, ...] = ()
    red_movements: tuple[str, ...] = ()
    pedestrian_walk: tuple[str, ...] = ()
    pedestrian_clearance: tuple[str, ...] = ()
    remote_control_active: bool = True
    cabinet_fallback: bool = False
    fault_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_identifier(self.controller_id, "controller_id")
        require_identifier(self.active_stage_id, "active_stage_id")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_non_negative(self.stage_elapsed_ms, "stage_elapsed_ms")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="controller feedback",
        )
        green = set(self.green_movements)
        if green.intersection(self.yellow_movements) or green.intersection(
            self.red_movements
        ):
            raise ValueError("controller movements cannot have multiple indications")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> ControllerFeedbackV1:
        cls._check_schema(payload)
        return cls(
            controller_id=str(payload["controller_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            active_stage_id=str(payload["active_stage_id"]),
            stage_elapsed_ms=int(payload["stage_elapsed_ms"]),
            green_movements=tuple(str(item) for item in payload.get("green_movements", ())),
            yellow_movements=tuple(str(item) for item in payload.get("yellow_movements", ())),
            red_movements=tuple(str(item) for item in payload.get("red_movements", ())),
            pedestrian_walk=tuple(str(item) for item in payload.get("pedestrian_walk", ())),
            pedestrian_clearance=tuple(
                str(item) for item in payload.get("pedestrian_clearance", ())
            ),
            remote_control_active=bool(payload.get("remote_control_active", True)),
            cabinet_fallback=bool(payload.get("cabinet_fallback", False)),
            fault_codes=tuple(str(item) for item in payload.get("fault_codes", ())),
        )
