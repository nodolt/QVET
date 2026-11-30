"""Bounded asynchronous planar tracking with independent sensor updates."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment

Array = NDArray[np.float64]
RADAR, LIDAR = 1, 2
_GATE = 9.21
_MAX_TRACKS = 256
_MAX_DETECTIONS = 128
_HORIZON_NS = 700_000_000
_H = np.eye(4)[:2]


@dataclass(frozen=True, slots=True)
class Detection:
    sensor: str
    east: float
    north: float
    sigma_m: float
    source: str
    # Signed range rate (positive receding), sigma, ENU sensor origin and
    # ENU velocity of the sensor origin, including the calibrated lever arm.
    range_rate: tuple[float, float, float, float, float, float] | None = None

    def __post_init__(self) -> None:
        if (
            self.sensor not in ("radar", "lidar")
            or not self.source
            or not all(map(isfinite, (self.east, self.north, self.sigma_m)))
            or not 0.05 <= self.sigma_m <= 20.0
        ):
            raise ValueError("invalid planar detection")
        if self.range_rate is not None and (
            self.sensor != "radar"
            or not all(map(isfinite, self.range_rate))
            or not 0.05 <= self.range_rate[1] <= 20
        ):
            raise ValueError("invalid measured radar range rate")

    @property
    def mask(self) -> int:
        return RADAR if self.sensor == "radar" else LIDAR


@dataclass(frozen=True, slots=True)
class TrackUpdate:
    track_id: int
    time_ns: int
    east: float
    north: float
    east_mps: float
    north_mps: float
    sigma_east_m: float
    sigma_north_m: float
    modalities: int
    measurement_modality: int
    coasting: bool
    source: str | None
    measured_range_rate_mps: float | None


@dataclass(slots=True)
class _Track:
    key: int
    state: Array
    covariance: Array
    observed_ns: int
    hits: int
    mask: int


class FusionTracker:
    def __init__(self) -> None:
        self._tracks: list[_Track] = []
        self._time: int | None = None
        self._next_id = 1

    def advance(self, time_ns: int, detections: list[Detection]) -> list[TrackUpdate]:
        """Process one independent sensor event in capture-time order."""
        if (
            type(time_ns) is not int
            or not 0 < time_ns < 2**63
            or (self._time is not None and time_ns < self._time)
            or len(detections) > _MAX_DETECTIONS
            or len({d.sensor for d in detections}) > 1
        ):
            raise ValueError("invalid or unordered sensor event")
        dt = 0.0 if self._time is None else (time_ns - self._time) / 1e9
        self._time = time_ns
        self._tracks = [
            track
            for track in self._tracks
            if time_ns - track.observed_ns
            <= (_HORIZON_NS if track.hits >= 2 else 420_000_000)
        ]
        transition = np.eye(4)
        transition[:2, 2:] = np.eye(2) * dt
        acceleration = np.vstack((np.eye(2) * (dt**2 / 2), np.eye(2) * dt))
        process = 4.0 * acceleration @ acceleration.T
        for track in self._tracks:
            track.state = transition @ track.state
            track.covariance = transition @ track.covariance @ transition.T + process
        used: set[int] = set()
        updated: dict[int, Detection] = {}
        n, m = len(self._tracks), len(detections)
        if n and m:
            points = np.array([(d.east, d.north) for d in detections])
            variances = np.array([d.sigma_m**2 for d in detections])
            covariance = np.stack([t.covariance[:2, :2] for t in self._tracks])
            prediction = np.stack([t.state[:2] for t in self._tracks])
            errors = points[None, :, :] - prediction[:, None, :]
            innovation = covariance[:, None, :, :] + variances[
                None, :, None, None
            ] * np.eye(2)
            d2 = np.einsum(
                "nmi,nmi->nm",
                errors,
                np.linalg.solve(innovation, errors[..., None])[..., 0],
            )
            physical = np.linalg.norm(errors, axis=2) <= 4.0
            cost = np.where(
                (d2 < _GATE) & physical,
                d2 + 0.1 * np.log(np.linalg.det(innovation)),
                np.inf,
            )
            rows, cols = linear_sum_assignment(
                np.concatenate((cost, np.full((n, n), 11.0)), axis=1)
            )
            for row, col in zip(rows, cols, strict=True):
                if col >= m:
                    continue
                track, detection = self._tracks[row], detections[col]
                _update(track, _H, points[col], np.eye(2) * variances[col])
                track.hits += 1
                track.mask |= detection.mask
                track.observed_ns = time_ns
                used.add(col)
                updated[track.key] = detection
        for col, detection in enumerate(detections):
            if col in used or len(self._tracks) >= _MAX_TRACKS:
                continue
            track = _Track(
                self._next_id,
                np.array([detection.east, detection.north, 0.0, 0.0]),
                np.diag([detection.sigma_m**2, detection.sigma_m**2, 25.0, 25.0]),
                time_ns,
                1,
                detection.mask,
            )
            self._tracks.append(track)
            updated[track.key] = detection
            self._next_id += 1
        output = []
        for track in self._tracks:
            detection_or_none = updated.get(track.key)
            rate = _doppler(track, detection_or_none)
            if track.hits >= 2:
                output.append(
                    TrackUpdate(
                        track.key,
                        time_ns,
                        *(float(x) for x in track.state),
                        float(np.sqrt(track.covariance[0, 0])),
                        float(np.sqrt(track.covariance[1, 1])),
                        track.mask,
                        detection_or_none.mask if detection_or_none else 0,
                        detection_or_none is None,
                        detection_or_none.source if detection_or_none else None,
                        rate,
                    )
                )
        return output


def _update(track: _Track, h: Array, observation: Array, noise: Array) -> None:
    innovation = h @ track.covariance @ h.T + noise
    gain = np.linalg.solve(innovation, h @ track.covariance).T
    track.state += gain @ (observation - h @ track.state)
    residual = np.eye(4) - gain @ h
    track.covariance = residual @ track.covariance @ residual.T + gain @ noise @ gain.T


def _doppler(track: _Track, detection: Detection | None) -> float | None:
    if detection is None or detection.range_rate is None:
        return None
    rate, sigma, origin_e, origin_n, ego_e, ego_n = detection.range_rate
    east, north = detection.east - origin_e, detection.north - origin_n
    distance = hypot(east, north)
    if distance < 1.0:
        return None
    e, n = east / distance, north / distance
    h = np.array([[0.0, 0.0, e, n]])
    measured = rate + ego_e * e + ego_n * n
    residual = measured - float((h @ track.state)[0])
    variance = float((h @ track.covariance @ h.T)[0, 0]) + sigma**2
    if residual**2 > _GATE * variance:
        return None
    _update(track, h, np.array([measured]), np.array([[sigma**2]]))
    return rate
