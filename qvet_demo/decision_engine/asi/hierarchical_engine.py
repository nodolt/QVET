"""Four-tier decentralized traffic decision pipeline for one edge node."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from time import perf_counter_ns

from qvet_demo.decision_engine.coordinated_max_pressure import (
    CoordinatedMaxPressureController,
    LaneState,
    Movement,
    PhasePlan,
)
from qvet_demo.decision_engine.green_wave import GreenWaveCoordinator, PlatoonPrediction


@dataclass(frozen=True, slots=True)
class IntersectionDecisionInput:
    now_ms: int
    last_heartbeat_ms: int
    current_phase: int
    phase_elapsed_seconds: float
    lanes: Mapping[str, LaneState]
    neighbor_pressures: Mapping[str, float] | None = None
    neighbor_velocities_mps: Mapping[str, float] | None = None
    radar_velocity_mps: float = 0.0
    optical_velocity_mps: float = 0.0


@dataclass(frozen=True, slots=True)
class HierarchicalDecision:
    node_id: str
    selected_phase: int
    mode: str
    tier_count: int
    fused_velocity_mps: float
    corridor_offset_seconds: float | None
    feeder_metering_factor: float
    spillback_prevented: bool
    local_compute_ms: float
    reason: str


class HierarchicalAsiEngine:
    """Execute local safety first, then edge, corridor, and macro decisions."""

    def __init__(self, *, node_id: str, seed: int) -> None:
        if not node_id:
            raise ValueError("node_id must not be empty")
        self._node_id = node_id
        self._seed = seed
        self._pressure = CoordinatedMaxPressureController()
        self._green_wave = GreenWaveCoordinator(cycle_seconds=90.0)

    def decide(self, decision_input: IntersectionDecisionInput) -> HierarchicalDecision:
        started = perf_counter_ns()
        if decision_input.now_ms - decision_input.last_heartbeat_ms > 500:
            return self._result(
                started,
                selected_phase=decision_input.current_phase,
                mode="cabinet_fallback",
                fused_velocity_mps=0.0,
                corridor_offset_seconds=None,
                feeder_metering_factor=1.0,
                spillback_prevented=False,
                reason="500 ms edge heartbeat watchdog released control",
            )

        required = {"north_in", "north_out", "east_in", "east_out"}
        if not required.issubset(decision_input.lanes):
            missing = ",".join(sorted(required - set(decision_input.lanes)))
            raise ValueError(f"decision input is missing required lanes: {missing}")

        fused_velocity = self._fuse_velocity(
            decision_input.radar_velocity_mps,
            decision_input.optical_velocity_mps,
        )
        phases = (
            PhasePlan(2, (Movement("north_in", "north_out", 1.0),)),
            PhasePlan(4, (Movement("east_in", "east_out", 1.0),)),
        )
        allowed = {2: frozenset({2, 4}), 4: frozenset({2, 4})}
        bias: dict[int, float] = {}
        corridor_offset: float | None = None
        neighbor_velocities = decision_input.neighbor_velocities_mps or {}
        if neighbor_velocities:
            mean_neighbor_velocity = sum(neighbor_velocities.values()) / len(
                neighbor_velocities
            )
            window = self._green_wave.progression_window(
                PlatoonPrediction(
                    min(neighbor_velocities),
                    self._node_id,
                    0.0,
                    120.0,
                    max((mean_neighbor_velocity + fused_velocity) / 2.0, 2.0),
                    12,
                ),
                window_seconds=18.0,
            )
            corridor_offset = window.target_offset_seconds
            bias[2] = self._green_wave.phase_bias(
                phase_offset_seconds=decision_input.phase_elapsed_seconds,
                window=window,
                platoon_size=12,
            )

        pressure_decision = self._pressure.select_phase(
            phases=phases,
            lanes=decision_input.lanes,
            current_phase=decision_input.current_phase,
            allowed_transitions=allowed,
            coordination_bias=bias,
        )
        peak_receiver = max(
            decision_input.lanes["north_out"].occupancy,
            decision_input.lanes["east_out"].occupancy,
        )
        spillback_prevented = peak_receiver > 0.85
        feeder_metering = max(0.2, 1.0 - max(peak_receiver - 0.85, 0.0) * 4.0)

        selected = pressure_decision.selected_phase
        if (
            selected != decision_input.current_phase
            and decision_input.phase_elapsed_seconds < 7.0
        ):
            selected = decision_input.current_phase

        return self._result(
            started,
            selected_phase=selected,
            mode="decentralized_coordination",
            fused_velocity_mps=fused_velocity,
            corridor_offset_seconds=corridor_offset,
            feeder_metering_factor=feeder_metering,
            spillback_prevented=spillback_prevented,
            reason="four-tier safety, edge pressure, mesh progression, and macro balancing",
        )

    @staticmethod
    def _fuse_velocity(radar: float, optical: float) -> float:
        if radar < 0.0 or optical < 0.0:
            raise ValueError("sensor velocities must be non-negative")
        if optical == 0.0:
            return radar
        if radar == 0.0:
            return optical
        return radar * 0.7 + optical * 0.3

    def _result(
        self,
        started_ns: int,
        *,
        selected_phase: int,
        mode: str,
        fused_velocity_mps: float,
        corridor_offset_seconds: float | None,
        feeder_metering_factor: float,
        spillback_prevented: bool,
        reason: str,
    ) -> HierarchicalDecision:
        elapsed_ms = (perf_counter_ns() - started_ns) / 1_000_000.0
        return HierarchicalDecision(
            self._node_id,
            selected_phase,
            mode,
            4,
            fused_velocity_mps,
            corridor_offset_seconds,
            feeder_metering_factor,
            spillback_prevented,
            elapsed_ms,
            reason,
        )
