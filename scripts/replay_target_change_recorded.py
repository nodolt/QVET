"""Check target observability on frozen Boreas-RT visits, without change labels."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from qvet_autonomy.ingest.boreas_lidar import decode_sweep
from qvet_autonomy.ingest.boreas_rt import PolarReturns, decode_rt_radar
from qvet_autonomy.world.ray_change import classify_support
from qvet_autonomy.world.ray_evidence import F64, classify
from scripts.corridor_consumer import evidence_bytes
from scripts.localization_inputs import MAP, WINDOWS
from scripts.replay_ray_evidence import project_rays, project_timed_points
from scripts.worldgraph_localization import Recording

INDICES = (4, 14, 24, 34)
MAX_PAIR_SKEW_US = 125_000


def _pinned(path: Path, sha: str) -> bytes:
    raw = evidence_bytes(path, 4 * 1024**2)
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("cached research artifact digest mismatch")
    return raw


def run(recording: Recording, prior_raw: bytes, pool_raw: bytes) -> dict[str, object]:
    started = perf_counter()
    prior: dict[str, dict[int, F64]] = {}
    for line in prior_raw.splitlines():
        row = json.loads(line)
        if row["condition"] != "recorded" or row["mode"] != "lidar_prior":
            continue
        pose = np.asarray(row["pose"], dtype=np.float64)
        stamp = int(row["stamp_ns"]) // 1000
        per_visit = prior.setdefault(str(row["drive"]), {})
        if stamp in per_visit or pose.shape != (4, 4) or not np.isfinite(pose).all():
            raise ValueError("invalid frozen LiDAR prior")
        per_visit[stamp] = pose

    pool = json.loads(pool_raw)
    boxes = np.array(pool["targets"], dtype=np.float64)
    if pool["schema"] != "qvet.ray_replay/1" or boxes.shape != (24, 7):
        raise ValueError("unexpected predeclared targets")
    # Historical published map poses establish the coordinate origin only.
    map_keys = recording.keys(MAP, "lidar")
    map_poses, map_digest = recording.poses_verified(MAP, "lidar")
    first_us = int(Path(map_keys[0]).stem)
    old_anchor = max(
        stamp for stamp in map_poses if stamp <= int(Path(map_keys[3]).stem)
    )
    boxes[:, :3] += map_poses[old_anchor][:3, 3] - map_poses[first_us][:3, 3]
    boxes[:, 3:6] += map_poses[old_anchor][:3, 3] - map_poses[first_us][:3, 3]

    visit_support: list[set[int]] = []
    radar_only: list[set[int]] = []
    samples = []
    radar_scans = 0
    radar_returns = 0
    radar_nonzero_z = 0
    radar_with_velocity = 0
    radar_with_beam_times = 0
    sealed_inputs = {"historical_lidar_poses": map_digest}
    for drive in sorted(set(WINDOWS) - {MAP}):
        poses = prior[drive]
        lidar_keys = recording.keys(drive, "lidar")
        radar_keys = recording.keys(drive, "radar")
        extrinsic = recording.lidar_from_radar(drive)
        calib_key = f"{drive}/calib/misc_calibrations.yaml"
        calibration, sealed_inputs[calib_key] = recording.read_verified(calib_key)
        matrix_key = f"{drive}/calib/T_radar_lidar.txt"
        _, sealed_inputs[matrix_key] = recording.read_verified(matrix_key)
        (offset,) = [
            float(s.split()[1])
            for s in calibration.decode().splitlines()
            if s.startswith("radar_offset:")
        ]
        hits: set[int] = set()
        planar: set[int] = set()
        lidar_stamps = [int(Path(key).stem) for key in lidar_keys]
        paired: dict[int, PolarReturns] = {}
        # Add time-aligned windows using timestamps only, before looking at targets.
        # Keep the original pool windows so both coverage questions remain visible.
        for radar_key in radar_keys:
            radar_stamp = int(Path(radar_key).stem)
            if not any(0 <= stamp - radar_stamp <= 325_000 for stamp in lidar_stamps):
                continue
            raw, sealed_inputs[radar_key] = recording.read_verified(radar_key)
            scan = decode_rt_radar(raw, radar_stamp, range_offset_m=offset)
            radar_scans += 1
            radar_returns += len(scan.xyz_m)
            radar_nonzero_z += int(np.count_nonzero(scan.xyz_m[:, 2]))
            radar_with_velocity += int(scan.radial_velocity_mps is not None)
            radar_with_beam_times += int(len(np.unique(scan.time_ns)) > 1)
            choices = [
                i
                for i, stamp in enumerate(lidar_stamps)
                if 0 <= stamp * 1000 - scan.scan_end_ns <= MAX_PAIR_SKEW_US * 1000
            ]
            if choices:
                i = choices[0]
                if i not in paired or scan.scan_end_ns > paired[i].scan_end_ns:
                    paired[i] = scan
            if len(paired) >= 4:
                break
        for i in sorted(set(INDICES) | paired.keys()):
            key = lidar_keys[i]
            stamp = lidar_stamps[i]
            raw, sealed_inputs[key] = recording.read_verified(key)
            lidar = project_rays(decode_sweep(raw, stamp), poses, np.zeros(3))
            status = [classify_support(col) for col in classify(lidar, boxes).T]
            hits.update(i for i, value in enumerate(status) if value == "occupied")
            # Freeze the same prior and time window for LiDAR and radar. No reference pose substitution.
            radar_count = 0
            if i in paired:
                scan = paired[i]
                local = scan.xyz_m @ extrinsic[:3, :3].T + extrinsic[:3, 3]
                radar = project_timed_points(
                    local,
                    (scan.time_ns - stamp * 1000) / 1e9,
                    stamp,
                    poses,
                    np.zeros(3),
                    sensor_origin=extrinsic[:3, 3],
                    sensor_code=2,
                )
                radar_count = len(radar)
                for idx, box in enumerate(boxes):
                    point = radar[:, 3:5]
                    if np.any(
                        np.all(
                            (box[:2] + box[6] <= point) & (point <= box[3:5] - box[6]),
                            axis=1,
                        )
                    ):
                        planar.add(idx)
            samples.append(
                {
                    "visit": drive,
                    "window_index": i,
                    "lidar_returns": len(lidar),
                    "radar_projected_returns": radar_count,
                    "archive_window": i in INDICES,
                    "paired_scan": i in paired,
                    "lidar_target_support": status,
                }
            )
        visit_support.append(hits)
        radar_only.append(planar - hits)
    both_visits = set.intersection(*visit_support)
    return {
        "evidence": "recorded target observability; same rig and corridor, no independent change truth",
        "motion_prior": "frozen lidar_prior, pose stamp as availability bound; no held-out INS reseeding",
        "trial_windows": samples,
        "decoded_radar": {
            "scans": radar_scans,
            "returns_before_pairing": radar_returns,
            "nonzero_z": radar_nonzero_z,
            "scans_with_range_rate": radar_with_velocity,
            "scans_with_multiple_beam_times": radar_with_beam_times,
        },
        "input_sha256": sealed_inputs,
        "target_count": len(boxes),
        "lidar_occupied_targets_by_visit": [sorted(hits) for hits in visit_support],
        "lidar_targets_supported_in_both_visits": sorted(both_visits),
        "radar_planar_candidates_without_lidar_support": [
            sorted(hits) for hits in radar_only
        ],
        "eligible_radar_rescues": 0,
        "independently_resolvable_upper_bound": 0,
        "radar_gate": "3D footprint requires measured elevation or independently established matching surface; planar peaks supply neither",
        "blocked_measurement": "One independently mounted, time-synchronized revisit with positive, unoccluded LiDAR support at the pinned target.",
        "mission_ranking": "not run: a single rig cannot meet the independent-observation gate",
        "elapsed_ms": round((perf_counter() - started) * 1000, 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("inventory_sha256")
    parser.add_argument("prior", type=Path)
    parser.add_argument("prior_sha256")
    parser.add_argument("pool", type=Path)
    parser.add_argument("pool_sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = run(
        Recording(args.recordings, args.inventory_sha256),
        _pinned(args.prior, args.prior_sha256),
        _pinned(args.pool, args.pool_sha256),
    )
    data.update(
        {
            "inventory_sha256": args.inventory_sha256,
            "prior_sha256": args.prior_sha256,
            "pool_sha256": args.pool_sha256,
        }
    )
    wire = json.dumps(data, sort_keys=True) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(wire)
    print(wire, end="")


if __name__ == "__main__":
    main()
