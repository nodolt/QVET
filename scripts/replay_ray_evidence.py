"""Compare guarded voxel, native and OctoMap evidence on pinned research returns."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from collections.abc import Sequence
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING

import numpy as np

from qvet_autonomy.ingest.boreas_lidar import LidarSweep, decode_sweep
from qvet_autonomy.world.ray_evidence import (
    F64,
    U8,
    classify,
    decode_batch,
    encode_batch,
)
from scripts.localization_inputs import MAP, WINDOWS

if TYPE_CHECKING:
    from scripts.worldgraph_localization import Recording

_MAP_INDICES = (3, 12)
_TEST_INDICES = (4, 14, 24, 34)
_TARGET_COUNT = 24
_GUARD_M = 0.18
_STRIDE = 20


def project_rays(sweep: LidarSweep, poses: dict[int, F64], origin: F64) -> F64:
    """Interpolate only between poses available by the scan midpoint."""
    return project_timed_points(
        sweep.xyz_m[::_STRIDE],
        sweep.relative_seconds[::_STRIDE],
        sweep.timestamp_ns // 1000,
        poses,
        origin,
    )


def project_timed_points(
    xyz: F64,
    offsets: F64,
    cutoff_us: int,
    poses: dict[int, F64],
    origin: F64,
    *,
    sensor_origin: F64 | None = None,
    sensor_code: int = 1,
) -> F64:
    """Project returns and their actual sensor origin with the same pose brackets."""
    stamps = np.array(
        sorted(stamp for stamp in poses if stamp <= cutoff_us), dtype=np.int64
    )
    if len(stamps) < 2:
        return np.empty((0, 7), dtype=np.float64)
    supported = (offsets < 0.0) & (offsets >= -0.25)
    times = cutoff_us + np.rint(offsets[supported] * 1_000_000).astype(np.int64)
    xyz = xyz[supported]
    after = np.searchsorted(stamps, times, side="right")
    output: list[F64] = []
    for index in np.unique(after):
        if index == 0 or index == len(stamps):
            continue
        a, b = int(stamps[index - 1]), int(stamps[index])
        if not 0 < b - a <= 550_000:
            continue
        left, right = poses[a], poses[b]
        displacement = right[:3, 3] - left[:3, 3]
        if np.linalg.norm(displacement) > 20.0 * (b - a) / 1_000_000:
            continue
        relative = left[:3, :3].T @ right[:3, :3]
        angle = math.acos(float(np.clip((np.trace(relative) - 1) / 2, -1, 1)))
        if angle > 0.25:
            continue
        mask = after == index
        fractions = (times[mask] - a) / (b - a)
        points = xyz[mask]
        origins = (
            None
            if sensor_origin is None
            else np.broadcast_to(sensor_origin, points.shape)
        )
        if angle > 1e-7:
            axis = np.array(
                [
                    relative[2, 1] - relative[1, 2],
                    relative[0, 2] - relative[2, 0],
                    relative[1, 0] - relative[0, 1],
                ]
            ) / (2.0 * math.sin(angle))
            cosine, sine = (
                np.cos(angle * fractions)[:, None],
                np.sin(angle * fractions)[:, None],
            )
            points = (
                points * cosine
                + np.cross(axis, points) * sine
                + (points @ axis)[:, None] * axis * (1 - cosine)
            )
            if origins is not None:
                origins = (
                    origins * cosine
                    + np.cross(axis, origins) * sine
                    + (origins @ axis)[:, None] * axis * (1 - cosine)
                )
        offsets_m = left[:3, 3] - origin + fractions[:, None] * displacement
        hits = points @ left[:3, :3].T + offsets_m
        ray_origins = (
            offsets_m if origins is None else origins @ left[:3, :3].T + offsets_m
        )
        output.append(
            np.column_stack((ray_origins, hits, np.full(len(points), sensor_code)))
        )
    return np.concatenate(output) if output else np.empty((0, 7), dtype=np.float64)


def reference_targets(rays: F64) -> F64:
    distance = np.linalg.norm(rays[:, 3:6] - rays[:, :3], axis=1)
    candidates = rays[(distance >= 4) & (distance <= 32), 3:6]
    keys, counts = np.unique(np.floor(candidates), axis=0, return_counts=True)
    ranked = np.argsort(-counts, kind="stable")
    # Spread queries spatially using a two-metre grid; use only the development scans.
    selected: list[F64] = []
    used: set[tuple[int, ...]] = set()
    for idx in ranked:
        key = keys[idx]
        coarse = tuple(int(value) for value in np.floor(key / 2))
        if counts[idx] < 4 or coarse in used:
            continue
        used.add(coarse)
        selected.append(key)
        if len(selected) == _TARGET_COUNT:
            break
    if len(selected) != _TARGET_COUNT:
        raise ValueError("development scans did not produce the frozen target count")
    lows = np.stack(selected)
    return np.column_stack((lows, lows + 1, np.full(_TARGET_COUNT, _GUARD_M)))


def counts(states: U8) -> list[list[int]]:
    totals = np.stack([(states == kind).sum(axis=0) for kind in range(6)], axis=1)
    return [[int(value) for value in row] for row in totals]


def run_adapter(command: Sequence[str], wire: bytes, size: int) -> bytes:
    data = subprocess.run(
        command, input=wire, capture_output=True, check=True, timeout=90
    ).stdout
    if len(data) != size:
        raise ValueError("reference executable returned wrong batch size")
    return data


def _milliseconds(samples: list[float]) -> dict[str, float]:
    return {
        "p50": round(float(np.median(samples)), 3),
        "p95": round(float(np.percentile(samples, 95)), 3),
    }


def coverage_proxy(observations: dict[str, list[U8]]) -> dict[str, object]:
    """Rank on frozen development scans; score usable geometry on held-out visits."""

    def usable(scan: U8) -> U8:
        counts_ = np.asarray(counts(scan))
        hits, crosses = counts_[:, 1], counts_[:, 2]
        return np.asarray(
            ((hits >= 2) & (crosses < 2)) | ((crosses >= 2) & (hits == 0)),
            dtype=np.uint8,
        )

    sampled = {
        visit: np.stack([usable(scan) for scan in scans])
        for visit, scans in observations.items()
    }
    development_score = sampled[MAP].sum(axis=0)
    eligible = np.logical_and.reduce(
        [visits.any(axis=0) for drive, visits in sampled.items() if drive != MAP]
    )
    targeted = np.argsort(-development_score.astype(np.int16), kind="stable")[:8]
    uniform = np.random.default_rng(45601).choice(
        len(development_score), 8, replace=False
    )
    expense = 8 * 1_500
    results: dict[str, object] = {}
    for name, selected in (("targeted", targeted), ("uniform", uniform)):
        observed = int(eligible[selected].sum())
        results[name] = {
            "observed_in_both_test_visits": observed,
            "unobserved": len(selected) - observed,
            "attempted": len(selected),
            "assumed_units_per_evidenced_target": expense / observed
            if observed
            else None,
        }
    return {
        "evidence": "recorded visibility proxy; correlated drives; no change labels",
        "assumed_equal_spend_atomic": expense,
        **results,
    }


def replay(
    recording: Recording, rust: Path, octomap: Sequence[str], output: Path
) -> dict[str, object]:
    pose_map, map_pose_digest = recording.poses_verified(MAP, "lidar")
    map_keys = recording.keys(MAP, "lidar")
    first_timestamp = int(Path(map_keys[_MAP_INDICES[0]]).stem)
    recorded_origin_stamp = max(stamp for stamp in pose_map if stamp <= first_timestamp)
    frame_origin = pose_map[recorded_origin_stamp][:3, 3].copy()
    used_sources: dict[str, str] = {}
    windows: list[dict[str, object]] = []
    timings: dict[str, list[float]] = {
        "numpy": [],
        "rust": [],
        "numpy_with_input": [],
        "rust_with_input": [],
        "octomap_reference": [],
    }
    observations: dict[str, list[U8]] = {}

    def load(drive: str, index: int, poses: dict[int, F64]) -> tuple[str, F64, float]:
        started = perf_counter()
        key = recording.keys(drive, "lidar")[index]
        raw, used_sources[key] = recording.read_verified(key)
        sweep = decode_sweep(raw, int(Path(key).stem))
        evidence = project_rays(sweep, poses, frame_origin)
        return key, evidence, (perf_counter() - started) * 1_000

    development = [load(MAP, index, pose_map) for index in _MAP_INDICES]
    targets = reference_targets(np.concatenate([rays for _, rays, _ in development]))
    measured_bytes = 0
    pairs = 0
    for drive in (MAP, *(visit for visit in WINDOWS if visit != MAP)):
        pose_path = f"{drive}/applanix/lidar_poses.csv"
        if drive == MAP:
            poses, pose_digest = pose_map, map_pose_digest
        else:
            poses, pose_digest = recording.poses_verified(drive, "lidar")
        used_sources[pose_path] = pose_digest
        for key, rays, load_ms in (
            development
            if drive == MAP
            else [load(drive, i, poses) for i in _TEST_INDICES]
        ):
            if not len(rays):
                raise ValueError("recorded sweep has no pose-supported timed rays")
            measured_bytes += rays.nbytes
            pairs += len(rays) * len(targets)
            for repeat in range(3):
                started = perf_counter()
                wire = encode_batch(rays, targets)
                state = classify(*decode_batch(wire))
                python_bytes = state.tobytes()
                python_summary = counts(state)
                timings["numpy"].append((perf_counter() - started) * 1_000)
                timings["numpy_with_input"].append(timings["numpy"][-1] + load_ms)
                started = perf_counter()
                raw = run_adapter(
                    [str(rust)], encode_batch(rays, targets), len(python_bytes)
                )
                native_summary = counts(
                    np.frombuffer(raw, dtype=np.uint8).reshape(state.shape)
                )
                timings["rust"].append((perf_counter() - started) * 1_000)
                timings["rust_with_input"].append(timings["rust"][-1] + load_ms)
                if raw != python_bytes or native_summary != python_summary:
                    raise ValueError(f"Rust and NumPy evidence differ for {key}")
                if repeat == 0:
                    observations.setdefault(drive, []).append(state)
                    started = perf_counter()
                    occupancy = list(run_adapter(octomap, wire, len(targets)))
                    timings["octomap_reference"].append(
                        (perf_counter() - started) * 1_000
                    )
                    windows.append(
                        {
                            "visit": drive,
                            "scan_us": int(Path(key).stem),
                            "rays": len(rays),
                            "counts": python_summary,
                            "octomap": occupancy,
                        }
                    )
    analytic_targets = np.array([[0, 0, 0, 1, 1, 1, 0.1]], dtype=np.float64)
    controls: dict[str, object] = {}
    for name, raw_ray, expected, reference in (
        ("crossing", [-2, 0.5, 0.5, 2, 0.5, 0.5, 1], 2, 2),
        ("occlusion", [-2, 0.5, 0.5, -1, 0.5, 0.5, 1], 3, 0),
        ("hit", [-2, 0.5, 0.5, 0.5, 0.5, 0.5, 1], 1, 1),
        ("radar_no_clearance", [-2, 0.5, 0.5, 2, 0.5, 0.5, 2], 0, 0),
    ):
        ray = np.array([raw_ray], dtype=np.float64)
        wire = encode_batch(ray, analytic_targets)
        actual = int(classify(ray, analytic_targets)[0, 0])
        native = run_adapter([str(rust)], wire, 1)[0]
        base = run_adapter(octomap, wire, 1)[0]
        if (actual, native, base) != (expected, expected, reference):
            raise ValueError(f"analytic control failed: {name}")
        controls[name] = {"numpy": actual, "rust": native, "octomap": base}
    artifact: dict[str, object] = {
        "schema": "qvet.ray_replay/1",
        "source": "recorded_research",
        "attribution": recording.manifest["attribution"],
        "commercial_eligible": False,
        "frame": "local metric grid translated from published LiDAR poses",
        "development_visit": MAP,
        "held_out_visits": [visit for visit in WINDOWS if visit != MAP],
        "targets": targets.tolist(),
        "input_sha256": used_sources,
        "windows": windows,
        "analytic_controls": controls,
        "ray_bytes": measured_bytes,
        "pairs": pairs,
        "timings_ms": {name: _milliseconds(values) for name, values in timings.items()},
        "resurvey_proxy": coverage_proxy(observations),
        "rust_binary_bytes": rust.stat().st_size,
        "parity": "byte_exact",
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            artifact, stream, separators=(",", ":"), sort_keys=True, allow_nan=False
        )
        stream.write("\n")
    return artifact


def main() -> None:
    from scripts.worldgraph_localization import Recording

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("--inputs-sha256", required=True)
    parser.add_argument("--rust", required=True, type=Path)
    parser.add_argument(
        "--octomap", required=True, help="path to the OctoMap reference binary"
    )
    parser.add_argument(
        "--octomap-wsl",
        action="store_true",
        help="run the reference binary in WSL Ubuntu",
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    artifact = replay(
        Recording(args.recordings, args.inputs_sha256),
        args.rust.resolve(),
        ["wsl.exe", "-d", "Ubuntu", "--exec", args.octomap]
        if args.octomap_wsl
        else [args.octomap],
        args.output,
    )
    print(
        json.dumps(
            {
                key: artifact[key]
                for key in ("timings_ms", "ray_bytes", "pairs", "parity")
            }
        )
    )


if __name__ == "__main__":
    main()
