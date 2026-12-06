"""Bounded metric translation from planar radar intensity grids."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.signal import fftconvolve

Grid = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Shift:
    east_cells: int
    north_cells: int
    score: float
    peak_margin: float


def normalized_shift(
    reference: Grid,
    moving: Grid,
    *,
    max_cells: int,
) -> Shift | None:
    """Estimate the shift applied to moving; north indexes rows, east columns."""
    if (
        reference.shape != moving.shape
        or reference.ndim != 2
        or not 16 <= min(reference.shape) <= max(reference.shape) <= 513
        or type(max_cells) is not int
        or not 2 <= max_cells <= min(reference.shape) // 4
        or not np.isfinite(reference).all()
        or not np.isfinite(moving).all()
        or (reference < 0).any()
        or (moving < 0).any()
        or reference.max() > 1
        or moving.max() > 1
    ):
        raise ValueError("invalid bounded intensity grids")
    if min(np.count_nonzero(reference), np.count_nonzero(moving)) < 30:
        return None
    energy = np.linalg.norm(reference) * np.linalg.norm(moving)
    if energy <= np.finfo(np.float64).eps:
        return None
    ny, nx = reference.shape
    window = (
        fftconvolve(reference, moving[::-1, ::-1], mode="full")[
            ny - 1 - max_cells : ny + max_cells,
            nx - 1 - max_cells : nx + max_cells,
        ]
        / energy
    )
    row, col = divmod(int(np.argmax(window)), window.shape[1])
    peak = min(1.0, float(window[row, col]))
    if not (0 < row < window.shape[0] - 1 and 0 < col < window.shape[1] - 1):
        return None
    window[max(0, row - 2) : row + 3, max(0, col - 2) : col + 3] = -1.0
    margin = peak - float(window.max())
    if peak < 0.30 or margin < 0.055:
        return None
    return Shift(col - max_cells, row - max_cells, peak, margin)
