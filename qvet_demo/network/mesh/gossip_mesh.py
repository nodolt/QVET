"""Deterministic asynchronous simulation of signed city mesh gossip."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from random import Random
from types import MappingProxyType

from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.signature import Signature

from .topology import CityGraph


@dataclass(frozen=True, slots=True)
class MeshNodeState:
    queue_pressure: float
    platoon_velocity_mps: float
    active_phase: int

    def __post_init__(self) -> None:
        if not 0.0 <= self.queue_pressure <= 1.0:
            raise ValueError("queue pressure must be within [0, 1]")
        if self.platoon_velocity_mps < 0.0:
            raise ValueError("platoon velocity must be non-negative")
        if self.active_phase <= 0:
            raise ValueError("active phase must be positive")


class NodeSigner:
    def __init__(self, keypair: Keypair) -> None:
        self._keypair = keypair

    @classmethod
    def from_seed(cls, seed: bytes) -> NodeSigner:
        return cls(Keypair.from_seed(hashlib.sha256(seed).digest()))

    @property
    def public_key(self) -> str:
        return str(self._keypair.pubkey())

    def sign(self, payload: bytes) -> str:
        return str(self._keypair.sign_message(payload))


@dataclass(frozen=True, slots=True)
class SignedMeshPacket:
    source_node_id: str
    destination_node_id: str
    timestamp_us: int
    queue_pressure: float
    platoon_velocity_mps: float
    active_phase: int
    signer_public_key: str
    signature: str
    latency_ms: float

    def signing_bytes(self) -> bytes:
        body = {
            "activePhase": self.active_phase,
            "destinationNodeId": self.destination_node_id,
            "platoonVelocityMps": self.platoon_velocity_mps,
            "queuePressure": self.queue_pressure,
            "signerPublicKey": self.signer_public_key,
            "sourceNodeId": self.source_node_id,
            "timestampUs": self.timestamp_us,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def verify(self, signers: Mapping[str, NodeSigner]) -> bool:
        expected = signers.get(self.source_node_id)
        if expected is None or expected.public_key != self.signer_public_key:
            return False
        try:
            return bool(
                Signature.from_string(self.signature).verify(
                    Pubkey.from_string(self.signer_public_key), self.signing_bytes()
                )
            )
        except ValueError:
            return False


@dataclass(frozen=True, slots=True)
class MeshExchangeResult:
    packets: tuple[SignedMeshPacket, ...]
    received_by_node: Mapping[str, tuple[SignedMeshPacket, ...]]
    delivered_packets: int
    dropped_packets: int


class GossipMeshSimulator:
    def __init__(
        self,
        graph: CityGraph,
        *,
        signers: Mapping[str, NodeSigner],
        seed: int,
        packet_drop_rate: float = 0.0,
        minimum_latency_ms: float = 5.0,
        maximum_latency_ms: float = 50.0,
    ) -> None:
        if set(graph.nodes) != set(signers):
            raise ValueError("every city node requires exactly one signer")
        if not 0.0 <= packet_drop_rate < 1.0:
            raise ValueError("packet_drop_rate must be within [0, 1)")
        if minimum_latency_ms < 0.0 or maximum_latency_ms < minimum_latency_ms:
            raise ValueError("latency bounds are invalid")
        self._graph = graph
        self._signers = dict(signers)
        self._random = Random(seed)
        self._packet_drop_rate = packet_drop_rate
        self._minimum_latency_ms = minimum_latency_ms
        self._maximum_latency_ms = maximum_latency_ms
        self._disconnected: set[str] = set()

    def disconnect(self, node_id: str) -> None:
        if node_id not in self._graph.nodes:
            raise KeyError(f"unknown node: {node_id}")
        self._disconnected.add(node_id)

    def reconnect(self, node_id: str) -> None:
        self._disconnected.discard(node_id)

    async def exchange(
        self, states: Mapping[str, MeshNodeState], *, timestamp_us: int
    ) -> MeshExchangeResult:
        if set(states) != set(self._graph.nodes):
            raise ValueError("mesh exchange requires state for every graph node")
        packets: list[SignedMeshPacket] = []
        received: dict[str, list[SignedMeshPacket]] = {
            node_id: []
            for node_id in self._graph.nodes
            if node_id not in self._disconnected
        }
        dropped = 0
        for source in sorted(self._graph.nodes):
            if source in self._disconnected:
                continue
            state = states[source]
            for destination in self._graph.neighbors(source):
                if (
                    destination in self._disconnected
                    or self._random.random() < self._packet_drop_rate
                ):
                    dropped += 1
                    continue
                latency = self._random.uniform(
                    self._minimum_latency_ms, self._maximum_latency_ms
                )
                unsigned = SignedMeshPacket(
                    source,
                    destination,
                    timestamp_us,
                    state.queue_pressure,
                    state.platoon_velocity_mps,
                    state.active_phase,
                    self._signers[source].public_key,
                    "",
                    latency,
                )
                packet = SignedMeshPacket(
                    source,
                    destination,
                    timestamp_us,
                    state.queue_pressure,
                    state.platoon_velocity_mps,
                    state.active_phase,
                    unsigned.signer_public_key,
                    self._signers[source].sign(unsigned.signing_bytes()),
                    latency,
                )
                packets.append(packet)
                received[destination].append(packet)
        immutable_received = MappingProxyType(
            {node_id: tuple(items) for node_id, items in received.items()}
        )
        return MeshExchangeResult(
            tuple(packets), immutable_received, len(packets), dropped
        )

    def discover_corridors(
        self,
        states: Mapping[str, MeshNodeState],
        *,
        minimum_nodes: int = 3,
        minimum_velocity_correlation: float = 0.8,
        maximum_pressure_gradient: float = 0.35,
    ) -> tuple[tuple[str, ...], ...]:
        if minimum_nodes < 2:
            raise ValueError("minimum_nodes must be at least two")
        eligible: dict[str, set[str]] = {node_id: set() for node_id in states}
        for source, source_state in states.items():
            for destination in self._graph.neighbors(source):
                destination_state = states[destination]
                denominator = max(
                    source_state.platoon_velocity_mps,
                    destination_state.platoon_velocity_mps,
                    1.0,
                )
                correlation = (
                    1.0
                    - abs(
                        source_state.platoon_velocity_mps
                        - destination_state.platoon_velocity_mps
                    )
                    / denominator
                )
                pressure_gradient = abs(
                    source_state.queue_pressure - destination_state.queue_pressure
                )
                if (
                    correlation >= minimum_velocity_correlation
                    and pressure_gradient <= maximum_pressure_gradient
                ):
                    eligible[source].add(destination)
                    eligible[destination].add(source)
        corridors: list[tuple[str, ...]] = []
        unseen = set(states)
        while unseen:
            start = min(unseen)
            stack = [start]
            component: set[str] = set()
            while stack:
                node_id = stack.pop()
                if node_id in component:
                    continue
                component.add(node_id)
                stack.extend(eligible[node_id] - component)
            unseen -= component
            if len(component) >= minimum_nodes:
                corridors.append(tuple(sorted(component)))
        return tuple(sorted(corridors))
