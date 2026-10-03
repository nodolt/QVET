"""Canonical intersection observation consumed by Quantum Verse."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import (
    require_contract_state,
    require_finite,
    require_identifier,
    require_non_negative,
    require_ratio,
)
from .controller_feedback import ControllerFeedbackV1


def _optional_float(payload: Mapping[str, object], key: str) -> float | None:
    value = payload.get(key)
    return None if value is None else float(value)


@dataclass(frozen=True, slots=True, kw_only=True)
class LaneGroupStateV1(JsonContract):
    schema: ClassVar[str] = "qvet.lane_group_state/1"
    lane_group_id: str
    queue_veh: int | None
    queue_m: float | None
    occupancy: float | None
    mean_speed_mps: float | None
    arrival_rate_vps: float | None
    discharge_rate_vps: float | None
    storage_veh: int
    downstream_fill_ratio: float | None
    age_ms: int
    confidence: float
    valid: bool

    def __post_init__(self) -> None:
        require_identifier(self.lane_group_id, "lane_group_id")
        require_non_negative(self.storage_veh, "storage_veh")
        require_non_negative(self.age_ms, "age_ms")
        require_ratio(self.confidence, "confidence")
        values = (
            self.queue_veh,
            self.queue_m,
            self.occupancy,
            self.mean_speed_mps,
            self.arrival_rate_vps,
            self.discharge_rate_vps,
            self.downstream_fill_ratio,
        )
        if any(value is None for value in values):
            if self.valid or self.confidence != 0.0 or not all(
                value is None for value in values
            ):
                raise ValueError(
                    "unknown lane state requires all nullable metrics, zero confidence, and valid false"
                )
            return
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="lane state",
        )
        assert self.queue_veh is not None
        assert self.queue_m is not None
        assert self.occupancy is not None
        assert self.mean_speed_mps is not None
        assert self.arrival_rate_vps is not None
        assert self.discharge_rate_vps is not None
        assert self.downstream_fill_ratio is not None
        for value, name in (
            (self.queue_veh, "queue_veh"),
            (self.queue_m, "queue_m"),
            (self.mean_speed_mps, "mean_speed_mps"),
            (self.arrival_rate_vps, "arrival_rate_vps"),
            (self.discharge_rate_vps, "discharge_rate_vps"),
        ):
            require_non_negative(value, name)
        require_ratio(self.occupancy, "occupancy")
        require_ratio(self.downstream_fill_ratio, "downstream_fill_ratio")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> LaneGroupStateV1:
        cls._check_schema(payload)
        queue = payload.get("queue_veh")
        return cls(
            lane_group_id=str(payload["lane_group_id"]),
            queue_veh=None if queue is None else int(queue),
            queue_m=_optional_float(payload, "queue_m"),
            occupancy=_optional_float(payload, "occupancy"),
            mean_speed_mps=_optional_float(payload, "mean_speed_mps"),
            arrival_rate_vps=_optional_float(payload, "arrival_rate_vps"),
            discharge_rate_vps=_optional_float(payload, "discharge_rate_vps"),
            storage_veh=int(payload["storage_veh"]),
            downstream_fill_ratio=_optional_float(payload, "downstream_fill_ratio"),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MovementStateV1(JsonContract):
    schema: ClassVar[str] = "qvet.movement_state/1"
    movement_id: str
    from_lane_group: str
    to_lane_group: str
    turn_ratio: float | None
    receiver_fill_ratio: float | None
    age_ms: int
    confidence: float
    valid: bool

    def __post_init__(self) -> None:
        for value, name in (
            (self.movement_id, "movement_id"),
            (self.from_lane_group, "from_lane_group"),
            (self.to_lane_group, "to_lane_group"),
        ):
            require_identifier(value, name)
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="movement state",
        )
        if self.turn_ratio is None or self.receiver_fill_ratio is None:
            if self.valid or self.confidence != 0.0:
                raise ValueError("unknown movement state must be invalid with zero confidence")
        else:
            require_ratio(self.turn_ratio, "turn_ratio")
            require_ratio(self.receiver_fill_ratio, "receiver_fill_ratio")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MovementStateV1:
        cls._check_schema(payload)
        return cls(
            movement_id=str(payload["movement_id"]),
            from_lane_group=str(payload["from_lane_group"]),
            to_lane_group=str(payload["to_lane_group"]),
            turn_ratio=_optional_float(payload, "turn_ratio"),
            receiver_fill_ratio=_optional_float(payload, "receiver_fill_ratio"),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class NeighborStateV1(JsonContract):
    schema: ClassVar[str] = "qvet.neighbor_state/1"
    node_id: str
    active_stage_id: str
    outgoing_platoon_size: int | None
    platoon_eta_s: float | None
    mean_speed_mps: float | None
    backpressure: float | None
    age_ms: int
    confidence: float
    valid: bool
    authenticated: bool
    jitter_ms: float = 0.0

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        require_identifier(self.active_stage_id, "active_stage_id")
        require_non_negative(self.jitter_ms, "jitter_ms")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="neighbor state",
        )
        metrics = (
            self.outgoing_platoon_size,
            self.platoon_eta_s,
            self.mean_speed_mps,
            self.backpressure,
        )
        if any(value is None for value in metrics):
            if self.valid or self.confidence != 0.0:
                raise ValueError("unknown neighbor state must be invalid with zero confidence")
        else:
            assert self.outgoing_platoon_size is not None
            assert self.platoon_eta_s is not None
            assert self.mean_speed_mps is not None
            assert self.backpressure is not None
            require_non_negative(self.outgoing_platoon_size, "outgoing_platoon_size")
            require_non_negative(self.platoon_eta_s, "platoon_eta_s")
            require_non_negative(self.mean_speed_mps, "mean_speed_mps")
            require_ratio(self.backpressure, "backpressure")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> NeighborStateV1:
        cls._check_schema(payload)
        platoon_size = payload.get("outgoing_platoon_size")
        return cls(
            node_id=str(payload["node_id"]),
            active_stage_id=str(payload["active_stage_id"]),
            outgoing_platoon_size=None if platoon_size is None else int(platoon_size),
            platoon_eta_s=_optional_float(payload, "platoon_eta_s"),
            mean_speed_mps=_optional_float(payload, "mean_speed_mps"),
            backpressure=_optional_float(payload, "backpressure"),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            authenticated=bool(payload["authenticated"]),
            jitter_ms=float(payload.get("jitter_ms", 0.0)),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class HealthStateV1(JsonContract):
    schema: ClassVar[str] = "qvet.health_state/1"
    radars_online: int
    radars_expected: int
    sensor_packet_loss_ratio: float
    clock_offset_us: int
    clock_uncertainty_us: int
    edge_cpu_pct: float
    edge_temp_c: float
    age_ms: int
    confidence: float
    valid: bool
    degraded: bool

    def __post_init__(self) -> None:
        require_non_negative(self.radars_online, "radars_online")
        require_non_negative(self.radars_expected, "radars_expected")
        if self.radars_online > self.radars_expected:
            raise ValueError("radars_online cannot exceed radars_expected")
        require_ratio(self.sensor_packet_loss_ratio, "sensor_packet_loss_ratio")
        require_non_negative(self.clock_uncertainty_us, "clock_uncertainty_us")
        require_finite(self.edge_temp_c, "edge_temp_c")
        if not 0.0 <= self.edge_cpu_pct <= 100.0:
            raise ValueError("edge_cpu_pct must be within [0, 100]")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="health state",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> HealthStateV1:
        cls._check_schema(payload)
        return cls(
            radars_online=int(payload["radars_online"]),
            radars_expected=int(payload["radars_expected"]),
            sensor_packet_loss_ratio=float(payload["sensor_packet_loss_ratio"]),
            clock_offset_us=int(payload["clock_offset_us"]),
            clock_uncertainty_us=int(payload["clock_uncertainty_us"]),
            edge_cpu_pct=float(payload["edge_cpu_pct"]),
            edge_temp_c=float(payload["edge_temp_c"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            degraded=bool(payload["degraded"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class IntersectionStateV1(JsonContract):
    schema: ClassVar[str] = "qvet.intersection_state/1"
    node_id: str
    intersection_id: str
    seq: int
    ts_monotonic_ns: int
    ts_utc_ns: int
    state_age_ms: int
    confidence: float
    valid: bool
    calibration_hash: str
    map_hash: str
    controller: ControllerFeedbackV1
    lane_groups: tuple[LaneGroupStateV1, ...]
    movements: tuple[MovementStateV1, ...]
    neighbors: tuple[NeighborStateV1, ...]
    health: HealthStateV1
    constraints_ref: str

    def __post_init__(self) -> None:
        for value, name in (
            (self.node_id, "node_id"),
            (self.intersection_id, "intersection_id"),
            (self.calibration_hash, "calibration_hash"),
            (self.map_hash, "map_hash"),
            (self.constraints_ref, "constraints_ref"),
        ):
            require_identifier(value, name)
        require_non_negative(self.seq, "seq")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_contract_state(
            age_ms=self.state_age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="intersection state",
        )
        lane_ids = [lane.lane_group_id for lane in self.lane_groups]
        if len(lane_ids) != len(set(lane_ids)):
            raise ValueError("intersection lane group IDs must be unique")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> IntersectionStateV1:
        cls._check_schema(payload)
        raw_controller = payload["controller"]
        raw_lanes = payload["lane_groups"]
        raw_movements = payload["movements"]
        raw_neighbors = payload["neighbors"]
        raw_health = payload["health"]
        if not isinstance(raw_controller, Mapping) or not isinstance(raw_health, Mapping):
            raise TypeError("intersection controller and health must be objects")
        if not all(
            isinstance(value, list)
            for value in (raw_lanes, raw_movements, raw_neighbors)
        ):
            raise TypeError("intersection state collections must be lists")
        return cls(
            node_id=str(payload["node_id"]),
            intersection_id=str(payload["intersection_id"]),
            seq=int(payload["seq"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            state_age_ms=int(payload["state_age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            calibration_hash=str(payload["calibration_hash"]),
            map_hash=str(payload["map_hash"]),
            controller=ControllerFeedbackV1.from_dict(raw_controller),
            lane_groups=tuple(
                LaneGroupStateV1.from_dict(item)
                for item in raw_lanes
                if isinstance(item, Mapping)
            ),
            movements=tuple(
                MovementStateV1.from_dict(item)
                for item in raw_movements
                if isinstance(item, Mapping)
            ),
            neighbors=tuple(
                NeighborStateV1.from_dict(item)
                for item in raw_neighbors
                if isinstance(item, Mapping)
            ),
            health=HealthStateV1.from_dict(raw_health),
            constraints_ref=str(payload["constraints_ref"]),
        )
