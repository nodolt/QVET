"""Country-neutral signal movements, stages, conflicts, and clearances."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import (
    require_contract_state,
    require_identifier,
    require_non_negative,
)


@dataclass(frozen=True, slots=True)
class MovementV1(JsonContract):
    schema: ClassVar[str] = "qvet.movement/1"
    movement_id: str
    from_lane_group: str
    to_lane_group: str
    pedestrian: bool = False

    def __post_init__(self) -> None:
        require_identifier(self.movement_id, "movement_id")
        require_identifier(self.from_lane_group, "from_lane_group")
        require_identifier(self.to_lane_group, "to_lane_group")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MovementV1:
        cls._check_schema(payload)
        return cls(
            str(payload["movement_id"]),
            str(payload["from_lane_group"]),
            str(payload["to_lane_group"]),
            bool(payload.get("pedestrian", False)),
        )


@dataclass(frozen=True, slots=True)
class StageV1(JsonContract):
    schema: ClassVar[str] = "qvet.stage/1"
    stage_id: str
    movements: tuple[str, ...]
    min_green_ms: int
    max_green_ms: int
    yellow_ms: int
    all_red_ms: int

    def __post_init__(self) -> None:
        require_identifier(self.stage_id, "stage_id")
        if not self.movements or len(set(self.movements)) != len(self.movements):
            raise ValueError("stage movements must be non-empty and unique")
        for value, name in (
            (self.min_green_ms, "min_green_ms"),
            (self.max_green_ms, "max_green_ms"),
            (self.yellow_ms, "yellow_ms"),
            (self.all_red_ms, "all_red_ms"),
        ):
            require_non_negative(value, name)
        if self.max_green_ms < self.min_green_ms:
            raise ValueError("max_green_ms must not be less than min_green_ms")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> StageV1:
        cls._check_schema(payload)
        return cls(
            str(payload["stage_id"]),
            tuple(str(item) for item in payload["movements"]),
            int(payload["min_green_ms"]),
            int(payload["max_green_ms"]),
            int(payload["yellow_ms"]),
            int(payload["all_red_ms"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SignalPlanV1(JsonContract):
    schema: ClassVar[str] = "qvet.signal_plan/1"
    intersection_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    movements: tuple[MovementV1, ...]
    stages: tuple[StageV1, ...]
    conflicts: tuple[tuple[str, str], ...]
    plan_hash: str
    pedestrian_clearance_ms: tuple[tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        require_identifier(self.intersection_id, "intersection_id")
        require_identifier(self.plan_hash, "plan_hash")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="signal plan",
        )
        movement_ids = {movement.movement_id for movement in self.movements}
        if len(movement_ids) != len(self.movements):
            raise ValueError("signal plan movement IDs must be unique")
        stage_ids = {stage.stage_id for stage in self.stages}
        if not stage_ids or len(stage_ids) != len(self.stages):
            raise ValueError("signal plan stage IDs must be non-empty and unique")
        for stage in self.stages:
            missing = set(stage.movements) - movement_ids
            if missing:
                raise ValueError(f"stage references unknown movements: {sorted(missing)}")
        for left, right in self.conflicts:
            if left not in movement_ids or right not in movement_ids or left == right:
                raise ValueError("conflict pairs must reference distinct known movements")

    def stage(self, stage_id: str) -> StageV1:
        for stage in self.stages:
            if stage.stage_id == stage_id:
                return stage
        raise KeyError(f"unknown stage_id: {stage_id}")

    def movements_conflict(self, left: str, right: str) -> bool:
        pair = frozenset((left, right))
        return any(frozenset(conflict) == pair for conflict in self.conflicts)

    def stages_conflict(self, left_stage_id: str, right_stage_id: str) -> bool:
        left = self.stage(left_stage_id)
        right = self.stage(right_stage_id)
        return any(
            self.movements_conflict(left_movement, right_movement)
            for left_movement in left.movements
            for right_movement in right.movements
        )

    def stage_has_internal_conflict(self, stage_id: str) -> bool:
        movements = self.stage(stage_id).movements
        return any(
            self.movements_conflict(movements[left], movements[right])
            for left in range(len(movements))
            for right in range(left + 1, len(movements))
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> SignalPlanV1:
        cls._check_schema(payload)
        raw_movements = payload["movements"]
        raw_stages = payload["stages"]
        raw_conflicts = payload["conflicts"]
        raw_clearance = payload.get("pedestrian_clearance_ms", ())
        if not all(
            isinstance(value, (list, tuple))
            for value in (raw_movements, raw_stages, raw_conflicts, raw_clearance)
        ):
            raise TypeError("signal plan arrays must be lists")
        return cls(
            intersection_id=str(payload["intersection_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            movements=tuple(
                MovementV1.from_dict(item)
                for item in raw_movements
                if isinstance(item, Mapping)
            ),
            stages=tuple(
                StageV1.from_dict(item)
                for item in raw_stages
                if isinstance(item, Mapping)
            ),
            conflicts=tuple(
                (str(item[0]), str(item[1]))
                for item in raw_conflicts
                if isinstance(item, (list, tuple)) and len(item) == 2
            ),
            plan_hash=str(payload["plan_hash"]),
            pedestrian_clearance_ms=tuple(
                (str(item[0]), int(item[1]))
                for item in raw_clearance
                if isinstance(item, (list, tuple)) and len(item) == 2
            ),
        )
