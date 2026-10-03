"""Authenticated inter-node coordination state."""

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


@dataclass(frozen=True, slots=True)
class OutgoingPlatoonV1(JsonContract):
    schema: ClassVar[str] = "qvet.outgoing_platoon/1"
    segment_id: str
    platoon_size: int
    eta_s: float
    mean_speed_mps: float

    def __post_init__(self) -> None:
        require_identifier(self.segment_id, "segment_id")
        require_non_negative(self.platoon_size, "platoon_size")
        require_non_negative(self.eta_s, "eta_s")
        require_non_negative(self.mean_speed_mps, "mean_speed_mps")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> OutgoingPlatoonV1:
        cls._check_schema(payload)
        return cls(
            str(payload["segment_id"]),
            int(payload["platoon_size"]),
            float(payload["eta_s"]),
            float(payload["mean_speed_mps"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CorridorSyncV1(JsonContract):
    schema: ClassVar[str] = "qvet.corridor_sync/1"
    node_id: str
    seq: int
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    stage_id: str
    stage_elapsed_ms: int
    outgoing: tuple[OutgoingPlatoonV1, ...]
    receiver_backpressure: float
    emergency: bool
    signature: str

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        require_identifier(self.stage_id, "stage_id")
        require_identifier(self.signature, "signature")
        for value, name in (
            (self.seq, "seq"),
            (self.ts_monotonic_ns, "ts_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
            (self.stage_elapsed_ms, "stage_elapsed_ms"),
        ):
            require_non_negative(value, name)
        require_ratio(self.receiver_backpressure, "receiver_backpressure")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="corridor sync",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> CorridorSyncV1:
        cls._check_schema(payload)
        raw_outgoing = payload["outgoing"]
        if not isinstance(raw_outgoing, list):
            raise TypeError("corridor outgoing must be a list")
        return cls(
            node_id=str(payload["node_id"]),
            seq=int(payload["seq"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            stage_id=str(payload["stage_id"]),
            stage_elapsed_ms=int(payload["stage_elapsed_ms"]),
            outgoing=tuple(
                OutgoingPlatoonV1.from_dict(item)
                for item in raw_outgoing
                if isinstance(item, Mapping)
            ),
            receiver_backpressure=float(payload["receiver_backpressure"]),
            emergency=bool(payload["emergency"]),
            signature=str(payload["signature"]),
        )
