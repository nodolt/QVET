"""Extended Kalman tracking with CV and CTRV prediction models."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, cos, hypot, sin

import numpy as np
from numpy.typing import NDArray

from qvet_demo.perception.radar.models import (
    RadarCluster,
    TrackedObject,
    TrackLifecycle,
)

FloatMatrix = NDArray[np.float64]


class MotionModel(str, Enum):
    CONSTANT_VELOCITY = "cv"
    CONSTANT_TURN_RATE_VELOCITY = "ctrv"


@dataclass(slots=True)
class _Track:
    track_id: int
    state: FloatMatrix
    covariance: FloatMatrix
    lifecycle: TrackLifecycle
    hits: int
    misses: int
    last_update_us: int


class MultiObjectTracker:
    def __init__(
        self,
        *,
        confirmation_hits: int = 3,
        maximum_misses: int = 3,
        association_gate_meters: float = 4.0,
        motion_model: MotionModel = MotionModel.CONSTANT_VELOCITY,
        process_noise: float = 0.8,
        measurement_noise: float = 1.5,
        turn_rate_radians_per_second: float = 0.0,
    ) -> None:
        if (
            confirmation_hits <= 0
            or maximum_misses < 0
            or association_gate_meters <= 0.0
        ):
            raise ValueError("invalid tracker lifecycle configuration")
        self._confirmation_hits = confirmation_hits
        self._maximum_misses = maximum_misses
        self._association_gate = association_gate_meters
        self._motion_model = motion_model
        self._process_noise = process_noise
        self._measurement_noise = measurement_noise
        self._turn_rate = turn_rate_radians_per_second
        self._tracks: dict[int, _Track] = {}
        self._next_track_id = 1

    def _transition(self, elapsed_seconds: float) -> FloatMatrix:
        if (
            self._motion_model == MotionModel.CONSTANT_VELOCITY
            or abs(self._turn_rate) < 1e-9
        ):
            return np.array(
                [
                    [1.0, 0.0, elapsed_seconds, 0.0],
                    [0.0, 1.0, 0.0, elapsed_seconds],
                    [0.0, 0.0, 1.0, 0.0],
                    [0.0, 0.0, 0.0, 1.0],
                ],
                dtype=np.float64,
            )
        angle = self._turn_rate * elapsed_seconds
        sine = sin(angle)
        cosine = cos(angle)
        return np.array(
            [
                [1.0, 0.0, sine / self._turn_rate, -(1.0 - cosine) / self._turn_rate],
                [0.0, 1.0, (1.0 - cosine) / self._turn_rate, sine / self._turn_rate],
                [0.0, 0.0, cosine, -sine],
                [0.0, 0.0, sine, cosine],
            ],
            dtype=np.float64,
        )

    def _predict(self, track: _Track, timestamp_us: int) -> None:
        elapsed = max((timestamp_us - track.last_update_us) / 1_000_000.0, 0.0)
        transition = self._transition(elapsed)
        process = np.eye(4, dtype=np.float64) * self._process_noise * max(elapsed, 1e-3)
        track.state = transition @ track.state
        track.covariance = transition @ track.covariance @ transition.T + process

    def _measurement(self, cluster: RadarCluster) -> FloatMatrix:
        bearing = atan2(cluster.centroid_y, cluster.centroid_x)
        return np.array(
            [
                cluster.centroid_x,
                cluster.centroid_y,
                cluster.radial_velocity_mps * cos(bearing),
                cluster.radial_velocity_mps * sin(bearing),
            ],
            dtype=np.float64,
        )

    def _correct(self, track: _Track, cluster: RadarCluster, timestamp_us: int) -> None:
        measurement = self._measurement(cluster)
        observation = np.eye(4, dtype=np.float64)
        noise = np.eye(4, dtype=np.float64) * self._measurement_noise
        innovation = measurement - observation @ track.state
        innovation_covariance = observation @ track.covariance @ observation.T + noise
        gain = track.covariance @ observation.T @ np.linalg.inv(innovation_covariance)
        track.state = track.state + gain @ innovation
        identity = np.eye(4, dtype=np.float64)
        track.covariance = (identity - gain @ observation) @ track.covariance
        track.hits += 1
        track.misses = 0
        track.last_update_us = timestamp_us
        track.lifecycle = (
            TrackLifecycle.CONFIRMED
            if track.hits >= self._confirmation_hits
            else TrackLifecycle.TENTATIVE
        )

    def _spawn(self, cluster: RadarCluster, timestamp_us: int) -> None:
        state = self._measurement(cluster)
        self._tracks[self._next_track_id] = _Track(
            track_id=self._next_track_id,
            state=state,
            covariance=np.eye(4, dtype=np.float64) * 4.0,
            lifecycle=(
                TrackLifecycle.CONFIRMED
                if self._confirmation_hits <= 1
                else TrackLifecycle.TENTATIVE
            ),
            hits=1,
            misses=0,
            last_update_us=timestamp_us,
        )
        self._next_track_id += 1

    def update(
        self,
        clusters: tuple[RadarCluster, ...],
        *,
        timestamp_us: int,
    ) -> tuple[TrackedObject, ...]:
        if timestamp_us < 0:
            raise ValueError("timestamp_us must be non-negative")
        for track in self._tracks.values():
            self._predict(track, timestamp_us)

        candidates: list[tuple[float, int, int]] = []
        for track_id, track in self._tracks.items():
            for cluster_index, cluster in enumerate(clusters):
                distance = hypot(
                    track.state[0] - cluster.centroid_x,
                    track.state[1] - cluster.centroid_y,
                )
                if distance <= self._association_gate:
                    candidates.append((distance, track_id, cluster_index))
        candidates.sort()

        matched_tracks: set[int] = set()
        matched_clusters: set[int] = set()
        for _, track_id, cluster_index in candidates:
            if track_id in matched_tracks or cluster_index in matched_clusters:
                continue
            self._correct(self._tracks[track_id], clusters[cluster_index], timestamp_us)
            matched_tracks.add(track_id)
            matched_clusters.add(cluster_index)

        for track_id, track in tuple(self._tracks.items()):
            if track_id in matched_tracks:
                continue
            track.misses += 1
            track.last_update_us = timestamp_us
            if track.misses > self._maximum_misses:
                track.lifecycle = TrackLifecycle.DELETED
                del self._tracks[track_id]
            else:
                track.lifecycle = TrackLifecycle.COASTED

        for cluster_index, cluster in enumerate(clusters):
            if cluster_index not in matched_clusters:
                self._spawn(cluster, timestamp_us)

        return tuple(
            self._snapshot(track)
            for track in sorted(self._tracks.values(), key=lambda item: item.track_id)
        )

    @staticmethod
    def _snapshot(track: _Track) -> TrackedObject:
        return TrackedObject(
            track_id=track.track_id,
            x=float(track.state[0]),
            y=float(track.state[1]),
            vx=float(track.state[2]),
            vy=float(track.state[3]),
            covariance=tuple(
                tuple(float(value) for value in row) for row in track.covariance
            ),
            lifecycle=track.lifecycle,
            hits=track.hits,
            misses=track.misses,
            last_update_us=track.last_update_us,
        )
