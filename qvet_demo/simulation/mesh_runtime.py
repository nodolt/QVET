"""Deterministic city-mesh simulation and local scalability measurements."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from random import Random
from statistics import fmean
from time import perf_counter_ns

from qvet_demo.decision_engine.asi.emergency_preemption import (
    EmergencyPreemptionCoordinator,
    PriorityTokenAuthority,
)
from qvet_demo.decision_engine.asi.hierarchical_engine import (
    HierarchicalAsiEngine,
    IntersectionDecisionInput,
)
from qvet_demo.decision_engine.coordinated_max_pressure import LaneState
from qvet_demo.network.mesh.gossip_mesh import (
    GossipMeshSimulator,
    MeshNodeState,
    NodeSigner,
)
from qvet_demo.network.mesh.topology import CityGraph
from qvet_demo.telemetry.solana_attestation import (
    CorridorMerkleLeaf,
    CorridorMerkleTree,
    JsonValue,
    canonical_json,
    compute_sha256_hex,
)


@dataclass(frozen=True, slots=True)
class MeshSimulationReport:
    node_count: int
    simulated_seconds: int
    aggregate_throughput: int
    average_delay_reduction_percent: float
    spillback_prevention_events: int
    green_wave_efficiency_percent: float
    delivered_gossip_packets: int
    dropped_gossip_packets: int
    corridor_count: int
    commitment_artifact: str


@dataclass(frozen=True, slots=True)
class ScalabilitySample:
    node_count: int
    mean_local_compute_ms: float
    p99_local_compute_ms: float
    operations_per_second: float
    sub_10ms: bool


def _decision_input(
    random: Random, *, second: int, current_phase: int
) -> IntersectionDecisionInput:
    north_queue = 8.0 + random.random() * 28.0
    east_queue = 8.0 + random.random() * 28.0
    north_out = 5.0 + random.random() * 34.0
    east_out = 5.0 + random.random() * 34.0
    return IntersectionDecisionInput(
        now_ms=second * 1_000,
        last_heartbeat_ms=second * 1_000 - 100,
        current_phase=current_phase,
        phase_elapsed_seconds=8.0 + second % 30,
        lanes={
            "north_in": LaneState("north_in", north_queue, 40.0),
            "north_out": LaneState("north_out", north_out, 40.0),
            "east_in": LaneState("east_in", east_queue, 40.0),
            "east_out": LaneState("east_out", east_out, 40.0),
        },
        neighbor_pressures={"upstream": north_queue / 40.0},
        neighbor_velocities_mps={"upstream": 10.0 + random.random() * 4.0},
        radar_velocity_mps=11.0 + random.random() * 3.0,
        optical_velocity_mps=10.5 + random.random() * 3.0,
    )


async def run_mesh_simulation(
    *,
    node_count: int,
    topology: str,
    duration_seconds: int,
    seed: int,
    artifact_path: Path,
) -> MeshSimulationReport:
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive")
    graph = (
        CityGraph.grid(node_count)
        if topology == "grid"
        else CityGraph.arterial(node_count)
    )
    random = Random(seed)
    signers = {
        node_id: NodeSigner.from_seed(f"mesh:{seed}:{node_id}".encode())
        for node_id in graph.nodes
    }
    gossip = GossipMeshSimulator(
        graph, signers=signers, seed=seed, packet_drop_rate=0.04
    )
    engines = {
        node_id: HierarchicalAsiEngine(node_id=node_id, seed=seed + index)
        for index, node_id in enumerate(graph.nodes)
    }
    phases = {node_id: 2 for node_id in graph.nodes}
    state_roots: dict[str, str] = {}
    throughput = 0
    adaptive_delay = 0.0
    fixed_delay = 0.0
    spillback_events = 0
    aligned = 0
    delivered = 0
    dropped = 0
    latest_states: dict[str, MeshNodeState] = {}

    for second in range(duration_seconds):
        latest_states = {}
        for node_id in graph.nodes:
            decision_input = _decision_input(
                random, second=second, current_phase=phases[node_id]
            )
            decision = engines[node_id].decide(decision_input)
            phases[node_id] = decision.selected_phase
            queue_total = sum(lane.queue for lane in decision_input.lanes.values())
            fixed_delay += queue_total
            adaptive_delay += queue_total * decision.feeder_metering_factor * 0.88
            throughput += max(1, int((2.0 - decision.feeder_metering_factor) * 3.0))
            spillback_events += int(decision.spillback_prevented)
            if decision.corridor_offset_seconds is not None:
                offset_delta = (
                    abs(
                        decision_input.phase_elapsed_seconds
                        - decision.corridor_offset_seconds
                    )
                    % 90.0
                )
                circular_delta = min(offset_delta, 90.0 - offset_delta)
                aligned += int(circular_delta <= 9.0)
            pressure = min(queue_total / 160.0, 1.0)
            latest_states[node_id] = MeshNodeState(
                pressure,
                decision.fused_velocity_mps,
                decision.selected_phase,
            )
            state_payload: dict[str, JsonValue] = {
                "activePhase": decision.selected_phase,
                "nodeId": node_id,
                "queuePressure": round(pressure, 6),
                "second": second,
                "velocityMps": round(decision.fused_velocity_mps, 6),
            }
            state_roots[node_id] = compute_sha256_hex(canonical_json(state_payload))
        exchange = await gossip.exchange(
            latest_states, timestamp_us=(second + 1) * 1_000_000
        )
        delivered += exchange.delivered_packets
        dropped += exchange.dropped_packets

    corridors = gossip.discover_corridors(latest_states, minimum_nodes=2)
    tree = CorridorMerkleTree(
        tuple(
            CorridorMerkleLeaf(node_id, state_root)
            for node_id, state_root in state_roots.items()
        )
    )
    artifact = tree.artifact(corridor_id="QVET-CITY-MESH-001", epoch_index=0)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(
        json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8"
    )
    reduction = (
        0.0 if fixed_delay == 0.0 else (fixed_delay - adaptive_delay) / fixed_delay
    )
    opportunities = duration_seconds * node_count
    return MeshSimulationReport(
        node_count,
        duration_seconds,
        throughput,
        round(reduction * 100.0, 3),
        spillback_events,
        round((aligned / opportunities) * 100.0, 3),
        delivered,
        dropped,
        len(corridors),
        str(artifact_path),
    )


def benchmark_scalability(
    node_counts: tuple[int, ...], *, seed: int, iterations_per_node: int = 30
) -> tuple[ScalabilitySample, ...]:
    if not node_counts or any(count <= 0 for count in node_counts):
        raise ValueError("node counts must be positive")
    samples: list[ScalabilitySample] = []
    for node_count in node_counts:
        timings: list[float] = []
        started = perf_counter_ns()
        for node_index in range(node_count):
            engine = HierarchicalAsiEngine(
                node_id=f"NODE-{node_index + 1:03d}", seed=seed + node_index
            )
            random = Random(seed + node_index)
            for iteration in range(iterations_per_node):
                decision = engine.decide(
                    _decision_input(random, second=iteration + 1, current_phase=2)
                )
                timings.append(decision.local_compute_ms)
        wall_seconds = max((perf_counter_ns() - started) / 1_000_000_000.0, 1e-9)
        ordered = sorted(timings)
        p99 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.99))]
        samples.append(
            ScalabilitySample(
                node_count,
                round(fmean(timings), 6),
                round(p99, 6),
                round(len(timings) / wall_seconds, 2),
                p99 < 10.0,
            )
        )
    return tuple(samples)


def run_emergency_demo(route: tuple[str, ...]) -> tuple[dict[str, object], ...]:
    authority = PriorityTokenAuthority.from_seed(b"qvet-city-emergency-authority")
    token = authority.issue(
        vehicle_id="QVET-EV-001",
        route=route,
        issued_at_us=1_000_000,
        expires_at_us=60_000_000,
    )
    coordinator = EmergencyPreemptionCoordinator(
        trusted_authorities=(authority.public_key,)
    )
    events = [asdict(coordinator.activate(token, now_us=2_000_000))]
    events.extend(asdict(coordinator.advance(node_id)) for node_id in route)
    return tuple(events)
