"""Replay a sealed Boreas-RT release with asynchronous joint object updates."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import duckdb
import numpy as np
import psutil
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.cluster import DBSCAN

from qvet_autonomy.perception.fusion import Array, Detection, FusionTracker
from qvet_autonomy.world.multimodal_release import (
    PAYLOADS,
    sha256_file,
    verify_release,
    write_manifest,
)
from qvet_autonomy.world.occupancy_examples import examples, frame_cells

_MODES = ("radar", "lidar", "joint")


def _detections(sensor: str, points: Array, source: str) -> list[Detection]:
    if len(points) < 5:
        return []
    _, ids = np.unique(np.floor(points[:, :2] / 0.45), axis=0, return_index=True)
    samples = points[ids[:10_000], :2]
    groups = DBSCAN(eps=1.35 if sensor == "radar" else 0.82, min_samples=4).fit_predict(
        samples
    )
    proposals: list[tuple[int, Detection]] = []
    for group in sorted(set(groups) - {-1}):
        cluster = samples[groups == group]
        if len(cluster) < 5 or float(np.ptp(cluster, axis=0).max()) > 9:
            continue
        e, n = np.median(cluster, axis=0)
        proposals.append(
            (
                len(cluster),
                Detection(
                    sensor,
                    float(e),
                    float(n),
                    1.1 if sensor == "radar" else 0.48,
                    source,
                ),
            )
        )
    return [d for _, d in sorted(proposals, key=lambda p: -p[0])[:96]]


def run(parent: Path, output: Path, expected_sha256: str) -> dict[str, object]:
    manifest = verify_release(parent, expected_sha256)
    split = manifest["split"]
    if (
        not isinstance(split, dict)
        or len(split) != 4
        or set(split.values()) != {"validation", "test"}
    ):
        raise ValueError("expected fixed four-drive Boreas-RT split")
    root = Path(__file__).resolve().parents[1]
    code = (
        "qvet_autonomy/perception/fusion.py",
        "qvet_autonomy/world/occupancy_examples.py",
        "scripts/fusion_replay.py",
        "qvet_autonomy/world/multimodal_release.py",
    )
    report: dict[str, object] = {}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp, duckdb.connect() as db:
        work = Path(tmp) / "release"
        work.mkdir()
        for name in PAYLOADS:
            shutil.copyfile(parent / name, work / name)
        ticks = []
        features = []
        peak_rss = psutil.Process().memory_info().rss
        for drive, role in sorted(split.items()):
            started = time.perf_counter()
            frames = db.execute(
                """SELECT frame_ns, radar_ns, lidar_ns, radar_source, lidar_source
                   FROM read_parquet(?) WHERE drive=? ORDER BY frame_ns LIMIT 513""",
                [str(parent / "frames.parquet"), drive],
            ).fetchall()
            points = db.execute(
                """SELECT frame_ns, modality, measurement_ns, east_m, north_m
                   FROM read_parquet(?) WHERE drive=? LIMIT 400001""",
                [str(parent / "points.parquet"), drive],
            ).fetchall()
            if len(frames) > 512 or len(points) > 400_000:
                raise ValueError("clip exceeds bounded replay budget")
            groups: dict[tuple[int, str], list[tuple[int, float, float]]] = defaultdict(
                list
            )
            for frame, sensor, stamp, east, north in points:
                groups[frame, sensor].append((stamp, east, north))
            snapshots, events = [], []
            for frame, radar_ns, lidar_ns, rs, ls in frames:
                coordinates: dict[str, Array | None] = {"radar": None, "lidar": None}
                finish = [frame]
                lidar_start = None
                for sensor, ns, source in (
                    ("radar", radar_ns, rs),
                    ("lidar", lidar_ns, ls),
                ):
                    if ns is None:
                        continue
                    sweep = groups[frame, sensor]
                    if not sweep:
                        continue
                    xy = np.array([(e, n) for _, e, n in sweep], dtype=np.float64)
                    coordinates[sensor] = xy
                    finish.append(max(row[0] for row in sweep))
                    if sensor == "lidar":
                        lidar_start = min(row[0] for row in sweep)
                    events.append((ns, sensor, _detections(sensor, xy, source)))
                snapshots.append(
                    frame_cells(
                        frame,
                        max(finish),
                        coordinates["radar"],
                        coordinates["lidar"],
                        lidar_start,
                    )
                )
            preprocessing_ms = (time.perf_counter() - started) * 1000
            modes: dict[str, object] = {}
            for mode in _MODES:
                tracks = FusionTracker()
                start_track = time.perf_counter()
                distinct: set[int] = set()
                updates = coasts = joint = 0
                for ns, sensor, proposals in sorted(events, key=lambda e: (e[0], e[1])):
                    for state in tracks.advance(
                        ns, proposals if mode in (sensor, "joint") else []
                    ):
                        ticks.append({"drive": drive, "mode": mode, **asdict(state)})
                        distinct.add(state.track_id)
                        coasts += state.coasting
                        updates += not state.coasting
                        joint += state.modalities == 3 and not state.coasting
                modes[mode] = {
                    "tracks": len(distinct),
                    "updated": updates,
                    "coasting": coasts,
                    "dual_source_updates": joint,
                    "tracking_ms": (time.perf_counter() - start_track) * 1000,
                }
            start_examples = len(features)
            features.extend(
                {
                    "drive": drive,
                    "split": "train" if role == "validation" else "test",
                    **row,
                }
                for row in examples(snapshots)
            )
            peak_rss = max(peak_rss, psutil.Process().memory_info().rss)
            report[drive] = {
                "events": len(events),
                "examples": len(features) - start_examples,
                "extract_and_cluster_ms": preprocessing_ms,
                "tracking": modes,
            }
        pq.write_table(pa.Table.from_pylist(ticks), work / "joint_tracks.parquet")
        pq.write_table(pa.Table.from_pylist(features), work / "occupancy.parquet")
        digest = write_manifest(
            work,
            {
                **{
                    key: manifest[key]
                    for key in (
                        "rights",
                        "coordinate_reference",
                        "time_reference",
                        "split",
                    )
                },
                "parent_manifest_sha256": expected_sha256,
                "code_sha256": {name: sha256_file(root / name) for name in code},
                "track_contract": "qvet.planar_async_tracks/1",
                "measurement_uncertainty": "heuristic, not calibrated",
                "tracking_class": "unlabeled proposals; no object truth",
                "occupancy_contract": "qvet.causal_reobservation/1",
                "training_split": {
                    d: "train" if role == "validation" else "test"
                    for d, role in split.items()
                },
                "target": "first LiDAR sweep starting strictly after the input scans ended",
            },
            fused=True,
        )
        work.rename(output)
    return {"sha256": digest, "drives": report, "sampled_process_rss_bytes": peak_rss}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or Path(".tmp").resolve() not in output.parents:
        parser.error("choose a new directory in ignored .tmp")
    print(
        json.dumps(
            run(args.parent, output, args.sha256), sort_keys=True, allow_nan=False
        )
    )


if __name__ == "__main__":
    main()
