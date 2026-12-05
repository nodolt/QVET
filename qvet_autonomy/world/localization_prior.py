"""Sealed, bounded corridor geometry for independent localization research."""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from qvet_autonomy.world.multimodal_release import sha256_file

Modality = Literal["lidar", "radar"]
Points = NDArray[np.float64]
Rows = NDArray[np.void]
_SCHEMA = "qvet.worldgraph.localization_research/1"
_PAYLOAD = "corridor.npy"
_MAX_POINTS = 250_000
_DTYPE = np.dtype(
    [
        ("x_m", "<f4"),
        ("y_m", "<f4"),
        ("z_m", "<f4"),
        ("last_ns", "<i8"),
        ("scan_support", "<u2"),
        ("modality", "u1"),
    ]
)


@dataclass(frozen=True, slots=True)
class LocalizationPrior:
    origin_enu_m: tuple[float, float, float]
    rows: Rows

    def query(
        self,
        center: tuple[float, float],
        radius_m: float,
        *,
        modality: Modality,
        limit: int = 10_000,
    ) -> Rows:
        if (
            not np.isfinite(center).all()
            or not 0 < radius_m <= 150
            or type(limit) is not int
            or not 1 <= limit <= 50_000
            or modality not in ("lidar", "radar")
        ):
            raise ValueError("invalid corridor query")
        d2 = (self.rows["x_m"] - center[0]) ** 2 + (self.rows["y_m"] - center[1]) ** 2
        matches = np.flatnonzero(
            (d2 <= radius_m**2) & (self.rows["modality"] == (modality == "radar"))
        )
        return self.rows[matches[np.argsort(d2[matches], kind="stable")[:limit]]]


class PriorBuilder:
    def __init__(self) -> None:
        self._scans: dict[Modality, list[tuple[int, Points, NDArray[np.int64]]]] = {
            "lidar": [],
            "radar": [],
        }
        self._samples = 0

    def add(self, modality: Modality, timestamp_ns: int, points: Points) -> None:
        scans = self._scans[modality]
        dims, voxel = (3, 0.35) if modality == "lidar" else (2, 0.75)
        if (
            type(timestamp_ns) is not int
            or not 0 < timestamp_ns < 2**63
            or (scans and timestamp_ns <= scans[-1][0])
            or points.ndim != 2
            or points.shape[1] != dims
            or points.shape[0] > 262_144
            or len(scans) >= 256
            or not np.isfinite(points).all()
            or np.any(np.abs(points) > 1000)
        ):
            raise ValueError("invalid or unbounded corridor scan")
        grid = np.floor(points / voxel).astype(np.int64)
        _, indices = np.unique(grid, axis=0, return_index=True)
        self._samples += len(indices)
        if self._samples > 2_000_000:
            raise ValueError("corridor candidate samples exceed budget")
        scans.append((timestamp_ns, points[indices], grid[indices]))

    def seal(
        self,
        directory: Path,
        *,
        origin: tuple[float, float, float],
        sources: dict[str, object],
    ) -> str:
        if len(origin) != 3 or not np.isfinite(origin).all():
            raise ValueError("invalid corridor origin")
        combined = []
        for modality, scans in self._scans.items():
            if not scans:
                continue
            points = np.concatenate([points for _, points, _ in scans])
            time = np.concatenate(
                [
                    np.full(len(points), stamp, dtype=np.int64)
                    for stamp, points, _ in scans
                ]
            )
            _, inverse, count = np.unique(
                np.concatenate([key for _, _, key in scans]),
                axis=0,
                return_inverse=True,
                return_counts=True,
            )
            last = np.zeros(len(count), dtype=np.int64)
            np.maximum.at(last, inverse, time)
            keep = count >= 2
            rows = np.empty(int(keep.sum()), dtype=_DTYPE)
            for index, axis in enumerate(("x_m", "y_m", "z_m")):
                rows[axis] = (
                    np.bincount(inverse, weights=points[:, index])[keep] / count[keep]
                    if index < points.shape[1]
                    else np.nan
                )
            rows["scan_support"], rows["last_ns"] = count[keep], last[keep]
            rows["modality"] = modality == "radar"
            combined.append(rows)
        if not combined or not 1 <= sum(map(len, combined)) <= _MAX_POINTS:
            raise ValueError(
                "corridor prior has no supported geometry or exceeds budget"
            )
        with (directory / _PAYLOAD).open("xb") as stream:
            np.save(stream, np.concatenate(combined), allow_pickle=False)
        raw = json.dumps(
            {
                "schema": _SCHEMA,
                "evidence_class": "public_recorded_research",
                "reward_eligible": False,
                "commercial_eligible": False,
                "coordinate_frame": "boreas_enu_minus_origin_m",
                "origin_enu_m": origin,
                "sources": sources,
                "quality": "repeat scan support; not calibrated uncertainty",
                "geometry_sha256": sha256_file(directory / _PAYLOAD),
            },
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
        if len(raw) > 256 * 1024:
            raise ValueError("prior metadata exceeds budget")
        with (directory / "release.json").open("xb") as stream:
            stream.write(raw)
        return hashlib.sha256(raw).hexdigest()


def load_prior(directory: Path, expected_sha256: str) -> LocalizationPrior:
    path = directory / _PAYLOAD
    with (directory / "release.json").open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("prior manifest integrity check failed")
    value: object = json.loads(raw)
    if (
        not isinstance(value, dict)
        or value.get("schema") != _SCHEMA
        or value.get("evidence_class") != "public_recorded_research"
        or value.get("reward_eligible") is not False
        or value.get("commercial_eligible") is not False
        or path.is_symlink()
    ):
        raise ValueError("prior geometry integrity check failed")
    origin = value.get("origin_enu_m")
    if (
        not isinstance(origin, list)
        or len(origin) != 3
        or not all(type(item) in (float, int) and np.isfinite(item) for item in origin)
    ):
        raise ValueError("invalid prior coordinate origin")
    max_bytes = _MAX_POINTS * _DTYPE.itemsize + 2048
    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if len(content) > max_bytes or hashlib.sha256(content).hexdigest() != value.get(
        "geometry_sha256"
    ):
        raise ValueError("prior geometry integrity check failed")
    envelope = io.BytesIO(content)
    if np.lib.format.read_magic(envelope) != (1, 0):
        raise ValueError("unsupported prior geometry envelope")
    shape, fortran, dtype = np.lib.format.read_array_header_1_0(envelope)
    offset = envelope.tell()
    if (
        dtype != _DTYPE
        or fortran
        or len(shape) != 1
        or not 1 <= shape[0] <= _MAX_POINTS
        or len(content) - offset != _DTYPE.itemsize * shape[0]
    ):
        raise ValueError("invalid prior geometry envelope")
    rows = np.frombuffer(content, dtype=_DTYPE, offset=offset)
    if (
        rows.dtype != _DTYPE
        or rows.ndim != 1
        or not 1 <= len(rows) <= _MAX_POINTS
        or not np.isfinite(rows["x_m"]).all()
        or not np.isfinite(rows["y_m"]).all()
        or np.any(rows["modality"] > 1)
        or np.any(rows["scan_support"] < 2)
        or not np.isfinite(rows["z_m"][rows["modality"] == 0]).all()
        or not np.isnan(rows["z_m"][rows["modality"] == 1]).all()
    ):
        raise ValueError("invalid prior geometry contract")
    return LocalizationPrior(
        (float(origin[0]), float(origin[1]), float(origin[2])), rows
    )
