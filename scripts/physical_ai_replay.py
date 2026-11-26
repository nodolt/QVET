"""Run a Boreas research replay and write an opt-in WorldGraph perception layer."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import time
from importlib.metadata import version
from pathlib import Path

import duckdb
import numpy as np
import psutil
import pyarrow as pa
import pyarrow.parquet as pq
from jsonschema import Draft202012Validator

from qvet_autonomy.ingest.boreas_lidar import (
    LidarPose,
    LidarSweep,
    decode_sweep,
    read_poses,
)
from qvet_autonomy.world.research_layer import read_layer, write_layer
from scripts.physical_ai_data import OBJECTS
from scripts.physical_ai_models import Partition, classification, evaluated_model
from scripts.physical_ai_spatial import (
    ALIGNMENT_FEATURES,
    controlled_samples,
    local_cloud,
    odometry,
    paired_registration,
    transform,
)
from scripts.physical_ai_tracking import (
    PROPOSAL_FEATURES,
    Frame,
    TrackPoint,
    proposal_labels,
    read_frame,
    track_sequence,
    tracking_scores,
)
from tests.autonomy.bench_track_association import sequence

SPLITS = ("train", "validation", "test")
TOOLS = (
    "numpy",
    "scipy",
    "small-gicp",
    "kiss-icp",
    "stonesoup",
    "scikit-learn",
    "onnxruntime",
    "skl2onnx",
    "pyarrow",
    "duckdb",
)


class Inputs:
    def __init__(self, root: Path) -> None:
        self.root = root
        raw = (root / "inputs.json").read_bytes()
        self.manifest = json.loads(raw)
        if self.manifest.get("schema") != "qvet.boreas_research_inputs/1":
            raise ValueError("unsupported Boreas input manifest")
        self.digest = hashlib.sha256(raw).hexdigest()
        groups = self.manifest["spatial"]
        visits = [run for group in SPLITS for run in groups[group]["runs"]]
        if len(visits) != 6 or len(set(visits)) != 6:
            raise ValueError("registration partitions must hold out whole visits")
        if len({self.manifest["labels"][group]["scene"] for group in SPLITS}) != 3:
            raise ValueError("tracking partitions must hold out entire scenes")

    def read(self, key: str) -> bytes:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("input reference escaped the recorded-data root")
        reference = self.manifest["objects"][key]
        with path.open("rb") as stream:
            raw = stream.read(6 * 1024**2 + 1)
        if (
            len(raw) != reference["bytes"]
            or hashlib.sha256(raw).hexdigest() != reference["sha256"]
        ):
            raise ValueError(f"Boreas object digest mismatch: {key}")
        return raw

    def frames(self, run: str, stamps: list[int]) -> list[tuple[LidarSweep, LidarPose]]:
        if re.fullmatch(r"boreas-(?:[0-9-]+|objects-v1)", run) is None:
            raise ValueError("invalid Boreas release directory")
        calibration = np.loadtxt(
            self.read(f"{run}/calib/T_applanix_lidar.txt").decode().splitlines()
        )
        if (
            calibration.shape != (4, 4)
            or not np.isfinite(calibration).all()
            or not np.allclose(
                calibration[:3, :3].T @ calibration[:3, :3], np.eye(3), atol=1e-4
            )
        ):
            raise ValueError("invalid Boreas calibration")
        poses = {
            pose.timestamp_us: pose
            for pose in read_poses(self.read(f"{run}/applanix/lidar_poses.csv"))
        }
        return [
            (decode_sweep(self.read(f"{run}/lidar/{stamp}.bin"), stamp), poses[stamp])
            for stamp in stamps
        ]


def spatial(
    inputs: Inputs,
) -> tuple[dict[str, Partition], dict[str, object], list[dict[str, object]]]:
    layers: list[dict[str, object]] = []
    partitions: dict[str, Partition] = {}
    evidence: dict[str, object] = {}
    for group_index, split in enumerate(SPLITS):
        window = inputs.manifest["spatial"][split]
        first, second = window["runs"]
        a = inputs.frames(first, window["windows"][first])
        b = inputs.frames(second, window["windows"][second])
        anchor = a[0][1].world_from_sensor[:3, 3]
        first_clouds = [local_cloud(frame, pose, anchor) for frame, pose in a[:6]]
        second_clouds = [local_cloud(frame, pose, anchor) for frame, pose in b]
        features, labels, challenge, natural = [], [], [], []
        for index in (0, 2, 4):
            ca, cb = first_clouds[index], second_clouds[index]
            report, fit = paired_registration(
                ca, cb, first_clouds[index + 1], second_clouds[index + 1]
            )
            natural.append(report)
            rows, truth, faults = controlled_samples(
                ca, cb, 2003 + 19 * group_index + index
            )
            features.extend(rows)
            labels.extend(truth)
            challenge.extend(faults)
            if split == "test":
                points = second_clouds[index + 1][
                    :: max(1, len(second_clouds[index + 1]) // 72)
                ][:72]
                ref = first_clouds[index + 1][
                    :: max(1, len(first_clouds[index + 1]) // 72)
                ][:72]
                layers.append(
                    {
                        "reference_ns": str(a[index + 1][0].timestamp_ns),
                        "moving_ns": str(b[index + 1][0].timestamp_ns),
                        "fit_reference_ns": str(a[index][0].timestamp_ns),
                        "fit_moving_ns": str(b[index][0].timestamp_ns),
                        "candidate_transform": fit.matrix.tolist(),
                        "frame": "window_relative_enu_m",
                        "reference_xyz_m": ref.tolist(),
                        "pose_only_xyz_m": points.tolist(),
                        "candidate_xyz_m": transform(points, fit.matrix).tolist(),
                        "candidate_gate": "accepted_for_research"
                        if report["gicp_accepted"]
                        else "pose_only_fallback",
                        "residual_m": report["gicp_symmetric_median_m"],
                    }
                )
        partitions[split] = Partition(
            np.array(features),
            np.array(labels, dtype=np.float64),
            np.array(features)[:, 3],
        )
        evidence[split] = {
            "natural_pairs": natural,
            "controlled_cases": len(challenge),
            "fault_conditions": [
                "pose_error",
                "pose_error_and_limited_overlap",
                "pose_error_and_clutter",
            ],
            "known_pose_only_median_error_m": float(
                np.median([row["prior_error_m"] for row in challenge])
            ),
            "known_gicp_median_error_m": float(
                np.median([row["known_correction_error_m"] for row in challenge])
            ),
            "gicp_case_p95_ms": float(
                np.quantile([row["elapsed_ms"] for row in challenge], 0.95)
            ),
            "geometry_gate": classification(
                partitions[split].y,
                np.array([row["geometry_gate"] for row in challenge], dtype=np.float64),
                0.5,
            ),
            "cycle_gate": classification(
                partitions[split].y,
                np.array([row["cycle_gate"] for row in challenge], dtype=np.float64),
                0.5,
            ),
        }
        if split == "test":
            evidence["odometry"] = odometry(a)
            evidence["odometry_without_deskew"] = odometry(a, deskew=False)
        print(
            f"Spatial {split}: {len(natural)} real pairs, {len(challenge)} controlled cases",
            flush=True,
        )
    return partitions, evidence, layers


def detection_partitions(
    inputs: Inputs,
) -> tuple[dict[str, Partition], dict[str, list[Frame]]]:
    sets, parts = {}, {}
    for split in SPLITS:
        stamps = inputs.manifest["labels"][split]["stamps"]
        source = inputs.frames(OBJECTS, stamps)
        origin = source[0][1].world_from_sensor[:3, 3]
        frames = [
            read_frame(
                frame,
                pose,
                inputs.read(f"{OBJECTS}/labels_tracking/{stamp}.txt"),
                origin,
            )
            for (frame, pose), stamp in zip(source, stamps, strict=True)
        ]
        x = np.array(
            [proposal.features for frame in frames for proposal in frame.proposals],
            dtype=np.float64,
        )
        truth = np.array(
            [label for frame in frames for label in proposal_labels(frame)],
            dtype=np.float64,
        )
        parts[split] = Partition(x, truth, np.log1p(x[:, 0]) - np.log1p(x[:, 5]) * 0.30)
        sets[split] = frames
        print(
            f"Proposal {split}: {len(truth)} candidates, {int(truth.sum())} independently matched",
            flush=True,
        )
    return parts, sets


def compare_trackers(
    frames: list[tuple[int, tuple[tuple[float, float], ...]]],
    truth: list[tuple[tuple[str, tuple[float, float]], ...]],
) -> tuple[dict[str, dict[str, float | int | None]], list[list[TrackPoint]]]:
    report: dict[str, dict[str, float | int | None]] = {}
    for name, candidate in (
        ("last_position_greedy", False),
        ("stone_soup_kalman_mahalanobis_gnn", True),
    ):
        events, times = track_sequence(frames, global_assignment=candidate)
        report[name] = {
            **tracking_scores(events, truth),
            "p50_frame_ms": float(np.median(times)),
            "p95_frame_ms": float(np.quantile(times, 0.95)),
        }
    return report, events


def score_filtered_tracking(
    frames: list[Frame], scores: np.ndarray, cutoff: float
) -> dict[str, object]:
    offset = 0
    filtered = []
    for frame in frames:
        count = len(frame.proposals)
        allowed = scores[offset : offset + count] >= cutoff
        filtered.append(
            (
                frame.timestamp_ns,
                tuple(
                    item.xy
                    for item, keep in zip(frame.proposals, allowed, strict=True)
                    if keep
                ),
            )
        )
        offset += count
    if offset != len(scores):
        raise ValueError("proposal scores must match all recorded candidate counts")
    report, _ = compare_trackers(filtered, [frame.truth for frame in frames])
    return {
        "label": "post_hoc_composition_on_same_test_scene_not_independent_validation",
        "threshold_from_validation_only": cutoff,
        "input_proposals_before": offset,
        "input_proposals_after": sum(len(points) for _, points in filtered),
        **report,
    }


def synthetic_tracking() -> dict[str, object]:
    results = []
    for seed in range(100, 116):
        scene = sequence(seed)
        times = np.cumsum(
            [
                200_000_000 + ((seed + i * 7) % 5 - 2) * 15_000_000
                for i in range(len(scene))
            ]
        )
        frames = [
            (int(t), tuple(point for _, point in detections))
            for t, detections in zip(times, scene, strict=True)
        ]
        truth = [
            tuple(
                (str(label), point) for label, point in detections if label is not None
            )
            for detections in scene
        ]
        results.append(compare_trackers(frames, truth)[0])
    first = results[0]
    counts = (
        "truth",
        "predictions",
        "misses",
        "false_positives",
        "id_switches",
        "fragmentations",
        "identity_true_positives",
    )
    report: dict[str, object] = {}
    for name in first:
        rows = [result[name] for result in results]
        totals = {
            metric: sum(int(row[metric] or 0) for row in rows) for metric in counts
        }
        report[name] = {
            **totals,
            "median_scene_p95_frame_ms": float(
                np.median([float(row["p95_frame_ms"] or 0.0) for row in rows])
            ),
            "match_conditioned_identity_f1_at_2_25m": 2
            * totals["identity_true_positives"]
            / max(1, totals["truth"] + totals["predictions"]),
        }
    return report


def write_geoparquet(
    rows: list[dict[str, object]], directory: Path, origin_digest: str
) -> dict[str, object]:
    target = directory / "tracks.geoparquet"
    selection = [
        {
            "track_id": item["track_id"],
            "timestamp_ns": item["timestamp_ns"],
            "sigma_x_m": item["sigma_x_m"],
            "sigma_y_m": item["sigma_y_m"],
            "proposal_probability": item["proposal_probability"],
            "geometry": struct.pack("<BIdd", 1, 1, item["x_m"], item["y_m"]),
        }
        for item in rows
    ]
    geo = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {
            "geometry": {"encoding": "WKB", "geometry_types": ["Point"], "crs": None}
        },
    }
    schema = pa.schema(
        [
            ("track_id", pa.int32()),
            ("timestamp_ns", pa.int64()),
            ("sigma_x_m", pa.float64()),
            ("sigma_y_m", pa.float64()),
            ("proposal_probability", pa.float64()),
            ("geometry", pa.binary()),
        ],
        metadata={
            b"geo": json.dumps(geo).encode(),
            b"qvet_frame": b"clip_relative_enu_m",
            b"qvet_input_sha256": origin_digest.encode(),
        },
    )
    table = pa.Table.from_pylist(selection, schema=schema)
    pq.write_table(table, target, compression="zstd")
    recovered = pq.read_table(target)
    if not recovered.equals(table, check_metadata=True):
        raise ValueError("GeoParquet round trip changed track data or CRS metadata")
    with duckdb.connect(":memory:") as reader:
        proof = reader.execute(
            "SELECT count(*), count(DISTINCT track_id), sum(octet_length(geometry)) FROM read_parquet(?)",
            [str(target)],
        ).fetchone()
    if proof != (
        len(rows),
        len({item["track_id"] for item in rows}),
        21 * len(rows) if rows else None,
    ):
        raise ValueError(
            "independent DuckDB reader disagreed with the GeoParquet export"
        )
    return {
        "rows": len(rows),
        "independent_reader": "duckdb",
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "bytes": target.stat().st_size,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_directory", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    started = time.perf_counter()
    directory = args.output_directory.resolve()
    if (
        not directory.is_relative_to(Path(".tmp").resolve())
        or directory == Path(".tmp").resolve()
    ):
        parser.error("choose a dedicated ignored .tmp output directory")
    directory.mkdir(parents=True, exist_ok=False)
    source = Inputs(args.input_directory)
    spatial_parts, spatial_result, layers = spatial(source)
    alignment_model, probabilities = evaluated_model(
        "alignment", spatial_parts, ALIGNMENT_FEATURES, directory
    )
    for index, layer in enumerate(layers):
        layer["controlled_case_probabilities"] = probabilities[
            index * 18 : (index + 1) * 18
        ].tolist()
    detection_parts, recordings = detection_partitions(source)
    proposal_model, scores = evaluated_model(
        "proposal", detection_parts, PROPOSAL_FEATURES, directory
    )
    held_out = recordings["test"]
    tracking, events = compare_trackers(
        [(f.timestamp_ns, tuple(item.xy for item in f.proposals)) for f in held_out],
        [f.truth for f in held_out],
    )
    cutoff = proposal_model["threshold"]
    if not isinstance(cutoff, float):
        raise TypeError("expected a real validation threshold")
    filtered = score_filtered_tracking(held_out, scores, cutoff)
    recorded_rows: list[dict[str, object]] = []
    frame_offset = 0
    for frame, points in zip(held_out, events, strict=True):
        for point in points:
            assert point.sigma_xy_m is not None
            recorded_rows.append(
                {
                    "track_id": point.track_id,
                    "timestamp_ns": point.time_ns,
                    "x_m": point.xy[0],
                    "y_m": point.xy[1],
                    "sigma_x_m": point.sigma_xy_m[0],
                    "sigma_y_m": point.sigma_xy_m[1],
                    "proposal_probability": float(
                        scores[frame_offset + point.detection_index]
                    ),
                    "observation_index": point.detection_index,
                }
            )
        frame_offset += len(frame.proposals)
    columnar = write_geoparquet(recorded_rows, directory, source.digest)
    synthesis = synthetic_tracking()
    memory = psutil.Process().memory_info()
    result = {
        "source": source.manifest["attribution"],
        "bytes_acquired": source.manifest["bytes"],
        "partitions": {
            "spatial": source.manifest["spatial"],
            "tracking": source.manifest["labels"],
        },
        "runtime_versions": {key: version(key) for key in TOOLS},
        "spatial": spatial_result,
        "models": [alignment_model, proposal_model],
        "tracking_recorded": tracking,
        "tracking_synthetic_100_to_115": synthesis,
        "tracking_quality_ablation": filtered,
        "tracker_gate": "no increase in ID switches, misses or false positives on both evidence sets",
        "track_algorithm": "stonesoup_cv_kalman_mahalanobis_gnn/1",
        "track_frame": "clip_relative_enu_m",
        "track_uncertainty": "conditional Kalman position sigma, excludes ego and reference pose error",
        "track_type": "unclassified LiDAR cluster tracks; target IDs only used for scoring",
        "registration": layers,
        "tracks": [
            {**row, "timestamp_ns": str(row["timestamp_ns"])} for row in recorded_rows
        ],
        "columnar": columnar,
        "wall_time_s": time.perf_counter() - started,
        "rss_final_bytes": memory.rss,
        "rss_process_peak_bytes": getattr(memory, "peak_wset", None),
    }
    digest = write_layer(directory, result, source_sha256=source.digest)
    schema = (
        Path(__file__).resolve().parents[1]
        / "schemas/autonomy/qvet.perception_research.v1.json"
    )
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8"))).validate(
        read_layer(directory, expected_sha256=digest)
    )
    print(
        json.dumps(
            {
                "layer_sha256": digest,
                "recorded_track_points": len(recorded_rows),
                "registration_pairs": len(layers),
                "output": str(directory),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
