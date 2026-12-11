"""Bounded shadow evidence for query voxels in a shared local metric frame."""

from __future__ import annotations

import struct
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray

F64 = NDArray[np.float64]
U8 = NDArray[np.uint8]
_HEADER = struct.Struct("<8sII")
_MAGIC = b"QVETRAY1"
MAX_RAYS = 200_000
MAX_TARGETS = 256
MAX_PAIRS = 2_000_000
MIN_RANGE_M = 0.3
MAX_RANGE_M = 80.0
MAX_COORD_M = 100_000.0


class RayState(IntEnum):
    UNOBSERVED = 0
    LIDAR_HIT = 1
    LIDAR_CROSSING = 2
    LIDAR_OCCLUDED = 3
    RADAR_HIT = 4
    UNCERTAIN = 5


def _bounds(rays: int, targets: int) -> None:
    if (
        not 0 <= rays <= MAX_RAYS
        or not 1 <= targets <= MAX_TARGETS
        or rays * targets > MAX_PAIRS
    ):
        raise ValueError("ray batch exceeds work limits")


def _validate(rays: F64, targets: F64) -> None:
    if (
        rays.ndim != 2
        or rays.shape[1] != 7
        or targets.ndim != 2
        or targets.shape[1] != 7
    ):
        raise ValueError("expected seven-column ray and target arrays")
    _bounds(len(rays), len(targets))
    guard = targets[:, 6:7]
    if (
        not np.isfinite(targets).all()
        or (np.abs(targets[:, :6]) > MAX_COORD_M).any()
        or (guard < 0).any()
        or (targets[:, 3:6] - targets[:, :3] <= 2 * guard).any()
    ):
        raise ValueError("invalid guarded target")


def encode_batch(rays: F64, targets: F64) -> bytes:
    """Wire order: targets then rays, row-major little-endian float64."""
    _validate(rays, targets)
    return (
        _HEADER.pack(_MAGIC, len(rays), len(targets))
        + targets.astype("<f8", copy=False).tobytes()
        + rays.astype("<f8", copy=False).tobytes()
    )


def decode_batch(payload: bytes) -> tuple[F64, F64]:
    if len(payload) < _HEADER.size:
        raise ValueError("truncated ray header")
    magic, rays, targets = _HEADER.unpack_from(payload)
    _bounds(rays, targets)
    if magic != _MAGIC or len(payload) != _HEADER.size + 56 * (rays + targets):
        raise ValueError("invalid ray batch framing")
    rows = np.frombuffer(payload, dtype="<f8", offset=_HEADER.size).reshape(-1, 7)
    observations, boxes = rows[targets:], rows[:targets]
    _validate(observations, boxes)
    return observations, boxes


def classify(rays: F64, targets: F64) -> U8:
    """Classify each paired ray and box. A crossing is not whole-voxel clearance.

    Inputs are origin XYZ, measured return XYZ, modality (0 unqualified,
    1 LiDAR, 2 radar). Boxes hold min XYZ, max XYZ and an uncertainty guard
    in metres. Qualified input requires upstream timing and calibration checks.
    """
    _validate(rays, targets)
    coordinates = rays[:, :6]
    finite = (np.isfinite(coordinates) & (np.abs(coordinates) <= MAX_COORD_M)).all(
        axis=1
    )
    origin, end = np.split(np.where(finite[:, None], coordinates, 0.0), 2, axis=1)
    delta = end - origin
    length = np.sqrt(np.sum(delta * delta, axis=1))
    modality = rays[:, 6]
    valid = finite & (length >= MIN_RANGE_M) & (length <= MAX_RANGE_M)
    lidar, radar = modality == 1, modality == 2
    moving = delta != 0
    out = np.zeros((len(rays), len(targets)), dtype=np.uint8)
    for i, box in enumerate(targets):
        low, high, guard = box[:3], box[3:6], box[6]
        inner_low, inner_high = low + guard, high - guard
        origin_inside = ((origin >= low) & (origin < high)).all(axis=1)
        end_in_guard = ((end >= low - guard) & (end < high + guard)).all(axis=1)
        hit = ((end >= inner_low) & (end < inner_high)).all(axis=1)
        l = np.divide(inner_low - origin, delta, out=np.zeros_like(delta), where=moving)
        h = np.divide(
            inner_high - origin, delta, out=np.zeros_like(delta), where=moving
        )
        entry = np.max(np.where(moving, np.minimum(l, h), -np.inf), axis=1)
        exit = np.min(np.where(moving, np.maximum(l, h), np.inf), axis=1)
        aligned = (moving | ((origin > inner_low) & (origin < inner_high))).all(axis=1)
        passes = aligned & (entry >= 0.0) & (exit > entry) & ~origin_inside
        with np.errstate(invalid="ignore"):
            crossing = passes & (exit * length < length - guard) & ~end_in_guard
            occluded = (
                passes
                & (entry * length > length + guard)
                & (entry * length <= MAX_RANGE_M)
                & ~end_in_guard
            )
        out[valid & lidar & crossing, i] = RayState.LIDAR_CROSSING
        out[valid & lidar & occluded, i] = RayState.LIDAR_OCCLUDED
        out[valid & (lidar | radar) & end_in_guard & ~hit, i] = RayState.UNCERTAIN
        out[valid & lidar & hit, i] = RayState.LIDAR_HIT
        out[valid & radar & hit, i] = RayState.RADAR_HIT
        out[~valid | ((modality != 0) & ~lidar & ~radar), i] = RayState.UNCERTAIN
    return out
