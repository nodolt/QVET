"""Validated wire format for adjacent QVET node coordination."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class PlatoonArrival:
    lane_id: str
    platoon_size: int
    estimated_arrival_us: int
    mean_speed_mps: float

    def __post_init__(self) -> None:
        if not self.lane_id or self.platoon_size < 0 or self.estimated_arrival_us < 0:
            raise ValueError("invalid platoon prediction")
        if not isfinite(self.mean_speed_mps) or self.mean_speed_mps < 0.0:
            raise ValueError("mean_speed_mps must be finite and non-negative")

    def to_dict(self) -> dict[str, str | int | float]:
        return {
            "estimatedArrivalUs": self.estimated_arrival_us,
            "laneId": self.lane_id,
            "meanSpeedMps": self.mean_speed_mps,
            "platoonSize": self.platoon_size,
        }


@dataclass(frozen=True, slots=True)
class CorridorSyncMessage:
    node_id: str
    timestamp_us: int
    sequence: int
    active_phases: tuple[int, ...]
    time_in_phase_ms: int
    outgoing_platoons: tuple[PlatoonArrival, ...]
    backpressure_queues: Mapping[str, float]
    emergency_preemption: bool
    schema_version: int = 1

    def __post_init__(self) -> None:
        if (
            not self.node_id
            or self.timestamp_us < 0
            or self.sequence < 0
            or self.time_in_phase_ms < 0
        ):
            raise ValueError("invalid corridor message identity or timing")
        if self.schema_version != 1:
            raise ValueError("unsupported corridor message schema")
        if any(phase < 1 or phase > 255 for phase in self.active_phases):
            raise ValueError("active phases must be within [1, 255]")
        for lane_id, queue in self.backpressure_queues.items():
            if not lane_id or not isfinite(queue) or not 0.0 <= queue <= 1.0:
                raise ValueError("backpressure queues must map lane IDs to [0, 1]")

    def to_dict(self) -> dict[str, object]:
        return {
            "activePhases": list(self.active_phases),
            "backpressureQueues": dict(sorted(self.backpressure_queues.items())),
            "emergencyPreemption": self.emergency_preemption,
            "nodeId": self.node_id,
            "outgoingPlatoons": [item.to_dict() for item in self.outgoing_platoons],
            "schemaVersion": self.schema_version,
            "sequence": self.sequence,
            "timeInPhaseMs": self.time_in_phase_ms,
            "timestampUs": self.timestamp_us,
        }

    def to_bytes(self) -> bytes:
        return json.dumps(
            self.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    @classmethod
    def from_bytes(
        cls, payload: bytes, *, maximum_bytes: int = 65_507
    ) -> CorridorSyncMessage:
        if not payload or len(payload) > maximum_bytes:
            raise ValueError("corridor message size is invalid")
        raw = json.loads(payload.decode("utf-8"))
        if not isinstance(raw, dict):
            raise TypeError("corridor message must be a JSON object")
        required = {
            "activePhases",
            "backpressureQueues",
            "emergencyPreemption",
            "nodeId",
            "outgoingPlatoons",
            "schemaVersion",
            "sequence",
            "timeInPhaseMs",
            "timestampUs",
        }
        if set(raw) != required:
            raise ValueError("corridor message fields do not match schema version 1")
        phases_raw = raw["activePhases"]
        queues_raw = raw["backpressureQueues"]
        platoons_raw = raw["outgoingPlatoons"]
        if not isinstance(phases_raw, list) or not all(
            isinstance(value, int) for value in phases_raw
        ):
            raise ValueError("activePhases must be an integer list")
        if not isinstance(queues_raw, dict):
            raise TypeError("backpressureQueues must be an object")
        if not isinstance(platoons_raw, list):
            raise TypeError("outgoingPlatoons must be a list")
        queues: dict[str, float] = {}
        for key, value in queues_raw.items():
            if not isinstance(key, str) or not isinstance(value, (int, float)):
                raise TypeError("invalid backpressure queue entry")
            queues[key] = float(value)
        platoons: list[PlatoonArrival] = []
        for item in platoons_raw:
            if not isinstance(item, dict) or set(item) != {
                "estimatedArrivalUs",
                "laneId",
                "meanSpeedMps",
                "platoonSize",
            }:
                raise ValueError("invalid platoon prediction")
            if not isinstance(item["laneId"], str):
                raise TypeError("laneId must be a string")
            platoons.append(
                PlatoonArrival(
                    lane_id=item["laneId"],
                    platoon_size=int(item["platoonSize"]),
                    estimated_arrival_us=int(item["estimatedArrivalUs"]),
                    mean_speed_mps=float(item["meanSpeedMps"]),
                )
            )
        return cls(
            node_id=str(raw["nodeId"]),
            timestamp_us=int(raw["timestampUs"]),
            sequence=int(raw["sequence"]),
            active_phases=tuple(phases_raw),
            time_in_phase_ms=int(raw["timeInPhaseMs"]),
            outgoing_platoons=tuple(platoons),
            backpressure_queues=queues,
            emergency_preemption=bool(raw["emergencyPreemption"]),
            schema_version=int(raw["schemaVersion"]),
        )
