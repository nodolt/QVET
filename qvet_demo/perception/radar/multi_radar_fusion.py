"""Deterministic track-to-track fusion for overlapping radar sectors."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import inf

from qvet_demo.contracts.radar import RadarCalibrationV1
from qvet_demo.contracts.track import TrackFrameV1, TrackV1


@dataclass(slots=True)
class _GlobalTrack:
    track: TrackV1
    last_seen_ns: int


def _transform_track(track: TrackV1, calibration: RadarCalibrationV1) -> TrackV1:
    matrix = calibration.transform_sensor_to_intersection
    x = matrix[0][0] * track.x_m + matrix[0][1] * track.y_m + matrix[0][2] * track.z_m + matrix[0][3]
    y = matrix[1][0] * track.x_m + matrix[1][1] * track.y_m + matrix[1][2] * track.z_m + matrix[1][3]
    z = matrix[2][0] * track.x_m + matrix[2][1] * track.y_m + matrix[2][2] * track.z_m + matrix[2][3]
    vx = matrix[0][0] * track.vx_mps + matrix[0][1] * track.vy_mps
    vy = matrix[1][0] * track.vx_mps + matrix[1][1] * track.vy_mps
    c00, c01, c10, c11 = track.position_covariance
    r00, r01 = matrix[0][0], matrix[0][1]
    r10, r11 = matrix[1][0], matrix[1][1]
    covariance = (
        r00 * (c00 * r00 + c01 * r01) + r01 * (c10 * r00 + c11 * r01),
        r00 * (c00 * r10 + c01 * r11) + r01 * (c10 * r10 + c11 * r11),
        r10 * (c00 * r00 + c01 * r01) + r11 * (c10 * r00 + c11 * r01),
        r10 * (c00 * r10 + c01 * r11) + r11 * (c10 * r10 + c11 * r11),
    )
    return replace(
        track,
        x_m=x,
        y_m=y,
        z_m=z,
        vx_mps=vx,
        vy_mps=vy,
        position_covariance=covariance,
        source_mask=(calibration.sensor_id,),
    )


def _predict(track: TrackV1, at_ns: int) -> TrackV1:
    delta_s = max(at_ns - track.ts_monotonic_ns, 0) / 1_000_000_000.0
    return replace(
        track,
        x_m=track.x_m + track.vx_mps * delta_s,
        y_m=track.y_m + track.vy_mps * delta_s,
        age_ms=max(at_ns - track.ts_monotonic_ns, 0) // 1_000_000,
    )


def _mahalanobis_squared(left: TrackV1, right: TrackV1) -> float:
    l00, l01, l10, l11 = left.position_covariance
    r00, r01, r10, r11 = right.position_covariance
    c00 = l00 + r00
    c01 = l01 + r01
    c10 = l10 + r10
    c11 = l11 + r11
    determinant = c00 * c11 - c01 * c10
    if determinant <= 1e-12:
        return inf
    inverse00 = c11 / determinant
    inverse01 = -c01 / determinant
    inverse10 = -c10 / determinant
    inverse11 = c00 / determinant
    dx = left.x_m - right.x_m
    dy = left.y_m - right.y_m
    return dx * (inverse00 * dx + inverse01 * dy) + dy * (
        inverse10 * dx + inverse11 * dy
    )


def _hungarian(costs: list[list[float]]) -> tuple[tuple[int, int], ...]:
    if not costs or not costs[0]:
        return ()
    rows = len(costs)
    columns = len(costs[0])
    size = max(rows, columns)
    finite_costs = [cost for row in costs for cost in row if cost != inf]
    padding = max(finite_costs, default=1.0) + 1_000_000.0
    matrix = [
        [costs[row][column] if row < rows and column < columns else padding for column in range(size)]
        for row in range(size)
    ]
    u = [0.0] * (size + 1)
    v = [0.0] * (size + 1)
    matching = [0] * (size + 1)
    path = [0] * (size + 1)
    for row in range(1, size + 1):
        matching[0] = row
        minimum = [inf] * (size + 1)
        used = [False] * (size + 1)
        column0 = 0
        while True:
            used[column0] = True
            row0 = matching[column0]
            delta = inf
            column1 = 0
            for column in range(1, size + 1):
                if used[column]:
                    continue
                current = matrix[row0 - 1][column - 1] - u[row0] - v[column]
                if current < minimum[column]:
                    minimum[column] = current
                    path[column] = column0
                if minimum[column] < delta:
                    delta = minimum[column]
                    column1 = column
            for column in range(size + 1):
                if used[column]:
                    u[matching[column]] += delta
                    v[column] -= delta
                else:
                    minimum[column] -= delta
            column0 = column1
            if matching[column0] == 0:
                break
        while True:
            column1 = path[column0]
            matching[column0] = matching[column1]
            column0 = column1
            if column0 == 0:
                break
    pairs = []
    for column in range(1, size + 1):
        row = matching[column] - 1
        actual_column = column - 1
        if row < rows and actual_column < columns:
            pairs.append((row, actual_column))
    return tuple(sorted(pairs))


class MultiRadarFusion:
    def __init__(self, *, mahalanobis_gate: float = 9.21, maximum_track_age_ms: int = 500) -> None:
        if mahalanobis_gate <= 0.0 or maximum_track_age_ms <= 0:
            raise ValueError("fusion gates must be positive")
        self._gate = mahalanobis_gate
        self._maximum_age_ns = maximum_track_age_ms * 1_000_000
        self._next_id = 1
        self._tracks: dict[str, _GlobalTrack] = {}
        self._frame_seq = 0

    def fuse(
        self,
        frames: tuple[TrackFrameV1, ...],
        calibrations: tuple[RadarCalibrationV1, ...],
        *,
        fusion_monotonic_ns: int,
        fusion_utc_ns: int,
    ) -> TrackFrameV1:
        calibration_by_sensor = {item.sensor_id: item for item in calibrations}
        self._tracks = {
            track_id: state
            for track_id, state in self._tracks.items()
            if fusion_monotonic_ns - state.last_seen_ns <= self._maximum_age_ns
        }
        observed_ids: set[str] = set()
        active_sensors: set[str] = set()
        for frame in sorted(frames, key=lambda item: item.source_ids):
            for sensor_id in frame.source_ids:
                active_sensors.add(sensor_id)
            if not frame.valid:
                continue
            sensor_id = frame.source_ids[0] if len(frame.source_ids) == 1 else ""
            calibration = calibration_by_sensor.get(sensor_id)
            if calibration is None:
                raise KeyError(f"missing radar calibration: {sensor_id}")
            measurements = tuple(
                _predict(_transform_track(track, calibration), fusion_monotonic_ns)
                for track in frame.tracks
                if track.valid
            )
            global_ids = tuple(sorted(self._tracks))
            predicted = tuple(
                _predict(self._tracks[track_id].track, fusion_monotonic_ns)
                for track_id in global_ids
            )
            costs = [
                [_mahalanobis_squared(measurement, candidate) for candidate in predicted]
                for measurement in measurements
            ]
            assigned_measurements: set[int] = set()
            for measurement_index, global_index in _hungarian(costs):
                if costs[measurement_index][global_index] > self._gate:
                    continue
                track_id = global_ids[global_index]
                self._update(track_id, measurements[measurement_index], fusion_monotonic_ns, fusion_utc_ns)
                assigned_measurements.add(measurement_index)
                observed_ids.add(track_id)
            for index, measurement in enumerate(measurements):
                if index in assigned_measurements:
                    continue
                track_id = f"QVET-T-{self._next_id:08d}"
                self._next_id += 1
                self._tracks[track_id] = _GlobalTrack(
                    replace(
                        measurement,
                        track_id=track_id,
                        ts_monotonic_ns=fusion_monotonic_ns,
                        ts_utc_ns=fusion_utc_ns,
                        age_ms=0,
                    ),
                    fusion_monotonic_ns,
                )
                observed_ids.add(track_id)
        self._frame_seq += 1
        output = tuple(
            replace(
                _predict(state.track, fusion_monotonic_ns),
                ts_utc_ns=fusion_utc_ns,
                confidence=(state.track.confidence if track_id in observed_ids else state.track.confidence * 0.8),
            )
            for track_id, state in sorted(self._tracks.items())
        )
        confidence = min((track.confidence for track in output), default=0.0)
        return TrackFrameV1(
            node_id=frames[0].node_id if frames else "QVET-NODE-UNKNOWN",
            frame_seq=self._frame_seq,
            ts_monotonic_ns=fusion_monotonic_ns,
            ts_utc_ns=fusion_utc_ns,
            age_ms=0,
            confidence=confidence,
            valid=bool(output),
            tracks=output,
            source_ids=tuple(sorted(active_sensors)),
        )

    def _update(self, track_id: str, measurement: TrackV1, now_ns: int, utc_ns: int) -> None:
        current = _predict(self._tracks[track_id].track, now_ns)
        first_weight = max(current.confidence, 0.01)
        second_weight = max(measurement.confidence, 0.01)
        total = first_weight + second_weight
        covariance = tuple(
            (left * first_weight + right * second_weight) / total
            for left, right in zip(current.position_covariance, measurement.position_covariance)
        )
        self._tracks[track_id] = _GlobalTrack(
            replace(
                current,
                ts_monotonic_ns=now_ns,
                ts_utc_ns=utc_ns,
                age_ms=0,
                confidence=max(current.confidence, measurement.confidence),
                x_m=(current.x_m * first_weight + measurement.x_m * second_weight) / total,
                y_m=(current.y_m * first_weight + measurement.y_m * second_weight) / total,
                z_m=(current.z_m * first_weight + measurement.z_m * second_weight) / total,
                vx_mps=(current.vx_mps * first_weight + measurement.vx_mps * second_weight) / total,
                vy_mps=(current.vy_mps * first_weight + measurement.vy_mps * second_weight) / total,
                position_covariance=covariance,
                source_mask=tuple(sorted(set(current.source_mask + measurement.source_mask))),
                lane_id=measurement.lane_id or current.lane_id,
                approach_id=measurement.approach_id or current.approach_id,
                distance_to_stopline_m=(
                    measurement.distance_to_stopline_m
                    if measurement.distance_to_stopline_m is not None
                    else current.distance_to_stopline_m
                ),
            ),
            now_ns,
        )
