"""Score recorded radar retrieval and corrections against a digest-pinned corridor."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from qvet_autonomy.ingest.boreas_rt import RESOLUTION_M, decode_polar_rows
from qvet_autonomy.localization.corridor import project, radar_alignment
from qvet_autonomy.localization.radar_match import Grid, normalized_shift
from qvet_autonomy.perception.doppler_velocity import estimate_sensor_velocity
from qvet_autonomy.world.localization_prior import Points, load_prior
from scripts.localization_inputs import ATTRIBUTION, MAP, WINDOWS
from scripts.worldgraph_localization import Recording, _stamp

CELL_M = 0.5
SIDE = 193
_MAX_SHIFT = 8


@dataclass(frozen=True, slots=True)
class RadarScan:
    stamp_us: int
    end_ns: int
    polar: Grid
    points: Points
    weights: Points
    peaks: Points
    bearings_rad: Points
    chirp_up: np.typing.NDArray[np.bool_]
    doppler_beta: float
    decode_ms: float


def _scans(source: Recording, visit: str, index: int | None = None) -> list[RadarScan]:
    settings = source.read(f"{visit}/calib/misc_calibrations.yaml").decode()
    offset = float(
        next(
            row.split()[1]
            for row in settings.splitlines()
            if row.startswith("radar_offset:")
        )
    )
    beta = float(
        next(
            row.split()[1]
            for row in settings.splitlines()
            if row.startswith("radar_doppler_beta:")
        )
    )
    scans = []
    keys = source.keys(visit, "radar")
    for key in keys if index is None else [keys[index]]:
        start = perf_counter()
        stamp = _stamp(key)
        with Image.open(io.BytesIO(source.read(key)), formats=["PNG"]) as png:
            if png.mode != "L" or png.height != 400 or not 400 <= png.width <= 8192:
                raise ValueError("unsupported radar image envelope")
            rows = np.asarray(png)
        decoded = decode_polar_rows(rows, stamp, range_offset_m=offset)
        encoder = rows[:, 8:10].copy().view("<u2").ravel()
        angles = encoder * np.pi / 2800
        bins = np.arange(64, min(rows.shape[1] - 11, 1100), 4)
        intensities = rows[:, 11 + bins]
        beam, col = np.where(intensities >= 75)
        ranges = bins[col] * RESOLUTION_M + offset
        scan_xy = np.column_stack(
            (ranges * np.cos(angles[beam]), ranges * np.sin(angles[beam]))
        )
        scans.append(
            RadarScan(
                stamp,
                decoded.scan_end_ns,
                rows[:, 11:1511].T.astype(np.float64),
                scan_xy,
                (intensities[beam, col].astype(np.float64) - 74) / 181.0,
                decoded.xyz_m[:, :2],
                angles,
                rows[:, 10] == 255,
                beta,
                (perf_counter() - start) * 1000,
            )
        )
    return scans


def _grid(points: Points, weights: Points, center: Points) -> Grid:
    pixels = np.rint((points - center) / CELL_M).astype(np.int64) + SIDE // 2
    valid = (pixels >= 0).all(axis=1) & (pixels < SIDE).all(axis=1)
    east, north = pixels[valid].T
    image = np.zeros((SIDE, SIDE))
    np.maximum.at(image, (north, east), weights[valid])
    gaussian_filter(image, sigma=0.8, output=image)
    return image


def _json_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _gate_summary(rows: list[dict[str, object]], name: str) -> dict[str, object]:
    errors = np.array([row[f"{name}_error_m"] for row in rows], dtype=np.float64)
    samples = np.array([row[f"{name}_ms"] for row in rows], dtype=np.float64)
    return {
        "scored": len(rows),
        "accepted": sum(bool(row[f"{name}_accepted"]) for row in rows),
        "accepted_over_2m": sum(
            bool(row[f"{name}_accepted"]) and bool(err > 2)
            for row, err in zip(rows, errors, strict=True)
        ),
        "rmse_with_abstentions_m": float(np.sqrt(np.mean(errors**2))),
        "median_error_m": float(np.median(errors)),
        "p95_error_m": float(np.quantile(errors, 0.95)),
        "p95_compute_ms": float(np.quantile(samples, 0.95)),
    }


def _velocity(
    source: Recording,
    visit: str,
    scans: list[RadarScan],
    poses: dict[int, Points],
    seeds: list[dict[str, object]],
    lidar_from_radar: Points,
) -> dict[str, object]:
    truth_rows = csv.DictReader(
        source.read(f"{visit}/applanix/radar_poses.csv").decode().splitlines()
    )
    truth = {
        int(row.get("GPSTime", row.get("ROSTime", "0"))): np.array(
            [float(row[key]) for key in ("vel_east", "vel_north", "vel_up")]
        )
        for row in truth_rows
    }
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
    rows: list[dict[str, object]] = []
    radar_velocities: dict[int, tuple[float, float]] = {}
    for scan in scans:
        observed = scan.stamp_us * 1000
        start = perf_counter()
        fit = estimate_sensor_velocity(
            scan.polar[100:1300].T,
            scan.bearings_rad,
            scan.chirp_up,
            beta=scan.doppler_beta,
            bin_metres=RESOLUTION_M,
        )
        elapsed = scan.decode_ms + (perf_counter() - start) * 1000
        if fit is not None:
            radar_velocities[scan.stamp_us] = fit.velocity_xy_mps
        previous = [item for item in odom if item[0] <= observed - 60_000_000]
        if len(previous) < 2:
            continue
        (a_ns, a), (b_ns, b) = previous[-2:]
        if not 0 < b_ns - a_ns <= 500_000_000 or observed - b_ns > 600_000_000:
            continue
        comparator = b[:3, :3].T @ (b[:3, 3] - a[:3, 3]) / ((b_ns - a_ns) / 1e9)
        actual = poses[scan.stamp_us][:3, :3].T @ truth[scan.stamp_us]
        baseline_error = float(np.linalg.norm(comparator[:2] - actual[:2]))
        error = (
            baseline_error
            if fit is None
            else float(np.linalg.norm(np.asarray(fit.velocity_xy_mps) - actual[:2]))
        )
        rows.append(
            {
                "stamp_ns": str(observed),
                "baseline_error_mps": baseline_error,
                "fallback_error_mps": error,
                "doppler_accepted": fit is not None,
                "doppler_xy_mps": None if fit is None else fit.velocity_xy_mps,
                "truth_xy_mps": actual[:2].tolist(),
                "decode_and_fit_ms": elapsed,
            }
        )
    return {
        "scans": len(scans),
        "matched": len(rows),
        "accepted": sum(bool(row["doppler_accepted"]) for row in rows),
        "odometry_rmse_mps": float(
            np.sqrt(np.mean([float(str(r["baseline_error_mps"])) ** 2 for r in rows]))
        ),
        "doppler_with_odometry_fallback_rmse_mps": float(
            np.sqrt(np.mean([float(str(r["fallback_error_mps"])) ** 2 for r in rows]))
        ),
        "decode_and_fit_p95_ms": float(
            np.quantile([float(str(r["decode_and_fit_ms"])) for r in rows], 0.95)
        ),
        "rows": rows,
        "injected_lidar_pose_outage": {
            str(delay_ms): _velocity_outages(
                scans, odom, radar_velocities, poses, delay_ms
            )
            for delay_ms in (0, 250, 750)
        },
    }


def _velocity_outages(
    scans: list[RadarScan],
    odom: list[tuple[int, Points]],
    velocities: dict[int, tuple[float, float]],
    reference: dict[int, Points],
    delay_ms: int,
) -> dict[str, object]:
    """Score non-overlapping three-sweep losses with frozen pre-outage heading."""
    errors: list[tuple[float, float]] = []
    windows: list[dict[str, object]] = []
    for index in range(1, len(scans) - 3, 3):
        first, *updates, last = scans[index : index + 4]
        start_ns, end_ns = first.stamp_us * 1000, last.stamp_us * 1000
        previous = [entry for entry in odom if entry[0] <= start_ns - 60_000_000]
        if len(previous) < 2:
            continue
        (a, before), (b, initial) = previous[-2:]
        if not 0 < b - a <= 500_000_000 or start_ns - b > 600_000_000:
            continue
        interval = (end_ns - start_ns) / 1e9
        velocity = (initial[:2, 3] - before[:2, 3]) / ((b - a) / 1e9)
        baseline = velocity * interval
        travelled = np.zeros(2)
        cursor = start_ns
        accepted = 0
        for scan in (first, *updates):
            available_ns = scan.end_ns + delay_ms * 1_000_000
            if not cursor < available_ns < end_ns:
                continue
            travelled += velocity * ((available_ns - cursor) / 1e9)
            if (motion := velocities.get(scan.stamp_us)) is not None:
                velocity = initial[:2, :2] @ np.asarray(motion)
                accepted += 1
            cursor = available_ns
        travelled += velocity * ((end_ns - cursor) / 1e9)
        actual = reference[last.stamp_us][:2, 3] - reference[first.stamp_us][:2, 3]
        held_error = float(np.linalg.norm(baseline - actual))
        radar_error = float(np.linalg.norm(travelled - actual))
        errors.append((held_error, radar_error))
        windows.append(
            {
                "duration_s": interval,
                "radar_updates": accepted,
                "hold_error_m": held_error,
                "radar_error_m": radar_error,
            }
        )
    if not errors:
        raise ValueError("no matched outage windows")
    hold_rmse, radar_rmse = np.sqrt(np.mean(np.square(errors), axis=0))
    return {
        "windows": len(windows),
        "hold_rmse_m": float(hold_rmse),
        "radar_rmse_m": float(radar_rmse),
        "window_details": windows,
        "availability_clock": "scan_end_plus_fixed_delay",
        "processing_delay_ms": delay_ms,
    }


def run(
    source: Recording,
    prior_path: Path,
    prior_hash: str,
    trajectory: Path,
    trajectory_hash: str,
    output: Path,
) -> dict[str, object]:
    upstream = import_module("radloc")
    if upstream.__version__ != "2.0.0":
        raise ValueError("use the reviewed RadLoc 2.0.0 revision")
    prior = load_prior(prior_path, prior_hash)
    with trajectory.open("rb") as stream:
        seed_bytes = stream.read(2 * 1024**2 + 1)
    if (
        len(seed_bytes) > 2 * 1024**2
        or hashlib.sha256(seed_bytes).hexdigest() != trajectory_hash
    ):
        raise ValueError("seed trajectory digest mismatch")
    seeds = [json.loads(line) for line in seed_bytes.splitlines()]
    database = upstream.PlaceDatabase(upstream.RetrievalParams(coarse_dims=12))
    reference = source.poses(MAP, "radar")
    map_scans = _scans(source, MAP)
    origin = np.asarray(prior.origin_enu_m)
    positions = np.stack([reference[s.stamp_us][:2, 3] - origin[:2] for s in map_scans])
    map_points = [
        project(s.points, reference[s.stamp_us]) - origin[:2] for s in map_scans
    ]
    profiles = np.stack(
        [s.polar.mean(axis=1).reshape(30, 50).mean(axis=1) for s in map_scans]
    )
    descriptors = np.stack([upstream.compute_descriptor(s.polar) for s in map_scans])
    for descriptor in descriptors:
        database.add(descriptor)
    database.build()
    # Independent consumer uses only the sealed descriptor payload and query scan.
    bundle = _json_bytes(
        {
            "schema": "qvet.radar_place_index/1",
            "rights": ATTRIBUTION,
            "prior_sha256": prior_hash,
            "origin_enu_m": origin.tolist(),
            "positions_enu_m": positions.tolist(),
            "timestamp_ns": [str(s.stamp_us * 1000) for s in map_scans],
            "descriptors": descriptors.tolist(),
            "evidence_class": "public_recorded_research",
            "commercial_eligible": False,
            "reward_eligible": False,
            "radloc_commit": "a4aa91ba2759e3425c70cd6285a20bc55ab4733c",
        }
    )
    bundle_hash = hashlib.sha256(bundle).hexdigest()
    summary: dict[str, object] = {}
    attempts: list[dict[str, object]] = []
    for visit in WINDOWS:
        if visit == MAP:
            continue
        radar_truth = source.poses(visit, "radar")
        sensor = source.lidar_from_radar(visit)
        # Pose selection uses only causal timestamp bounds, never score-time poses.
        decoded = _scans(source, visit)
        scores: list[tuple[float, float, float, float]] = []
        for scan in decoded:
            t0 = perf_counter()
            result = database.query(upstream.compute_descriptor(scan.polar))
            retrieval_ms = (perf_counter() - t0) * 1000
            t0 = perf_counter()
            profile = scan.polar.mean(axis=1).reshape(30, 50).mean(axis=1)
            by_profile = int(np.argmin(np.abs(profiles - profile).mean(axis=1)))
            profile_ms = (perf_counter() - t0) * 1000
            actual = radar_truth[scan.stamp_us][:2, 3] - origin[:2]
            candidate = int(result[0][0])
            scores.append(
                (
                    float(np.linalg.norm(positions[candidate] - actual)),
                    float(np.linalg.norm(positions[by_profile] - actual)),
                    retrieval_ms,
                    profile_ms,
                )
            )
        rec = np.array(scores)
        retrieval: dict[str, object] = {
            "queries": len(rec),
            "radloc_within_8m": int((rec[:, 0] <= 8).sum()),
            "profile_within_8m": int((rec[:, 1] <= 8).sum()),
            "radloc_median_m": float(np.median(rec[:, 0])),
            "profile_median_m": float(np.median(rec[:, 1])),
            "radloc_p95_ms": float(np.quantile(rec[:, 2], 0.95)),
            "profile_p95_ms": float(np.quantile(rec[:, 3], 0.95)),
        }
        combined: dict[str, object] = {
            "retrieval": retrieval,
            "derived_doppler_velocity": _velocity(
                source, visit, decoded, radar_truth, seeds, sensor
            ),
        }
        for case, seed_condition in (
            ("nominal", "recorded"),
            ("withheld_lidar", "withheld_lidar_prior"),
            ("offset_2m", "recorded"),
            ("wrong_40m", "recorded"),
        ):
            eligible = [
                row
                for row in seeds
                if row["drive"] == visit
                and row["condition"] == seed_condition
                and row["mode"] == "lidar_prior"
            ]
            elapsed = []
            rows = []
            for scan in decoded:
                start = perf_counter()
                # A later LiDAR midpoint is needed before transferring the older radar scan.
                after = next(
                    (
                        i
                        for i, row in enumerate(eligible)
                        if int(row["stamp_ns"]) >= scan.end_ns
                    ),
                    None,
                )
                if (
                    not after
                    or int(eligible[after]["stamp_ns"]) - scan.stamp_us * 1000
                    > 550_000_000
                ):
                    continue
                left, right = eligible[after - 1 : after + 1]
                left_ns, right_ns = int(left["stamp_ns"]), int(right["stamp_ns"])
                if not left_ns <= scan.stamp_us * 1000 <= right_ns:
                    continue
                if case == "withheld_lidar" and right["lidar_update"]:
                    continue
                pose = np.asarray(right["pose"], dtype=np.float64)
                previous = np.asarray(left["pose"], dtype=np.float64)
                weight = (scan.stamp_us * 1000 - left_ns) / (right_ns - left_ns)
                radar_seed = pose.copy()
                # Midpoint approximation: preserve the nearest causal LiDAR orientation.
                radar_seed[:3, 3] = previous[:3, 3] + weight * (
                    pose[:3, 3] - previous[:3, 3]
                )
                radar_seed = radar_seed @ sensor
                if case == "offset_2m":
                    radar_seed[:2, 3] += pose[:2, 1] * 2
                if case == "wrong_40m":
                    radar_seed[:2, 3] += (40, 40)
                center = radar_seed[:2, 3]
                common_ms = (perf_counter() - start) * 1000
                start = perf_counter()
                neighborhood = prior.query(
                    (float(center[0]), float(center[1])), 50, modality="radar"
                )
                sparse = np.column_stack(
                    (neighborhood["x_m"], neighborhood["y_m"])
                ).astype(np.float64)
                peak_positions = project(scan.peaks, radar_seed)
                if len(sparse):
                    coverage = float(
                        np.mean(cKDTree(sparse).query(peak_positions)[0] < 1.4)
                    )
                else:
                    coverage = 0.0
                peak_fit = radar_alignment(sparse, scan.peaks, radar_seed)
                sparse_ms = scan.decode_ms + common_ms + (perf_counter() - start) * 1000
                start = perf_counter()
                # Historical-only keyframes nearest the coarse position. Never use scoring truth.
                neighbors = np.argsort(
                    np.linalg.norm(positions - center, axis=1), kind="stable"
                )[:2]
                moving = _grid(project(scan.points, radar_seed), scan.weights, center)
                estimate = None
                for neighbor in neighbors:
                    idx = int(neighbor)
                    ref_grid = _grid(map_points[idx], map_scans[idx].weights, center)
                    shift = normalized_shift(ref_grid, moving, max_cells=_MAX_SHIFT)
                    if shift is not None and (
                        estimate is None or shift.score > estimate.score
                    ):
                        estimate = shift
                dense_ms = scan.decode_ms + common_ms + (perf_counter() - start) * 1000
                truth = radar_truth[scan.stamp_us][:2, 3] - origin[:2]
                dense = (
                    center
                    if estimate is None
                    else center
                    + CELL_M * np.array([estimate.east_cells, estimate.north_cells])
                )
                row = {
                    "visit": visit,
                    "case": case,
                    "radar_stamp_ns": str(scan.stamp_us * 1000),
                    "score_frame": "radar_origin_xy",
                    "sparse_initial_overlap": coverage,
                    "dense_score": None if estimate is None else estimate.score,
                    "seed_accepted": False,
                    "seed_ms": common_ms,
                    "seed_error_m": float(np.linalg.norm(center - truth)),
                    "sparse_accepted": peak_fit is not None,
                    "sparse_ms": sparse_ms,
                    "sparse_error_m": float(
                        np.linalg.norm(
                            (center if peak_fit is None else peak_fit[:2, 3]) - truth
                        )
                    ),
                    "dense_accepted": estimate is not None,
                    "dense_ms": dense_ms,
                    "dense_error_m": float(np.linalg.norm(dense - truth)),
                }
                rows.append(row)
                elapsed.append(right_ns - scan.end_ns)
            combined[case] = {
                "available_radar": len(decoded),
                "matched": len(rows),
                "unmatched": len(decoded) - len(rows),
                "initial_sparse_overlap_median": float(
                    np.median([r["sparse_initial_overlap"] for r in rows])
                ),
                "median_radar_arrival_lag_ms": float(np.median(elapsed) / 1e6),
                **{
                    name: _gate_summary(rows, name)
                    for name in ("seed", "sparse", "dense")
                },
            }
            attempts.extend(rows)
        summary[visit] = combined
    report: dict[str, object] = {
        "visits": summary,
        "place_index_sha256": bundle_hash,
        "place_index_bytes": len(bundle),
        "prior_total_bytes": sum(
            (prior_path / name).stat().st_size
            for name in ("release.json", "corridor.npy")
        ),
        "prior_sha256": prior_hash,
        "trajectory_sha256": trajectory_hash,
        "process_rss_bytes_at_end": psutil.Process().memory_info().rss,
    }
    metrics, diagnostics = _json_bytes(report), _json_bytes(attempts)
    output.mkdir()
    (output / "radar-place-index.json").write_bytes(bundle)
    (output / "metrics.json").write_bytes(metrics)
    (output / "attempts.json").write_bytes(diagnostics)
    return report


def query(path: Path, digest: str, source: Recording, visit: str, index: int) -> None:
    with path.open("rb") as stream:
        raw = stream.read(512 * 1024 + 1)
    if len(raw) > 512 * 1024 or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("radar place-index digest mismatch")
    payload = json.loads(raw)
    if (
        payload["schema"] != "qvet.radar_place_index/1"
        or payload["commercial_eligible"] is not False
        or payload["reward_eligible"] is not False
    ):
        raise ValueError("unsupported place index")
    upstream = import_module("radloc")
    db = upstream.PlaceDatabase(upstream.RetrievalParams(coarse_dims=12))
    for item in payload["descriptors"]:
        db.add(np.asarray(item))
    if visit == MAP or not 0 <= index < len(source.keys(visit, "radar")):
        raise ValueError("query requires a held-out radar scan")
    scan = _scans(source, visit, index)[0]
    result = db.query(upstream.compute_descriptor(scan.polar))
    print(
        json.dumps(
            {
                "index_sha256": digest,
                "origin_enu_m": payload["origin_enu_m"],
                "candidates": [
                    {
                        "offset_enu_m": payload["positions_enu_m"][int(i)],
                        "score": score,
                    }
                    for i, score in result[:3]
                ],
            },
            allow_nan=False,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("input_sha256")
    sub = parser.add_subparsers(dest="action", required=True)
    evaluate = sub.add_parser("evaluate")
    evaluate.add_argument("prior", type=Path)
    evaluate.add_argument("prior_sha256")
    evaluate.add_argument("trajectory", type=Path)
    evaluate.add_argument("trajectory_sha256")
    evaluate.add_argument("output", type=Path)
    read = sub.add_parser("query")
    read.add_argument("index_file", type=Path)
    read.add_argument("index_sha256")
    read.add_argument("visit")
    read.add_argument("--scan", type=int, default=0)
    args = parser.parse_args()
    source = Recording(args.input_dir, args.input_sha256)
    if args.action == "evaluate":
        print(
            json.dumps(
                run(
                    source,
                    args.prior,
                    args.prior_sha256,
                    args.trajectory,
                    args.trajectory_sha256,
                    args.output,
                ),
                indent=2,
            )
        )
    else:
        query(args.index_file, args.index_sha256, source, args.visit, args.scan)


if __name__ == "__main__":
    main()
