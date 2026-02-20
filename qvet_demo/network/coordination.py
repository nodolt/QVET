"""Peer health tracking and local max-pressure fallback decisions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from qvet_demo.network.messages import CorridorSyncMessage


class CoordinationMode(str, Enum):
    COORDINATED = "coordinated"
    LOCAL_MAX_PRESSURE = "local_max_pressure"


@dataclass(frozen=True, slots=True)
class PeerSnapshot:
    message: CorridorSyncMessage
    received_at_us: int
    latency_ms: float
    jitter_ms: float


class PeerStateTable:
    def __init__(
        self, *, maximum_age_ms: float = 500.0, maximum_jitter_ms: float = 200.0
    ) -> None:
        if maximum_age_ms <= 0.0 or maximum_jitter_ms < 0.0:
            raise ValueError("peer thresholds are invalid")
        self._maximum_age_us = int(maximum_age_ms * 1_000.0)
        self._maximum_jitter_ms = maximum_jitter_ms
        self._peers: dict[str, PeerSnapshot] = {}

    def ingest(self, message: CorridorSyncMessage, *, received_at_us: int) -> bool:
        if received_at_us < message.timestamp_us:
            return False
        previous = self._peers.get(message.node_id)
        if previous is not None and message.sequence <= previous.message.sequence:
            return False
        latency_ms = (received_at_us - message.timestamp_us) / 1_000.0
        sample_jitter = (
            0.0 if previous is None else abs(latency_ms - previous.latency_ms)
        )
        jitter_ms = (
            sample_jitter
            if previous is None
            else 0.2 * sample_jitter + 0.8 * previous.jitter_ms
        )
        self._peers[message.node_id] = PeerSnapshot(
            message, received_at_us, latency_ms, jitter_ms
        )
        return True

    def healthy_peers(self, *, now_us: int) -> tuple[PeerSnapshot, ...]:
        return tuple(
            snapshot
            for _, snapshot in sorted(self._peers.items())
            if now_us - snapshot.received_at_us <= self._maximum_age_us
            and snapshot.jitter_ms <= self._maximum_jitter_ms
        )

    def coordination_mode(self, *, now_us: int) -> CoordinationMode:
        if not self._peers:
            return CoordinationMode.LOCAL_MAX_PRESSURE
        return (
            CoordinationMode.COORDINATED
            if len(self.healthy_peers(now_us=now_us)) == len(self._peers)
            else CoordinationMode.LOCAL_MAX_PRESSURE
        )
