"""Replay brief localization outages with raw DMU41 and recorded radar."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.spatial.transform import Rotation

from qvet_autonomy.ingest.boreas_rt import RESOLUTION_M
from qvet_autonomy.perception.doppler_velocity import estimate_sensor_velocity
from qvet_autonomy.world.localization_prior import Points
from scripts.localization_inputs import MAP, WINDOWS
from scripts.radar_advantage import _scans
from scripts.worldgraph_localization import Recording

MAX_GAP_NS = 40_000_000
GRAVITY_MPS2 = 9.80665
RADAR_GAIN = 0.65
MAX_INNOVATION_MPS = 3.0


@dataclass(frozen=True, slots=True)
class Imu:
    timestamp_ns: int
    gyro_rads: Points
    specific_force_mps2: Points


@dataclass(frozen=True, slots=True)
class RadarVelocity:
    stamp_ns: int
    available_ns: int
    velocity_xy_mps: tuple[float, float]


@dataclass(frozen=True, slots=True)
class Estimate:
    displacement_m: Points
    velocity_mps: Points
    world_from_imu: Points
    radar_updates: int
    rejected_updates: int


def _rotation(vector: Points) -> Points:
    return np.asarray(Rotation.from_rotvec(vector).as_matrix(), dtype=np.float64)


def propagate(
    imu: tuple[Imu, ...],
    start_ns: int,
    end_ns: int,
    orientation: Points,
    velocity_at_radar: Points,
    imu_from_radar: Points,
    radar: tuple[RadarVelocity, ...],
) -> Estimate | None:
    if start_ns > end_ns:
        raise ValueError("outage ends before it starts")
    stamps = [sample.timestamp_ns for sample in imu]
    first = bisect_right(stamps, start_ns) - 1
    if first < 0 or start_ns - stamps[first] > MAX_GAP_NS:
        return None
    measurements = {
        s.timestamp_ns: s for s in imu[first + 1 :] if s.timestamp_ns <= end_ns
    }
    arrivals: dict[int, list[RadarVelocity]] = {}
    for item in radar:
        if start_ns <= item.stamp_ns <= item.available_ns <= end_ns:
            arrivals.setdefault(item.available_ns, []).append(item)
    sensed = {item.stamp_ns for items in arrivals.values() for item in items}
    events = sorted(measurements.keys() | arrivals.keys() | sensed | {end_ns})
    history: dict[int, tuple[Points, Points]] = {}
    lever = imu_from_radar[:3, 3]
    radar_axes = imu_from_radar[:3, :3]
    sample = imu[first]
    r = orientation
    v = velocity_at_radar - r @ np.cross(sample.gyro_rads, lever)
    p = -(r @ lever)
    previous_ns = start_ns
    accepted = rejected = 0
    gravity = np.array([0.0, 0.0, GRAVITY_MPS2])
    for time_ns in events:
        if time_ns - sample.timestamp_ns > MAX_GAP_NS:
            return None
        dt = (time_ns - previous_ns) / 1e9
        # Body-fixed gyroscope; midpoint attitude rotates held specific force.
        middle = r @ _rotation(sample.gyro_rads * (dt / 2))
        a = middle @ sample.specific_force_mps2 - gravity
        p = p + v * dt + a * (0.5 * dt**2)
        v = v + a * dt
        r = r @ _rotation(sample.gyro_rads * dt)
        sample = measurements.get(time_ns, sample)
        if time_ns in sensed:
            axes = r @ radar_axes
            local_velocity = axes.T @ (v + r @ np.cross(sample.gyro_rads, lever))
            history[time_ns] = (axes, local_velocity)
        for item in arrivals.get(time_ns, []):
            axes, predicted = history[item.stamp_ns]
            innovation = np.array(item.velocity_xy_mps) - predicted[:2]
            if float(np.linalg.norm(innovation)) > MAX_INNOVATION_MPS:
                rejected += 1
                continue
            # Apply a velocity innovation at arrival, not a backdated position jump.
            v = v + RADAR_GAIN * (axes[:, :2] @ innovation)
            accepted += 1
        previous_ns = time_ns
    return Estimate(
        p + r @ lever,
        v + r @ np.cross(sample.gyro_rads, lever),
        r,
        accepted,
        rejected,
    )


def _read(path: Path, limit: int, hashes: dict[str, str], key: str) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError(f"invalid source size for {key}")
    hashes[key] = hashlib.sha256(raw).hexdigest()
    return raw


def _imu(raw: bytes, lower_ns: int, upper_ns: int) -> tuple[Imu, ...]:
    rows = csv.DictReader(io.StringIO(raw.decode()))
    if rows.fieldnames != ["time", "wx", "wy", "wz", "ax", "ay", "az"]:
        raise ValueError("unexpected raw DMU columns")
    result: list[Imu] = []
    for row in rows:
        stamp = int(row["time"])
        if not lower_ns <= stamp <= upper_ns:
            continue
        gyro, accel = (
            np.array([float(row[prefix + axis]) for axis in "xyz"])
            for prefix in ("w", "a")
        )
        if (
            (result and stamp <= result[-1].timestamp_ns)
            or not np.isfinite((gyro, accel)).all()
            or np.linalg.norm(gyro) > 20
            or np.linalg.norm(accel) > 80
        ):
            raise ValueError("invalid raw DMU sample")
        result.append(Imu(stamp, gyro, accel))
    return tuple(result)


def _transform(raw: bytes) -> Points:
    result = np.loadtxt(io.BytesIO(raw), dtype=np.float64)
    if (
        result.shape != (4, 4)
        or not np.isfinite(result).all()
        or not np.allclose(result[3], (0, 0, 0, 1))
        or not np.allclose(result[:3, :3].T @ result[:3, :3], np.eye(3), atol=1e-5)
        or not np.isclose(np.linalg.det(result[:3, :3]), 1.0, atol=1e-5)
    ):
        raise ValueError("invalid DMU extrinsic")
    return result


def _hold(
    start: int,
    end: int,
    velocity: Points,
    axes: Points,
    radar: tuple[RadarVelocity, ...],
) -> tuple[Points, Points]:
    position = np.zeros(3)
    cursor = start
    for item in radar:
        if start <= item.stamp_ns <= item.available_ns < end:
            position += velocity * ((item.available_ns - cursor) / 1e9)
            velocity = axes @ np.array((*item.velocity_xy_mps, (axes.T @ velocity)[2]))
            cursor = item.available_ns
    return position + velocity * ((end - cursor) / 1e9), velocity


def _summary(rows: list[dict[str, float]]) -> dict[str, float | int | None]:
    if not rows:
        return {"windows": 0, "position_rmse_m": None}
    position = [row["position_error_m"] for row in rows]
    return {
        "windows": len(position),
        "position_rmse_m": float(np.sqrt(np.mean(np.square(position)))),
        "position_p95_m": float(np.quantile(position, 0.95)),
        "position_worst_m": max(position),
        "velocity_rmse_mps": float(
            np.sqrt(np.mean(np.square([r["velocity_error_mps"] for r in rows])))
        ),
        "heading_rmse_deg": float(
            np.sqrt(np.mean(np.square([r["heading_error_deg"] for r in rows])))
        ),
    }


def evaluate(
    source: Recording, auxiliary: Path, seeds: list[dict[str, object]]
) -> dict[str, object]:
    source_ids: dict[str, str] = {}
    results = {}
    for visit in sorted(set(WINDOWS) - {MAP}):
        frames = _scans(source, visit)
        stamps = [item.stamp_us * 1000 for item in frames]
        reader = (
            _read(auxiliary / visit / path, limit, source_ids, f"{visit}/{path}")
            for path, limit in (
                ("imu/dmu_imu.csv", 28_000_000),
                ("calib/T_applanix_dmu.txt", 4096),
                ("calib/T_applanix_lidar.txt", 4096),
            )
        )
        raw, dmu, lidar = reader
        imu = _imu(raw, stamps[0] - 1_000_000_000, stamps[-1] + 300_000_000)
        if len(imu) < 10:
            raise ValueError("missing raw IMU support")
        lidar_from_radar = source.lidar_from_radar(visit)
        imu_from_radar = (
            np.linalg.inv(_transform(dmu)) @ _transform(lidar) @ lidar_from_radar
        )
        imu_from_radar_rotation = imu_from_radar[:3, :3]
        odom = [
            (
                int(str(row["stamp_ns"])),
                np.asarray(row["pose"], dtype=np.float64) @ lidar_from_radar,
            )
            for row in seeds
            if row["drive"] == visit
            and row["condition"] == "recorded"
            and row["mode"] == "odometry"
        ]
        reference = source.poses(visit, "radar")
        csv_rows = csv.DictReader(
            io.StringIO(source.read(f"{visit}/applanix/radar_poses.csv").decode())
        )
        reference_velocity = {
            1000 * int(row.get("GPSTime", row.get("ROSTime", "0"))): np.array(
                [float(row[name]) for name in ("vel_east", "vel_north", "vel_up")]
            )
            for row in csv_rows
        }
        detections = []
        fit_ms = []
        for frame in frames:
            t0 = perf_counter()
            motion = estimate_sensor_velocity(
                frame.polar[100:1300].T,
                frame.bearings_rad,
                frame.chirp_up,
                beta=frame.doppler_beta,
                bin_metres=RESOLUTION_M,
            )
            fit_ms.append(frame.decode_ms + (perf_counter() - t0) * 1000)
            if motion is not None:
                detections.append(
                    (frame.stamp_us * 1000, frame.end_ns, motion.velocity_xy_mps)
                )
        scenarios = {}
        for seconds in (1, 3, 5):
            for delay_ms in (0, 750):
                radar = tuple(
                    RadarVelocity(stamp, end + delay_ms * 1_000_000, velocity)
                    for stamp, end, velocity in detections
                )
                modes = ("hold", "imu", "radar", "imu_radar")
                scores: dict[str, list[dict[str, float]]] = {mode: [] for mode in modes}
                missed = initializations = accepted = rejected = 0
                cpu_ms = []
                for idx in range(1, len(stamps) - seconds, seconds):
                    a, b = stamps[idx], stamps[idx + seconds]
                    history = [item for item in odom if item[0] <= a - 60_000_000]
                    if len(history) < 2:
                        continue
                    (x, old), (y, pose) = history[-2:]
                    if not 0 < y - x <= 500_000_000 or a - y > 600_000_000:
                        continue
                    initializations += 1
                    initial_r = pose[:3, :3] @ imu_from_radar_rotation.T
                    initial_v = (pose[:3, 3] - old[:3, 3]) / ((y - x) / 1e9)
                    present = propagate(
                        imu, y, a, initial_r, initial_v, imu_from_radar, ()
                    )
                    if present is None:
                        missed += 1
                        continue
                    t0 = perf_counter()
                    plain = propagate(
                        imu,
                        a,
                        b,
                        present.world_from_imu,
                        present.velocity_mps,
                        imu_from_radar,
                        (),
                    )
                    fusion = propagate(
                        imu,
                        a,
                        b,
                        present.world_from_imu,
                        present.velocity_mps,
                        imu_from_radar,
                        radar,
                    )
                    cpu_ms.append((perf_counter() - t0) * 1000)
                    if plain is None or fusion is None:
                        missed += 1
                        continue
                    accepted += fusion.radar_updates
                    rejected += fusion.rejected_updates
                    initial_axes = present.world_from_imu @ imu_from_radar_rotation
                    fixed = _hold(a, b, present.velocity_mps, initial_axes, ())
                    radar_only = _hold(a, b, present.velocity_mps, initial_axes, radar)
                    target = reference[b // 1000]
                    true_displacement = target[:3, 3] - reference[a // 1000][:3, 3]
                    true_heading = np.arctan2(target[1, 0], target[0, 0])
                    for mode, (p, v, r) in zip(
                        modes,
                        (
                            (*fixed, initial_axes),
                            (
                                plain.displacement_m,
                                plain.velocity_mps,
                                plain.world_from_imu @ imu_from_radar_rotation,
                            ),
                            (*radar_only, initial_axes),
                            (
                                fusion.displacement_m,
                                fusion.velocity_mps,
                                fusion.world_from_imu @ imu_from_radar_rotation,
                            ),
                        ),
                        strict=True,
                    ):
                        delta = np.arctan2(r[1, 0], r[0, 0]) - true_heading
                        scores[mode].append(
                            {
                                "position_error_m": float(
                                    np.linalg.norm((p - true_displacement)[:2])
                                ),
                                "velocity_error_mps": float(
                                    np.linalg.norm((v - reference_velocity[b])[:2])
                                ),
                                "heading_error_deg": abs(
                                    float(
                                        np.degrees(
                                            np.arctan2(np.sin(delta), np.cos(delta))
                                        )
                                    )
                                ),
                            }
                        )
                scenarios[f"{seconds}s_{delay_ms}ms"] = {
                    "initializable_windows": initializations,
                    "imu_gap_windows": missed,
                    "radar_updates": accepted,
                    "radar_rejected": rejected,
                    "imu_and_fusion_p95_ms": float(np.quantile(cpu_ms, 0.95))
                    if cpu_ms
                    else None,
                    "scores": {mode: _summary(rows) for mode, rows in scores.items()},
                    "windows": scores,
                }
        results[visit] = {
            "raw_imu_samples": len(imu),
            "radar_fit_p95_ms": float(np.quantile(fit_ms, 0.95)),
            "radar_fits": len(detections),
            "radar_scans": len(frames),
            "cases": scenarios,
        }
    return {
        "auxiliary_sha256": source_ids,
        "visits": results,
        "evidence": "one research corridor",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("input_sha256")
    parser.add_argument("dmu", type=Path)
    parser.add_argument("trajectory", type=Path)
    parser.add_argument("trajectory_sha256")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if Path(".tmp").resolve() not in args.output.resolve().parents:
        parser.error("write research artifacts under ignored .tmp")
    with args.trajectory.open("rb") as stream:
        seeds = stream.read(2 * 1024**2 + 1)
    if (
        len(seeds) > 2 * 1024**2
        or hashlib.sha256(seeds).hexdigest() != args.trajectory_sha256
    ):
        raise ValueError("causal trajectory digest mismatch")
    report = evaluate(
        Recording(args.inputs, args.input_sha256),
        args.dmu,
        [json.loads(row) for row in seeds.splitlines()],
    )
    report.update(
        inputs_sha256=args.input_sha256, trajectory_sha256=args.trajectory_sha256
    )
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    main()
