"""Acquire bounded, checksummed LiDAR and annotation windows from official Boreas."""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Lock

import numpy as np

from qvet_autonomy.ingest.boreas_lidar import LidarPose, read_poses

ROOT = "https://boreas.s3.amazonaws.com"
ATTRIBUTION = {
    "dataset": "Boreas Autonomous Driving Dataset and Boreas Objects V1, University of Toronto ASRL",
    "license": "CC BY 4.0",
    "reference": "https://registry.opendata.aws/boreas/",
    "source": ROOT,
}
VISITS = {
    "train": ("boreas-2020-11-26-13-58", "boreas-2020-12-01-13-26", 230),
    "validation": ("boreas-2020-12-18-13-44", "boreas-2021-01-15-12-17", 1900),
    "test": ("boreas-2021-01-19-15-08", "boreas-2021-09-02-11-42", 3550),
}
OBJECTS = "boreas-objects-v1"


class BoundedSource:
    def __init__(self, destination: Path, budget: int) -> None:
        self.destination = destination
        self.budget = budget
        self.objects: dict[str, dict[str, str | int]] = {}
        self.bytes = 0
        self.lock = Lock()

    def fetch(self, key: str, limit: int) -> bytes:
        target = self.destination / key
        url = f"{ROOT}/{key}"
        if target.is_file():
            with target.open("rb") as stream:
                data = stream.read(limit + 1)
            etag = ""
        else:
            with urllib.request.urlopen(url, timeout=30) as response:
                data = bytes(response.read(limit + 1))
                etag = response.headers.get("ETag", "").strip('"')
                size = response.headers.get("Content-Length")
                if size is not None and int(size) != len(data):
                    raise ValueError(f"incomplete or oversized Boreas object: {key}")
        if not 0 < len(data) <= limit:
            raise ValueError(f"Boreas object outside size budget: {key}")
        digest = hashlib.sha256(data).hexdigest()
        with self.lock:
            if key not in self.objects:
                if self.bytes + len(data) > self.budget:
                    raise ValueError(
                        f"recorded-data budget of {self.budget:,} bytes exceeded"
                    )
                self.bytes += len(data)
                self.objects[key] = {"sha256": digest, "bytes": len(data), "etag": etag}
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(data)
        return data

    def poses(self, run: str) -> tuple[LidarPose, ...]:
        self.fetch(f"{run}/calib/T_applanix_lidar.txt", 16_384)
        return read_poses(self.fetch(f"{run}/applanix/lidar_poses.csv", 4_000_000))


def _select_pairs(
    a: tuple[LidarPose, ...], b: tuple[LidarPose, ...], anchor: int, length: int
) -> tuple[int, int, float]:
    pivot = np.array([pose.world_from_sensor[:2, 3] for pose in a])
    other = np.array([pose.world_from_sensor[:2, 3] for pose in b[:-length]])
    for i in sorted(range(anchor - 100, anchor + 101), key=lambda j: abs(j - anchor)):
        distances = np.linalg.norm(other - pivot[i], axis=1)
        j = int(np.argmin(distances))
        if float(distances[j]) <= 5.0:
            return i, j, float(distances[j])
    raise ValueError(f"no overlapping Boreas segment near pose row {anchor}")


def _labels(start_us: int, end_us: int, count: int = 6) -> list[int]:
    query = urllib.parse.urlencode(
        {
            "list-type": 2,
            "prefix": f"{OBJECTS}/labels_tracking/",
            "start-after": f"{OBJECTS}/labels_tracking/{start_us - 1}.txt",
            "max-keys": 12,
        }
    )
    with urllib.request.urlopen(f"{ROOT}/?{query}", timeout=20) as response:
        tree = ET.fromstring(response.read(16_384))
    stamps = [int(Path(str(node.text)).stem) for node in tree.findall(".//{*}Key")]
    return [stamp for stamp in stamps if start_us <= stamp < end_us][:count]


def acquire(destination: Path, budget: int) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    source = BoundedSource(destination, budget)
    spatial = {}
    tasks: list[tuple[str, int]] = []
    for group, (first, second, anchor) in VISITS.items():
        a, b = source.poses(first), source.poses(second)
        length = 16 if group == "test" else 6
        i, j, gap = _select_pairs(a, b, anchor, length)
        windows = {
            first: [x.timestamp_us for x in a[i : i + length]],
            second: [x.timestamp_us for x in b[j : j + 6]],
        }
        spatial[group] = {
            "runs": [first, second],
            "windows": windows,
            "anchor_gap_m": gap,
        }
        for run, stamps in windows.items():
            tasks.extend((f"{run}/lidar/{stamp}.bin", 6 * 1024**2) for stamp in stamps)
    labels = {}
    source.poses(OBJECTS)
    source.fetch(f"{OBJECTS}/readme.txt", 50_000)
    rows = (
        source.fetch(f"{OBJECTS}/applanix/seqtimes.txt", 12_000).decode().splitlines()
    )
    scene_ranges = (range(3), range(3, 10), range(10, 24))
    for group, choices in zip(VISITS, scene_ranges, strict=True):
        for scene in choices:
            start, end = [
                int(Decimal(value) * 1_000_000) for value in rows[scene].split()
            ]
            stamps = _labels(start, end)
            if len(stamps) == 6:
                break
        else:
            raise ValueError(
                f"Boreas has no intact tracking clip in the fixed {group} range"
            )
        labels[group] = {"scene": scene, "stamps": stamps}
        for stamp in stamps:
            tasks.extend(
                (
                    (f"{OBJECTS}/labels_tracking/{stamp}.txt", 100_000),
                    (f"{OBJECTS}/lidar/{stamp}.bin", 6 * 1024**2),
                )
            )
    with ThreadPoolExecutor(8) as pool:
        for future in [pool.submit(source.fetch, key, limit) for key, limit in tasks]:
            future.result()
    manifest = {
        "schema": "qvet.boreas_research_inputs/1",
        "attribution": ATTRIBUTION,
        "spatial": spatial,
        "labels": labels,
        "bytes": source.bytes,
        "objects": source.objects,
    }
    with (destination / "inputs.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True, allow_nan=False)
    print(f"{source.bytes:,} bytes across {len(source.objects)} objects")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--budget-mb", type=int, default=250)
    args = parser.parse_args()
    destination = args.directory.resolve()
    if (
        not destination.is_relative_to(Path(".tmp").resolve())
        or destination == Path(".tmp").resolve()
    ):
        parser.error(
            "choose a dedicated directory inside the repository's ignored .tmp"
        )
    if (destination / "inputs.json").exists():
        parser.error("an input manifest already exists; use a new directory")
    if not 1 <= args.budget_mb <= 330:
        parser.error("budget must be between 1 MB and 330 MB")
    acquire(destination, args.budget_mb * 1_000_000)


if __name__ == "__main__":
    main()
