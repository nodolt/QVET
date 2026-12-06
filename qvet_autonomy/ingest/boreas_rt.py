"""Boreas-RT polar returns with beam time, intensity and chirp direction."""

from __future__ import annotations

from dataclasses import dataclass, field
from struct import unpack

import numpy as np
from numpy.typing import NDArray

from qvet_autonomy.ingest.boreas import _decode_grayscale_png
from qvet_autonomy.ingest.boreas_lidar import Points

RESOLUTION_M = 0.0438


@dataclass(frozen=True, slots=True)
class PolarReturns:
    xyz_m: Points
    time_ns: NDArray[np.int64]
    power_u8: NDArray[np.uint8]
    chirp_up: NDArray[np.bool_]
    scan_end_ns: int
    radial_velocity_mps: None = field(default=None, init=False)


def decode_rt_radar(
    raw: bytes, timestamp_us: int, *, range_offset_m: float
) -> PolarReturns:
    if len(raw) < 33 or len(raw) > 4 * 1024**2 or raw[12:16] != b"IHDR":
        raise ValueError("invalid Boreas-RT image envelope")
    columns, rows = unpack(">II", raw[16:24])
    if not 400 <= columns <= 8192 or rows != 400:
        raise ValueError("invalid Boreas-RT image dimensions")
    data = np.frombuffer(b"".join(_decode_grayscale_png(raw)), dtype=np.uint8)
    return decode_polar_rows(
        data.reshape(rows, columns), timestamp_us, range_offset_m=range_offset_m
    )


def decode_polar_rows(
    rows: NDArray[np.uint8], timestamp_us: int, *, range_offset_m: float
) -> PolarReturns:
    if (
        rows.ndim != 2
        or not 1 <= len(rows) <= 400
        or not 12 <= rows.shape[1] <= 8192
        or rows.dtype != np.uint8
        or type(timestamp_us) is not int
        or not 200_000 < timestamp_us < 2**63 // 1000 - 200_000
        or not np.isfinite(range_offset_m)
        or abs(range_offset_m) > 2
    ):
        raise ValueError("invalid Boreas-RT radar scan")
    time_us = rows[:, :8].copy().view("<i8").ravel()
    encoder = rows[:, 8:10].copy().view("<u2").ravel()
    chirp = rows[:, 10]
    if (
        np.any(time_us < timestamp_us - 200_000)
        or np.any(time_us > timestamp_us + 200_000)
        or np.any(encoder >= 5600)
        or np.any((chirp != 0) & (chirp != 255))
    ):
        raise ValueError("invalid beam time, encoder or chirp metadata")
    powers = rows[:, 11:]
    ranges = np.arange(powers.shape[1]) * RESOLUTION_M + range_offset_m
    center = powers[:, 1:-1]
    is_peak = (
        (center >= 90)
        & (center > powers[:, :-2])
        & (center >= powers[:, 2:])
        & (ranges[1:-1] >= 3)
        & (ranges[1:-1] <= 60)
    )
    beams, indices = np.where(is_peak)
    bins = indices + 1
    power = powers[beams, bins]
    strongest = np.sort(np.argsort(-power.astype(np.int16), kind="stable")[:4000])
    beams, bins, power = beams[strongest], bins[strongest], power[strongest]
    theta = encoder[beams] * np.pi / 2800
    distance = ranges[bins]
    return PolarReturns(
        np.column_stack(
            (distance * np.cos(theta), distance * np.sin(theta), np.zeros(len(theta)))
        ),
        time_us[beams] * 1000,
        power,
        chirp[beams] == 255,
        int(time_us.max()) * 1000,
    )
