"""Acquire fixed, bounded Boreas-RT sensor windows without camera data."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.physical_ai_data import ROOT, BoundedSource

RUNS = {
    "validation": ("boreas-2024-12-03-10-24", "boreas-2024-12-04-12-08"),
    "test": ("boreas-2024-12-10-12-07", "boreas-2024-12-23-17-01"),
}
CALIBRATION = (
    "calib/T_radar_lidar.txt",
    "calib/T_applanix_lidar.txt",
    "calib/T_applanix_dmu.txt",
    "calib/misc_calibrations.yaml",
    "applanix/lidar_poses.csv",
    "applanix/radar_poses.csv",
    "applanix/gps_post_process.csv",
    "imu/dmu_imu_infilled.csv",
)


def _fetch(source: BoundedSource, key: str, limit: int) -> bytes:
    for attempt in range(3):
        try:
            return source.fetch(key, limit)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)
    raise RuntimeError("unreachable fetch state")


def _keys(run: str, sensor: str, *, start_us: int = 0, count: int) -> list[str]:
    prefix = f"{run}/{sensor}/"
    query = urllib.parse.urlencode(
        {
            "list-type": 2,
            "prefix": prefix,
            "start-after": f"{prefix}{start_us}" if start_us else prefix,
            "max-keys": count,
        }
    )
    with urllib.request.urlopen(f"{ROOT}/?{query}", timeout=30) as response:
        tree = ET.fromstring(response.read(100_000))
    keys = [node.text for node in tree.findall(".//{*}Key")]
    suffix = ".png" if sensor == "radar" else ".bin"
    if len(keys) != count:
        raise ValueError(f"incomplete fixed window for {run}/{sensor}")
    return [
        f"{prefix}{int(Path(key).stem)}{suffix}"
        for key in keys
        if key is not None and key.startswith(prefix) and key.endswith(suffix)
    ]


def acquire(directory: Path, budget: int) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    source = BoundedSource(directory, budget)
    tasks: list[tuple[str, int]] = []
    windows = {}
    for split, runs in RUNS.items():
        for run in runs:
            first = int(Path(_keys(run, "radar", count=1)[0]).stem)
            start = first + 30_000_000
            radar_keys = _keys(run, "radar", start_us=start, count=12)
            lidar_keys = _keys(run, "lidar", start_us=start - 150_000, count=33)
            if len(radar_keys) != 12 or len(lidar_keys) != 33:
                raise ValueError("unexpected sensor objects in fixed window")
            windows[run] = {"split": split, "radar": radar_keys, "lidar": lidar_keys}
            tasks.extend((key, 6 * 1024**2) for key in radar_keys + lidar_keys)
            tasks.extend((f"{run}/{key}", 160 * 1024**2) for key in CALIBRATION)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for future in [pool.submit(_fetch, source, key, limit) for key, limit in tasks]:
            future.result()
    with (directory / "inputs.json").open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "schema": "qvet.boreas_rt_research_inputs/1",
                "attribution": {
                    "dataset": "Boreas Road Trip (University of Toronto ASRL)",
                    "license": "CC BY 4.0",
                    "license_url": "https://github.com/utiasASRL/pyboreas/blob/master/DATA_LICENSE.md",
                    "reference": "https://github.com/utiasASRL/pyboreas/blob/master/DATA_RT_REFERENCE.md",
                    "source": ROOT,
                },
                "selection": "fixed four drives, first radar stamp plus 30 seconds",
                "windows": windows,
                "bytes": source.bytes,
                "objects": source.objects,
            },
            stream,
            indent=2,
            sort_keys=True,
        )
    print(f"{source.bytes:,} bytes across {len(source.objects)} objects")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--budget-mb", type=int, default=1500)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if Path(".tmp").resolve() not in directory.parents:
        parser.error("choose a dedicated directory within ignored .tmp")
    if (directory / "inputs.json").exists() or not 1 <= args.budget_mb <= 1800:
        parser.error("use an unsealed input directory and a budget of at most 1800 MB")
    acquire(directory, args.budget_mb * 1_000_000)


if __name__ == "__main__":
    main()
