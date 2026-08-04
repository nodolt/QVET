"""Build canonical intersection state from fused tracks and observed hardware state."""

from __future__ import annotations

from collections.abc import Mapping
from statistics import fmean

from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.health import NodeHealthV1
from qvet_demo.contracts.intersection_state import (
    HealthStateV1,
    IntersectionStateV1,
    LaneGroupStateV1,
    MovementStateV1,
    NeighborStateV1,
)
from qvet_demo.contracts.signal_plan import SignalPlanV1
from qvet_demo.contracts.track import TrackFrameV1


class IntersectionAggregator:
    def __init__(
        self,
        *,
        node_id: str,
        intersection_id: str,
        calibration_hash: str,
        map_hash: str,
        lane_storage_veh: Mapping[str, int],
        mean_vehicle_length_m: float = 6.0,
        queue_speed_threshold_mps: float = 2.0,
    ) -> None:
        if mean_vehicle_length_m <= 0.0 or queue_speed_threshold_mps < 0.0:
            raise ValueError("aggregation geometry and thresholds must be non-negative")
        self._node_id = node_id
        self._intersection_id = intersection_id
        self._calibration_hash = calibration_hash
        self._map_hash = map_hash
        self._storage = dict(lane_storage_veh)
        self._mean_vehicle_length_m = mean_vehicle_length_m
        self._queue_speed_threshold_mps = queue_speed_threshold_mps

    def aggregate(
        self,
        *,
        seq: int,
        ts_monotonic_ns: int,
        ts_utc_ns: int,
        track_frame: TrackFrameV1,
        signal_plan: SignalPlanV1,
        controller_feedback: ControllerFeedbackV1,
        node_health: NodeHealthV1,
        neighbors: tuple[NeighborStateV1, ...] = (),
        turning_ratios: Mapping[str, float] | None = None,
    ) -> IntersectionStateV1:
        ratios = turning_ratios or {}
        lane_ids = tuple(
            sorted(
                set(self._storage)
                | {movement.from_lane_group for movement in signal_plan.movements}
                | {movement.to_lane_group for movement in signal_plan.movements}
            )
        )
        sensing_valid = track_frame.valid and any(
            sensor.valid for sensor in node_health.sensors
        )
        lanes: list[LaneGroupStateV1] = []
        for lane_id in lane_ids:
            storage = self._storage.get(lane_id, 0)
            lane_tracks = tuple(
                track
                for track in track_frame.tracks
                if track.valid and track.lane_id == lane_id
            )
            if not sensing_valid:
                lanes.append(
                    LaneGroupStateV1(
                        lane_group_id=lane_id,
                        queue_veh=None,
                        queue_m=None,
                        occupancy=None,
                        mean_speed_mps=None,
                        arrival_rate_vps=None,
                        discharge_rate_vps=None,
                        storage_veh=storage,
                        downstream_fill_ratio=None,
                        age_ms=track_frame.age_ms,
                        confidence=0.0,
                        valid=False,
                    )
                )
                continue
            queue_count = sum(
                1
                for track in lane_tracks
                if track.speed_mps <= self._queue_speed_threshold_mps
                and (
                    track.distance_to_stopline_m is None
                    or track.distance_to_stopline_m >= 0.0
                )
            )
            mean_speed = fmean(track.speed_mps for track in lane_tracks) if lane_tracks else 0.0
            occupancy = min(len(lane_tracks) / storage, 1.0) if storage > 0 else 0.0
            confidence = min(
                (track.confidence for track in lane_tracks),
                default=track_frame.confidence,
            )
            lanes.append(
                LaneGroupStateV1(
                    lane_group_id=lane_id,
                    queue_veh=queue_count,
                    queue_m=queue_count * self._mean_vehicle_length_m,
                    occupancy=occupancy,
                    mean_speed_mps=mean_speed,
                    arrival_rate_vps=0.0,
                    discharge_rate_vps=0.0,
                    storage_veh=storage,
                    downstream_fill_ratio=occupancy,
                    age_ms=track_frame.age_ms,
                    confidence=confidence,
                    valid=True,
                )
            )
        lane_by_id = {lane.lane_group_id: lane for lane in lanes}
        movements: list[MovementStateV1] = []
        for movement in signal_plan.movements:
            receiver = lane_by_id.get(movement.to_lane_group)
            receiver_fill = None if receiver is None else receiver.downstream_fill_ratio
            ratio = ratios.get(movement.movement_id)
            movement_valid = ratio is not None and receiver_fill is not None
            movements.append(
                MovementStateV1(
                    movement_id=movement.movement_id,
                    from_lane_group=movement.from_lane_group,
                    to_lane_group=movement.to_lane_group,
                    turn_ratio=ratio if movement_valid else None,
                    receiver_fill_ratio=receiver_fill if movement_valid else None,
                    age_ms=track_frame.age_ms,
                    confidence=track_frame.confidence if movement_valid else 0.0,
                    valid=movement_valid,
                )
            )
        online = sum(sensor.valid for sensor in node_health.sensors)
        packet_loss = max(
            (sensor.packet_loss_ratio for sensor in node_health.sensors),
            default=0.0,
        )
        health = HealthStateV1(
            radars_online=online,
            radars_expected=len(node_health.sensors),
            sensor_packet_loss_ratio=packet_loss,
            clock_offset_us=node_health.clock_offset_us,
            clock_uncertainty_us=node_health.clock_uncertainty_us,
            edge_cpu_pct=node_health.edge_cpu_pct,
            edge_temp_c=node_health.edge_temp_c,
            age_ms=node_health.age_ms,
            confidence=node_health.confidence,
            valid=node_health.valid,
            degraded=node_health.degraded,
        )
        state_valid = sensing_valid and controller_feedback.valid and node_health.valid
        confidence = (
            min(track_frame.confidence, controller_feedback.confidence, node_health.confidence)
            if state_valid
            else 0.0
        )
        return IntersectionStateV1(
            node_id=self._node_id,
            intersection_id=self._intersection_id,
            seq=seq,
            ts_monotonic_ns=ts_monotonic_ns,
            ts_utc_ns=ts_utc_ns,
            state_age_ms=max(track_frame.age_ms, controller_feedback.age_ms, node_health.age_ms),
            confidence=confidence,
            valid=state_valid,
            calibration_hash=self._calibration_hash,
            map_hash=self._map_hash,
            controller=controller_feedback,
            lane_groups=tuple(lanes),
            movements=tuple(movements),
            neighbors=neighbors,
            health=health,
            constraints_ref=signal_plan.plan_hash,
        )
