"""Replay fixed Boreas-RT windows and seal an isolated WorldGraph research release."""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from qvet_autonomy.ingest.boreas_lidar import LidarPose, decode_sweep, read_poses
from qvet_autonomy.ingest.boreas_rt import decode_rt_radar
from qvet_autonomy.perception.synchrony import (
    PoseWindow,
    match_frames,
    planar_support,
    validate_transform,
)
from qvet_autonomy.world.multimodal_release import sha256_file, write_manifest
from scripts.physical_ai_tracking import Frame, read_frame, track_sequence

TIME_GATE_NS = 65_000_000
SUPPORT_RADIUS_M = 0.75
PROTOCOL = "boreas-rt-planar-support/1"
FRAME = pa.schema(
    [
        ("drive", pa.string()),
        ("split", pa.string()),
        ("frame_ns", pa.int64()),
        ("radar_ns", pa.int64()),
        ("lidar_ns", pa.int64()),
        ("radar_source", pa.string()),
        ("lidar_source", pa.string()),
        ("radar_returns", pa.int32()),
        ("lidar_returns", pa.int32()),
        ("radar_supported", pa.int32()),
        ("lidar_supported", pa.int32()),
    ]
)
POINT = pa.schema(
    [
        ("drive", pa.string()),
        ("frame_ns", pa.int64()),
        ("measurement_ns", pa.int64()),
        ("modality", pa.string()),
        ("east_m", pa.float64()),
        ("north_m", pa.float64()),
        ("up_m", pa.float64()),
        ("power_u8", pa.uint8()),
        ("chirp_up", pa.bool_()),
        ("radial_velocity_mps", pa.float64()),
        ("cross_sensor_support", pa.bool_()),
    ],
    metadata={
        b"coordinate_frame": b"Boreas-RT local ENU per drive; not EPSG:4326",
        b"provenance": b"pose-projected recorded returns; radar elevation unobserved",
    },
)
TRACK = pa.schema(
    [
        ("drive", pa.string()),
        ("time_ns", pa.int64()),
        ("track_id", pa.int32()),
        ("east_m", pa.float64()),
        ("north_m", pa.float64()),
        ("sigma_east_m", pa.float64()),
        ("sigma_north_m", pa.float64()),
        ("velocity_east_mps", pa.float64()),
        ("velocity_north_mps", pa.float64()),
        ("radar_nearby", pa.bool_()),
        ("association", pa.string()),
    ],
    metadata={
        b"provenance": b"model-derived class-agnostic LiDAR tracks, not ground truth",
        b"uncertainty": b"uncalibrated Kalman state standard deviation",
    },
)


def replay(
    source: Path, target: Path, *, experiment: str | None = None
) -> dict[str, object]:
    manifest_path = source / "inputs.json"
    manifest = json.loads(manifest_path.read_bytes())
    if (
        manifest["schema"] != "qvet.boreas_rt_research_inputs/1"
        or len(manifest["windows"]) != 4
    ):
        raise ValueError("expected four fixed Boreas-RT input windows")
    for key, entry in manifest["objects"].items():
        path = (source / key).resolve()
        if (
            source not in path.parents
            or path.stat().st_size != entry["bytes"]
            or sha256_file(path) != entry["sha256"]
        ):
            raise ValueError(f"Boreas-RT source digest mismatch: {key}")
    metrics: dict[str, object] = {}
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        work = Path(temp) / "release"
        work.mkdir()
        with (
            pq.ParquetWriter(work / "points.parquet", POINT) as points,
            pq.ParquetWriter(work / "frames.parquet", FRAME) as frames,
            pq.ParquetWriter(work / "tracks.parquet", TRACK) as tracks,
        ):
            for drive, window in manifest["windows"].items():
                metrics[drive] = _drive(
                    source,
                    drive,
                    window["split"],
                    window["radar"],
                    window["lidar"],
                    points,
                    frames,
                    tracks,
                )
        (work / "sources.json").write_bytes(manifest_path.read_bytes())
        root = Path(__file__).resolve().parents[1]
        code = (
            "scripts/multimodal_replay.py",
            "scripts/physical_ai_tracking.py",
            "scripts/physical_ai_spatial.py",
            "qvet_autonomy/ingest/boreas.py",
            "qvet_autonomy/ingest/boreas_rt.py",
            "qvet_autonomy/ingest/boreas_lidar.py",
            "qvet_autonomy/perception/synchrony.py",
            "qvet_autonomy/world/multimodal_release.py",
            "requirements-autonomy-research.txt",
        )
        digest = write_manifest(
            work,
            {
                "protocol": PROTOCOL,
                "rights": manifest["attribution"],
                "coordinate_reference": "Boreas-RT local ENU in metres per drive",
                "time_reference": "UTC epoch nanoseconds; source clock uncertainty unknown",
                "pair_tolerance_ns": TIME_GATE_NS,
                "planar_support_radius_m": SUPPORT_RADIUS_M,
                "independent_target_ground_truth": False,
                "tracking": "LiDAR Stone Soup, radar proximity is a feature only",
                "learned_tracking_evaluation_sha256": experiment,
                "code_sha256": {name: sha256_file(root / name) for name in code},
                "split": {d: w["split"] for d, w in manifest["windows"].items()},
            },
        )
        if target.exists():
            raise FileExistsError(target)
        work.rename(target)
    return {"release_sha256": digest, "drives": metrics}


def _drive(
    root: Path,
    drive: str,
    split: str,
    radar_keys: list[str],
    lidar_keys: list[str],
    points: pq.ParquetWriter,
    frames: pq.ParquetWriter,
    tracks: pq.ParquetWriter,
) -> dict[str, object]:
    radar = {int(Path(k).stem) * 1000: k for k in radar_keys}
    lidar = {int(Path(k).stem) * 1000: k for k in lidar_keys}
    source = root / drive
    ref_poses = read_poses((source / "applanix/lidar_poses.csv").read_bytes())
    radar_poses = read_poses((source / "applanix/radar_poses.csv").read_bytes())
    first, last = min(min(radar), min(lidar)), max(max(radar), max(lidar))
    selected_poses = [
        p
        for p in ref_poses
        if first - 400_000_000 <= p.timestamp_us * 1000 <= last + 400_000_000
    ]
    if len(selected_poses) < 2:
        raise ValueError("Boreas-RT pose window is incomplete")
    poses = PoseWindow(
        np.array([p.timestamp_us * 1000 for p in selected_poses], dtype=np.int64),
        np.stack([p.world_from_sensor for p in selected_poses]),
    )
    radar_from_lidar = np.loadtxt(source / "calib/T_radar_lidar.txt")
    validate_transform(radar_from_lidar)
    lidar_from_radar = np.linalg.inv(radar_from_lidar)
    reference = {p.timestamp_us * 1000: p for p in radar_poses}
    comparable_ns = np.array(sorted(set(reference) & radar.keys()), dtype=np.int64)
    if not len(comparable_ns):
        raise ValueError("no independent sensor-frame pose cross-check")
    origins = poses.project(
        comparable_ns, np.zeros((len(comparable_ns), 3)), lidar_from_radar
    )
    ref_origins = np.stack(
        [reference[t].world_from_sensor[:3, 3] for t in comparable_ns]
    )
    residual = float(np.max(np.linalg.norm(origins - ref_origins, axis=1)))
    if residual > 0.12:
        raise ValueError(
            f"radar calibration chain failed pose cross-check: {residual:.3f} m"
        )
    text = (source / "calib/misc_calibrations.yaml").read_text(encoding="utf-8")
    offset = next(
        float(line.split("#", 1)[0].split(":", 1)[1])
        for line in text.splitlines()
        if line.startswith("radar_offset:")
    )
    pairs = match_frames(
        tuple(sorted(radar)), tuple(sorted(lidar)), tolerance_ns=TIME_GATE_NS
    )
    proposals: list[Frame] = []
    nearby: dict[int, np.ndarray] = {}
    point_counts = {
        "radar_returns": 0,
        "lidar_returns": 0,
        "radar_supported": 0,
        "lidar_supported": 0,
    }
    durations = []
    for r_ns, l_ns in pairs:
        started = time.perf_counter()
        rx, rt = np.empty((0, 3)), np.empty(0, dtype=np.int64)
        lx, lt = np.empty((0, 3)), np.empty(0, dtype=np.int64)
        scan = None
        if r_ns is not None:
            scan = decode_rt_radar(
                (root / radar[r_ns]).read_bytes(), r_ns // 1000, range_offset_m=offset
            )
            rx, rt = (
                poses.project(scan.time_ns, scan.xyz_m, lidar_from_radar),
                scan.time_ns,
            )
        if l_ns is not None:
            sweep = decode_sweep((root / lidar[l_ns]).read_bytes(), l_ns // 1000)
            indices = np.arange(0, len(sweep.xyz_m), 16)
            xyz = sweep.xyz_m[indices]
            distance = np.linalg.norm(xyz[:, :2], axis=1)
            keep = (
                (distance >= 3)
                & (distance <= 60)
                & (xyz[:, 2] >= -1.35)
                & (xyz[:, 2] <= 3)
            )
            offsets = sweep.relative_seconds[indices][keep]
            if np.any(np.abs(offsets) > 0.15):
                raise ValueError("LiDAR returns outside acquisition time bound")
            lt = l_ns + np.rint(offsets * 1e9).astype(np.int64)
            lx = poses.project(lt, xyz[keep], np.eye(4))
            # Tracking proposals use the midpoint reference and retain their own provenance.
            ref = next(p for p in ref_poses if p.timestamp_us * 1000 == l_ns)
            proposals.append(
                read_frame(
                    sweep,
                    LidarPose(ref.timestamp_us, ref.world_from_sensor),
                    b"",
                    np.zeros(3),
                )
            )
            if r_ns is not None:
                nearby[l_ns] = rx
        rm = (
            planar_support(rx, lx, radius_m=SUPPORT_RADIUS_M)
            if len(rx)
            else np.empty(0)
        )
        lm = (
            planar_support(lx, rx, radius_m=SUPPORT_RADIUS_M)
            if len(lx)
            else np.empty(0)
        )
        frame_ns = min(t for t in (r_ns, l_ns) if t is not None)
        if scan is not None:
            _write_points(
                points,
                drive,
                frame_ns,
                "radar",
                rx,
                rt,
                scan.power_u8.tolist(),
                scan.chirp_up.tolist(),
                rm >= 0,
                l_ns is not None,
            )
        if l_ns is not None:
            _write_points(
                points,
                drive,
                frame_ns,
                "lidar",
                lx,
                lt,
                None,
                None,
                lm >= 0,
                r_ns is not None,
            )
        counts = {
            "radar_returns": len(rx),
            "lidar_returns": len(lx),
            "radar_supported": int(np.sum(rm >= 0)),
            "lidar_supported": int(np.sum(lm >= 0)),
        }
        for key, count in counts.items():
            point_counts[key] += count
        frames.write_table(
            pa.Table.from_pylist(
                [
                    {
                        "drive": drive,
                        "split": split,
                        "frame_ns": frame_ns,
                        "radar_ns": r_ns,
                        "lidar_ns": l_ns,
                        "radar_source": radar[r_ns] if r_ns is not None else None,
                        "lidar_source": lidar[l_ns] if l_ns is not None else None,
                        **counts,
                    }
                ],
                schema=FRAME,
            )
        )
        durations.append((time.perf_counter() - started) * 1000)
    outputs, tracking_ms = track_sequence(
        [
            (frame.timestamp_ns, tuple(proposal.xy for proposal in frame.proposals))
            for frame in sorted(proposals, key=lambda f: f.timestamp_ns)
        ],
        global_assignment=True,
    )
    rows = []
    for frame in outputs:
        for point in frame:
            support = None
            if point.time_ns in nearby:
                xy = np.array([[*point.xy, 0.0]])
                support = bool(
                    planar_support(xy, nearby[point.time_ns], radius_m=1.5)[0] >= 0
                )
            rows.append(
                {
                    "drive": drive,
                    "time_ns": point.time_ns,
                    "track_id": point.track_id,
                    "east_m": point.xy[0],
                    "north_m": point.xy[1],
                    "sigma_east_m": point.sigma_xy_m[0] if point.sigma_xy_m else None,
                    "sigma_north_m": point.sigma_xy_m[1] if point.sigma_xy_m else None,
                    "velocity_east_mps": point.velocity_xy_mps[0]
                    if point.velocity_xy_mps
                    else None,
                    "velocity_north_mps": point.velocity_xy_mps[1]
                    if point.velocity_xy_mps
                    else None,
                    "radar_nearby": support,
                    "association": "lidar_stone_soup",
                }
            )
    tracks.write_table(pa.Table.from_pylist(rows, schema=TRACK))
    skew = [abs(a - b) / 1e6 for a, b in pairs if a is not None and b is not None]
    return {
        **point_counts,
        "pairs": len(skew),
        "radar_only_frames": len(radar) - len(skew),
        "lidar_only_frames": len(lidar) - len(skew),
        "max_midpoint_skew_ms": max(skew, default=None),
        "extrinsic_pose_crosscheck_max_m": residual,
        "track_rows": len(rows),
        "track_rows_with_radar_nearby": sum(
            row["radar_nearby"] is True for row in rows
        ),
        "decode_project_export_ms_p50_p95": np.quantile(
            durations, [0.5, 0.95]
        ).tolist(),
        "tracking_ms_p50_p95": np.quantile(tracking_ms, [0.5, 0.95]).tolist(),
    }


def _write_points(
    writer: pq.ParquetWriter,
    drive: str,
    frame_ns: int,
    modality: str,
    xyz: np.ndarray,
    times: np.ndarray,
    power: list[int] | None,
    chirp: list[bool] | None,
    support: np.ndarray,
    compared: bool,
) -> None:
    n = len(times)
    writer.write_table(
        pa.Table.from_pydict(
            {
                "drive": [drive] * n,
                "frame_ns": [frame_ns] * n,
                "measurement_ns": times,
                "modality": [modality] * n,
                "east_m": xyz[:, 0],
                "north_m": xyz[:, 1],
                "up_m": xyz[:, 2] if modality == "lidar" else [None] * n,
                "power_u8": power if power is not None else [None] * n,
                "chirp_up": chirp if chirp is not None else [None] * n,
                "radial_velocity_mps": [None] * n,
                "cross_sensor_support": support if compared else [None] * n,
            },
            schema=POINT,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--learned-evaluation", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if Path(".tmp").resolve() not in output.parents or output.exists():
        parser.error("choose a new release directory inside ignored .tmp")
    result = replay(
        args.inputs.resolve(),
        output,
        experiment=sha256_file(args.learned_evaluation)
        if args.learned_evaluation
        else None,
    )
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
