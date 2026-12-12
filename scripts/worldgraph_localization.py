"""Build, query and benchmark a sealed WorldGraph localization prior."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import io
import json
import time
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Literal

import numpy as np
import psutil
from kiss_icp.config import KISSConfig
from kiss_icp.kiss_icp import KissICP
from scipy.spatial.transform import Rotation, Slerp

from qvet_autonomy.ingest.boreas_lidar import LidarSweep, decode_sweep, read_poses
from qvet_autonomy.ingest.boreas_rt import decode_rt_radar
from qvet_autonomy.localization.corridor import (
    CorridorMatcher,
    angle_difference,
    project,
    yaw,
)
from qvet_autonomy.world.localization_prior import (
    LocalizationPrior,
    Modality,
    Points,
    PriorBuilder,
    load_prior,
)
from qvet_autonomy.world.multimodal_release import sha256_file
from scripts.localization_inputs import ATTRIBUTION, MAP, WINDOWS

Modes = Literal["odometry", "lidar_prior", "radar_lidar_prior"]
MODES: tuple[Modes, ...] = ("odometry", "lidar_prior", "radar_lidar_prior")


class Recording:
    def __init__(self, directory: Path, digest: str) -> None:
        self.directory = directory
        with (directory / "inputs.json").open("rb") as stream:
            raw = stream.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("input inventory does not match its pinned digest")
        self.manifest = json.loads(raw)
        if (
            self.manifest["map"] != MAP
            or self.manifest["attribution"] != ATTRIBUTION
            or self.manifest["schema"] != "qvet.boreas_rt_localization_inputs/1"
            or set(self.manifest["windows"]) != WINDOWS.keys()
        ):
            raise ValueError("unexpected Boreas-RT inputs")

    def keys(self, drive: str, sensor: Modality) -> list[str]:
        keys: list[str] = self.manifest["windows"][drive][sensor]
        suffix = ".bin" if sensor == "lidar" else ".png"
        start, end = WINDOWS[drive]
        if (
            not 15 <= len(keys) <= 128
            or keys != sorted(set(keys))
            or any(
                key != f"{drive}/{sensor}/{_stamp(key)}{suffix}"
                or not start < _stamp(key) < end
                for key in keys
            )
        ):
            raise ValueError("invalid frozen scan window")
        return keys

    def read(self, key: str) -> bytes:
        raw, _ = self.read_verified(key)
        return raw

    def read_verified(self, key: str) -> tuple[bytes, str]:
        """Return the authenticated bytes and the digest of that same buffer."""
        identity = self.manifest["objects"][key]
        size = identity["bytes"]
        file = self.directory / key
        if type(size) is not int or not 0 < size <= 12 * 1024**2 or file.is_symlink():
            raise ValueError("invalid scan object size")
        with file.open("rb") as stream:
            raw = stream.read(size + 1)
        if len(raw) != size:
            raise ValueError(f"scan object failed integrity check: {key}")
        digest = hashlib.sha256(raw).hexdigest()
        if digest != identity["sha256"]:
            raise ValueError(f"scan object failed integrity check: {key}")
        return raw, digest

    def poses(self, drive: str, sensor: Modality) -> dict[int, Points]:
        poses, _ = self.poses_verified(drive, sensor)
        return poses

    def poses_verified(
        self, drive: str, sensor: Modality
    ) -> tuple[dict[int, Points], str]:
        raw, digest = self.read_verified(f"{drive}/applanix/{sensor}_poses.csv")
        return {
            pose.timestamp_us: pose.world_from_sensor for pose in read_poses(raw)
        }, digest

    def lidar(self, drive: str) -> Iterator[LidarSweep]:
        for key in self.keys(drive, "lidar"):
            yield decode_sweep(self.read(key), _stamp(key))

    def radar(self, drive: str) -> Iterator[tuple[int, int, Points]]:
        calibration = self.read(f"{drive}/calib/misc_calibrations.yaml").decode()
        offsets = [
            line
            for line in calibration.splitlines()
            if line.startswith("radar_offset:")
        ]
        if len(offsets) != 1:
            raise ValueError("invalid radar range calibration")
        offset = float(offsets[0].split()[1])
        for key in self.keys(drive, "radar"):
            stamp = _stamp(key)
            scan = decode_rt_radar(self.read(key), stamp, range_offset_m=offset)
            yield stamp * 1000, scan.scan_end_ns, scan.xyz_m

    def lidar_from_radar(self, drive: str) -> Points:
        arr = np.loadtxt(io.BytesIO(self.read(f"{drive}/calib/T_radar_lidar.txt")))
        if (
            arr.shape != (4, 4)
            or not np.isfinite(arr).all()
            or not np.allclose(arr[3], [0, 0, 0, 1])
            or not np.allclose(arr[:3, :3].T @ arr[:3, :3], np.eye(3), atol=1e-4)
            or not np.isclose(np.linalg.det(arr[:3, :3]), 1.0, atol=1e-4)
        ):
            raise ValueError("invalid radar extrinsic")
        return np.linalg.inv(arr)


def _stamp(key: str) -> int:
    return int(Path(key).stem)


def _structures(points: Points) -> Points:
    radius2 = np.sum(points[:, :2] ** 2, axis=1)
    return points[
        (radius2 > 9) & (radius2 < 45**2) & (points[:, 2] > -1.35) & (points[:, 2] < 5)
    ]


def build(data: Recording, directory: Path) -> str:
    poses = data.poses(MAP, "lidar")
    first_us = _stamp(data.keys(MAP, "lidar")[0])
    origin = poses[first_us][:3, 3]
    builder = PriorBuilder()
    for sweep in data.lidar(MAP):
        points = project(_structures(sweep.xyz_m), poses[sweep.timestamp_ns // 1000])
        builder.add("lidar", sweep.timestamp_ns, points - origin)
    radar_poses = data.poses(MAP, "radar")
    for stamp, _, points in data.radar(MAP):
        planar = project(points, radar_poses[stamp // 1000])[:, :2] - origin[:2]
        builder.add("radar", stamp, planar)
    directory.mkdir()
    root = Path(__file__).resolve().parents[1]
    processor = (
        "qvet_autonomy/ingest/boreas_lidar.py",
        "qvet_autonomy/ingest/boreas_rt.py",
        "qvet_autonomy/world/localization_prior.py",
        "scripts/worldgraph_localization.py",
    )
    return builder.seal(
        directory,
        origin=(float(origin[0]), float(origin[1]), float(origin[2])),
        sources={
            "attribution": ATTRIBUTION,
            "map_visit": MAP,
            "processor_sha256": {path: sha256_file(root / path) for path in processor},
            "objects": {
                key: identity["sha256"]
                for key, identity in data.manifest["objects"].items()
                if key.startswith(f"{MAP}/")
            },
        },
    )


def _radar_at_current(
    radar: tuple[int, int, Points],
    history: list[tuple[int, Points]],
    extrinsic: Points,
) -> Points | None:
    t_ns, _, points = radar
    for (left, a), (right, b) in pairwise(history):
        if left <= t_ns <= right:
            w = (t_ns - left) / (right - left)
            pose = np.eye(4)
            rotations = Rotation.from_matrix(np.stack([a[:3, :3], b[:3, :3]]))
            pose[:3, :3] = Slerp([0.0, 1.0], rotations)(w).as_matrix()
            pose[:3, 3] = a[:3, 3] + w * (b[:3, 3] - a[:3, 3])
            transform = np.linalg.solve(history[-1][1], pose @ extrinsic)
            return project(points, transform)[:, :2]
    return None


def estimate(
    data: Recording,
    drive: str,
    matcher: CorridorMatcher,
    initial: Points,
    *,
    withheld_lidar_prior: bool = False,
) -> tuple[list[dict[str, object]], int]:
    """No scored reference poses enter this estimator."""
    config = KISSConfig()
    config.data.max_range = 70
    config.data.deskew = False  # selected scan cadence differs from native sweep period
    config.mapping.voxel_size = 0.55
    odometry = KissICP(config)
    corrections = {mode: initial.copy() for mode in MODES}
    history: list[tuple[int, Points]] = []
    observations = iter(data.radar(drive))
    following = next(observations, None)
    extrinsic = data.lidar_from_radar(drive)
    rows: list[dict[str, object]] = []
    peak_rss = 0
    for index, sweep in enumerate(data.lidar(drive)):
        lidar_end = sweep.timestamp_ns + int(max(0, sweep.relative_seconds.max()) * 1e9)
        newest = None
        while following is not None and following[1] <= lidar_end:
            newest, following = following, next(observations, None)
        start = time.perf_counter()
        odometry.register_frame(sweep.xyz_m, np.empty(0))
        step: Points = np.asarray(odometry.last_pose, dtype=np.float64)
        if not np.isfinite(step).all():
            raise ValueError("odometry did not produce a finite pose")
        history = [*history[-3:], (sweep.timestamp_ns, step)]
        radar_points = (
            _radar_at_current(newest, history, extrinsic)
            if newest is not None and sweep.timestamp_ns - newest[0] <= 400_000_000
            else None
        )
        elapsed_odometry = (time.perf_counter() - start) * 1000
        lidar_points = _structures(sweep.xyz_m)
        for mode in MODES:
            start = time.perf_counter()
            predicted = corrections[mode] @ step
            lidar = (
                matcher.lidar(lidar_points, predicted)
                if mode != "odometry" and not (withheld_lidar_prior and index % 4 >= 2)
                else None
            )
            radar = (
                matcher.radar(radar_points, lidar if lidar is not None else predicted)
                if mode == "radar_lidar_prior" and radar_points is not None
                else None
            )
            selected = radar if radar is not None else lidar
            if selected is not None:
                corrections[mode] = np.linalg.solve(step.T, selected.T).T
            pose = selected if selected is not None else predicted
            rows.append(
                {
                    "stamp_ns": str(sweep.timestamp_ns),
                    "mode": mode,
                    "pose": pose.tolist(),
                    "lidar_update": lidar is not None,
                    "radar_update": radar is not None,
                    "radar_available": radar_points is not None
                    and mode == "radar_lidar_prior",
                    "compute_ms": elapsed_odometry
                    + (time.perf_counter() - start) * 1000,
                }
            )
        peak_rss = max(peak_rss, psutil.Process().memory_info().rss)
    return rows, peak_rss


def evaluate(data: Recording, prior: LocalizationPrior, output: Path) -> None:
    matcher = CorridorMatcher(prior)
    measurements: dict[str, object] = {}
    trajectories: list[dict[str, object]] = []
    for drive in WINDOWS:
        if drive == MAP:
            continue
        reference = data.poses(drive, "lidar")
        first = reference[_stamp(data.keys(drive, "lidar")[0])].copy()
        first[:3, 3] -= prior.origin_enu_m
        for condition in ("recorded", "injected_initial", "withheld_lidar_prior"):
            initial = first.copy()
            if condition == "injected_initial":
                initial[:2, 3] += first[:2, 1] * 2.0
                initial[:3, :3] = (
                    Rotation.from_euler("z", 2.0, degrees=True).as_matrix()
                    @ initial[:3, :3]
                )
            rows, rss = estimate(
                data,
                drive,
                matcher,
                initial,
                withheld_lidar_prior=condition == "withheld_lidar_prior",
            )
            summaries = {}
            for mode in MODES:
                group = [row for row in rows if row["mode"] == mode]
                scores = []
                for row in group:
                    truth = reference[int(str(row["stamp_ns"])) // 1000].copy()
                    truth[:3, 3] -= prior.origin_enu_m
                    pose = np.asarray(row["pose"], dtype=np.float64)
                    offset = pose[:2, 3] - truth[:2, 3]
                    azimuth = yaw(truth)
                    along = float(offset @ np.array([np.cos(azimuth), np.sin(azimuth)]))
                    across = float(
                        offset @ np.array([-np.sin(azimuth), np.cos(azimuth)])
                    )
                    err = float(np.linalg.norm(offset))
                    heading = abs(
                        float(np.degrees(angle_difference(yaw(pose), azimuth)))
                    )
                    scores.append((err, along, across, heading))
                    trajectories.append(
                        {
                            "drive": drive,
                            "condition": condition,
                            "reference": truth[:3, 3].tolist(),
                            "error_m": err,
                            "along_m": along,
                            "across_m": across,
                            "yaw_error_deg": heading,
                            **row,
                        }
                    )
                errors = np.asarray(scores)
                step = 2  # approximately 0.83 s at the selected sweep cadence
                positions = np.asarray(
                    [row["pose"] for row in group], dtype=np.float64
                )[:, :2, 3]
                truth_positions = np.stack(
                    [
                        reference[int(str(row["stamp_ns"])) // 1000][:2, 3]
                        for row in group
                    ]
                )
                relative = (positions[step:] - positions[:-step]) - (
                    truth_positions[step:] - truth_positions[:-step]
                )
                en, lon, lat, heading = np.sqrt(np.mean(errors**2, axis=0))
                timing = np.asarray(
                    [row["compute_ms"] for row in group], dtype=np.float64
                )
                summaries[mode] = {
                    "scans": len(group),
                    "scheduled": len(data.keys(drive, "lidar")),
                    "rmse_m": float(en),
                    "along_rmse_m": float(lon),
                    "across_rmse_m": float(lat),
                    "yaw_rmse_deg": float(heading),
                    "rpe_two_sweeps_rmse_m": float(
                        np.sqrt(np.mean(np.sum(relative**2, axis=1)))
                    ),
                    "wrong_over_2m": int((errors[:, 0] > 2).sum()),
                    "wrong_after_map_update": sum(
                        bool(row["radar_update"] or row["lidar_update"]) and err > 2
                        for row, (err, *_rest) in zip(group, scores, strict=True)
                    ),
                    "lidar_updates": sum(bool(row["lidar_update"]) for row in group),
                    "radar_updates": sum(bool(row["radar_update"]) for row in group),
                    "radar_available": sum(
                        bool(row["radar_available"]) for row in group
                    ),
                    "compute_p50_ms": float(np.quantile(timing, 0.5)),
                    "compute_p95_ms": float(np.quantile(timing, 0.95)),
                    "sampled_process_peak_rss_bytes": rss,
                }
                print(drive, condition, mode, json.dumps(summaries[mode]), flush=True)
            measurements[f"{drive}/{condition}"] = summaries
    output.mkdir()
    with (output / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "drives": measurements,
                "libraries": {
                    key: importlib.metadata.version(key)
                    for key in ("kiss-icp", "small-gicp")
                },
            },
            stream,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
    with (output / "poses.jsonl").open("x", encoding="utf-8") as stream:
        for row in trajectories:
            stream.write(json.dumps(row, allow_nan=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("build", "evaluate", "query"):
        command = sub.add_parser(action)
        command.add_argument("prior", type=Path)
        if action == "query":
            command.add_argument("--center", nargs=2, type=float, required=True)
            command.add_argument("--radius", type=float, required=True)
            command.add_argument(
                "--modality", choices=["lidar", "radar"], required=True
            )
            command.add_argument("--limit", type=int, default=100)
        else:
            command.add_argument("inputs", type=Path)
            command.add_argument("--input-sha256", required=True)
        if action != "build":
            command.add_argument("--prior-sha256", required=True)
        if action == "evaluate":
            command.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        print(build(Recording(args.inputs, args.input_sha256), args.prior))
    else:
        prior = load_prior(args.prior, args.prior_sha256)
        if args.action == "query":
            rows = prior.query(
                tuple(args.center),
                args.radius,
                modality=args.modality,
                limit=args.limit,
            )
            print(
                json.dumps(
                    [
                        {
                            "x_m": float(row["x_m"]),
                            "y_m": float(row["y_m"]),
                            "z_m": None
                            if args.modality == "radar"
                            else float(row["z_m"]),
                            "last_ns": str(row["last_ns"]),
                            "scan_support": int(row["scan_support"]),
                        }
                        for row in rows
                    ],
                    allow_nan=False,
                )
            )
        else:
            evaluate(Recording(args.inputs, args.input_sha256), prior, args.output)


if __name__ == "__main__":
    main()
