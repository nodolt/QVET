"""SUMO extraction into the exact field observation consumed by Quantum Verse."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.intersection_state import (
    HealthStateV1,
    IntersectionStateV1,
    LaneGroupStateV1,
    MovementStateV1,
)
from qvet_demo.contracts.signal_plan import SignalPlanV1


@dataclass(frozen=True, slots=True)
class SumoLaneObservation:
    lane_group_id: str
    queue_veh: int
    queue_m: float
    occupancy: float
    mean_speed_mps: float
    arrival_rate_vps: float
    discharge_rate_vps: float
    storage_veh: int
    downstream_fill_ratio: float
    confidence: float = 1.0


class SumoStateExtractor:
    def __init__(self, node_id: str, intersection_id: str) -> None:
        if not node_id or not intersection_id:
            raise ValueError("SUMO extractor identities must not be empty")
        self._node_id = node_id
        self._intersection_id = intersection_id

    def extract(
        self,
        *,
        seq: int,
        ts_monotonic_ns: int,
        ts_utc_ns: int,
        lanes: tuple[SumoLaneObservation, ...],
        signal_plan: SignalPlanV1,
        controller_feedback: ControllerFeedbackV1,
    ) -> IntersectionStateV1:
        canonical_lanes = tuple(
            LaneGroupStateV1(
                lane_group_id=lane.lane_group_id,
                queue_veh=lane.queue_veh,
                queue_m=lane.queue_m,
                occupancy=lane.occupancy,
                mean_speed_mps=lane.mean_speed_mps,
                arrival_rate_vps=lane.arrival_rate_vps,
                discharge_rate_vps=lane.discharge_rate_vps,
                storage_veh=lane.storage_veh,
                downstream_fill_ratio=lane.downstream_fill_ratio,
                age_ms=0,
                confidence=lane.confidence,
                valid=True,
            )
            for lane in lanes
        )
        lane_by_id = {lane.lane_group_id: lane for lane in canonical_lanes}
        movements = tuple(
            MovementStateV1(
                movement_id=movement.movement_id,
                from_lane_group=movement.from_lane_group,
                to_lane_group=movement.to_lane_group,
                turn_ratio=1.0,
                receiver_fill_ratio=lane_by_id.get(
                    movement.to_lane_group,
                    lane_by_id[movement.from_lane_group],
                ).downstream_fill_ratio,
                age_ms=0,
                confidence=1.0,
                valid=True,
            )
            for movement in signal_plan.movements
        )
        return IntersectionStateV1(
            node_id=self._node_id,
            intersection_id=self._intersection_id,
            seq=seq,
            ts_monotonic_ns=ts_monotonic_ns,
            ts_utc_ns=ts_utc_ns,
            state_age_ms=0,
            confidence=1.0,
            valid=True,
            calibration_hash="simulation:none",
            map_hash=signal_plan.plan_hash,
            controller=controller_feedback,
            lane_groups=canonical_lanes,
            movements=movements,
            neighbors=(),
            health=HealthStateV1(
                radars_online=0,
                radars_expected=0,
                sensor_packet_loss_ratio=0.0,
                clock_offset_us=0,
                clock_uncertainty_us=0,
                edge_cpu_pct=0.0,
                edge_temp_c=0.0,
                age_ms=0,
                confidence=1.0,
                valid=True,
                degraded=False,
            ),
            constraints_ref=signal_plan.plan_hash,
        )
