"""Research-only planar sensor-origin velocity from alternating radar chirps."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.fft import irfft, next_fast_len, rfft
from scipy.ndimage import gaussian_filter

Floats = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class DopplerVelocity:
    velocity_xy_mps: tuple[float, float]
    supported_beams: int
    inlier_beams: int
    residual_mps: float


def estimate_sensor_velocity(
    intensity: Floats,
    azimuth_rad: Floats,
    up_chirp: NDArray[np.bool_],
    *,
    beta: float,
    bin_metres: float,
) -> DopplerVelocity | None:
    """Fit static-scene displacement; no per-return velocities or pose prior."""
    if (
        intensity.ndim != 2
        or not 64 <= intensity.shape[0] <= 512
        or not 256 <= intensity.shape[1] <= 2048
        or azimuth_rad.shape != (len(intensity),)
        or up_chirp.shape != azimuth_rad.shape
        or up_chirp.dtype != np.bool_
        or not 0.01 <= beta <= 0.2
        or not 0.02 <= bin_metres <= 0.1
        or not np.isfinite(intensity).all()
        or not np.isfinite(azimuth_rad).all()
    ):
        raise ValueError("invalid calibrated chirp envelope")
    angles = np.unwrap(azimuth_rad)
    step = np.diff(angles)
    if np.any(up_chirp[1:] == up_chirp[:-1]) or not np.all((step > 0) & (step < 0.04)):
        return None
    # Resample down-chirp intensity onto the adjacent up-chirp bearing.
    keep = np.flatnonzero(up_chirp[1:-1]) + 1
    fraction = (angles[keep] - angles[keep - 1]) / (angles[keep + 1] - angles[keep - 1])
    up = gaussian_filter(np.maximum(0.0, intensity[keep] - 65), (1, 2))
    down = gaussian_filter(
        np.maximum(
            0.0,
            intensity[keep - 1] * (1 - fraction[:, None])
            + intensity[keep + 1] * fraction[:, None]
            - 65,
        ),
        (1, 2),
    )
    energy = np.linalg.norm(up, axis=1) * np.linalg.norm(down, axis=1)
    valid = energy > 25.0
    up, down, energy, keep = up[valid], down[valid], energy[valid], keep[valid]
    if len(keep) < 35:
        return None
    max_shift = min(96, int(24 * 2 * beta / bin_metres))
    length = next_fast_len(2 * intensity.shape[1] - 1)
    core = irfft(
        rfft(up, length, axis=1) * rfft(down, length, axis=1).conj(), length, axis=1
    )
    correlation = (
        np.concatenate((core[:, -max_shift:], core[:, : max_shift + 1]), axis=1)
        / energy[:, None]
    )
    best = correlation.argmax(axis=1)
    peak = correlation[np.arange(len(best)), best]
    # Shifts near the search edge and featureless bearings do not constrain velocity.
    valid = (peak > 0.27) & (best > 0) & (best < 2 * max_shift)
    indices = np.flatnonzero(valid)
    if len(indices) < 35:
        return None
    best = best[indices]
    row = correlation[indices]
    rr = np.arange(len(row))
    y0, y1, y2 = row[rr, best - 1], row[rr, best], row[rr, best + 1]
    curvature = np.maximum(2 * y1 - y0 - y2, 1e-8)
    fractional = np.clip(0.5 * (y2 - y0) / curvature, -0.5, 0.5)
    # Boreas' up chirp reduces apparent range for positive ego projection.
    radial = (max_shift - best - fractional) * bin_metres / (2 * beta)
    bearing = angles[keep[indices]]
    directions = np.column_stack((np.cos(bearing), np.sin(bearing)))
    # Deterministic consensus before least squares protects against moving objects.
    trial = np.random.default_rng(19).integers(0, len(radial), size=(96, 2))
    a, b = directions[trial[:, 0]], directions[trial[:, 1]]
    ua, ub = radial[trial[:, 0]], radial[trial[:, 1]]
    determinant = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    ok = np.abs(determinant) > 0.35
    if not ok.any():
        return None
    candidates = (
        np.column_stack(
            ((ua * b[:, 1] - ub * a[:, 1])[ok], (a[:, 0] * ub - b[:, 0] * ua)[ok])
        )
        / determinant[ok, None]
    )
    errors = np.abs(directions @ candidates.T - radial[:, None])
    pass_rows = errors < 0.8
    counts = pass_rows.sum(axis=0)
    inliers = pass_rows[:, int(counts.argmax())]
    if inliers.sum() < max(28, len(radial) * 0.45):
        return None
    velocity, _, _, sv = np.linalg.lstsq(
        directions[inliers], radial[inliers], rcond=None
    )
    if sv[-1] < sv[0] * 0.35 or np.linalg.norm(velocity) > 24:
        return None
    return DopplerVelocity(
        (float(velocity[0]), float(velocity[1])),
        len(radial),
        int(inliers.sum()),
        float(
            np.sqrt(np.mean((directions[inliers] @ velocity - radial[inliers]) ** 2))
        ),
    )
