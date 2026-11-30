"""Causal one-metre reobservation examples for an independently sealed reader."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from qvet_autonomy.perception.fusion import Array

Cell = tuple[int, int]
FEATURES = (
    "radar_returns",
    "lidar_returns",
    "prior_radar_returns",
    "prior_lidar_returns",
    "radar_neighborhood_returns",
    "lidar_neighborhood_returns",
    "radar_present",
    "lidar_present",
)


def _cells(points: Array) -> Counter[Cell]:
    return Counter((int(e), int(n)) for e, n in np.floor(points[:, :2]))


@dataclass(frozen=True, slots=True)
class FrameCells:
    frame_ns: int
    available_ns: int
    radar: Counter[Cell] | None
    lidar: Counter[Cell] | None
    lidar_start_ns: int | None


def frame_cells(
    frame_ns: int,
    available_ns: int,
    radar: Array | None,
    lidar: Array | None,
    lidar_start_ns: int | None,
) -> FrameCells:
    return FrameCells(
        frame_ns,
        available_ns,
        None if radar is None else _cells(radar),
        None if lidar is None else _cells(lidar),
        lidar_start_ns,
    )


def examples(frames: list[FrameCells]) -> Iterator[dict[str, int | bool]]:
    # A spinning scan may finish after the next scan starts. Use only future
    # target sweeps whose first measured point follows all candidate features.
    targets = sorted(
        (f for f in frames if f.lidar_start_ns is not None),
        key=lambda f: f.lidar_start_ns or 0,
    )
    starts = [f.lidar_start_ns or 0 for f in targets]
    ordered = sorted(frames, key=lambda f: (f.available_ns, f.frame_ns))
    for i, frame in enumerate(ordered):
        j = bisect_right(starts, frame.available_ns)
        if j == len(targets) or starts[j] - frame.available_ns > 350_000_000:
            continue
        radar, lidar = frame.radar or Counter(), frame.lidar or Counter()
        prior = ordered[i - 1] if i else None
        if prior and frame.available_ns - prior.available_ns > 350_000_000:
            prior = None
        previous_r = (prior.radar if prior else None) or Counter()
        previous_l = (prior.lidar if prior else None) or Counter()
        label = targets[j].lidar or Counter()
        for e, n in sorted(radar.keys() | lidar.keys()):
            cell = e, n
            neighbors = [(e + dx, n + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            values = (
                radar[cell],
                lidar[cell],
                previous_r[cell],
                previous_l[cell],
                sum(radar[c] for c in neighbors),
                sum(lidar[c] for c in neighbors),
                int(frame.radar is not None),
                int(frame.lidar is not None),
            )
            yield {
                "frame_ns": frame.frame_ns,
                "available_ns": frame.available_ns,
                "target_start_ns": starts[j],
                "east_cell_m": e,
                "north_cell_m": n,
                "reobserved": cell in label,
                **dict(zip(FEATURES, values, strict=True)),
            }
