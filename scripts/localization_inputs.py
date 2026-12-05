"""Fetch frozen Boreas-RT repeat-visit windows, excluding cameras and labels."""

from __future__ import annotations

import argparse
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.multimodal_inputs import _fetch, _keys
from scripts.physical_ai_data import ROOT, BoundedSource

MAP = "boreas-2024-12-03-10-24"
WINDOWS = {
    MAP: (1733239543086548, 1733239565086548),
    "boreas-2024-12-10-12-07": (1733850505401154, 1733850524401154),
    "boreas-2024-12-23-17-01": (1734991349499401, 1734991368499401),
}
ATTRIBUTION = {
    "dataset": "Boreas Road Trip, University of Toronto ASRL",
    "license": "CC BY 4.0",
    "license_url": "https://github.com/utiasASRL/pyboreas/blob/master/DATA_LICENSE.md",
    "reference": "https://github.com/utiasASRL/pyboreas/blob/master/DATA_RT_REFERENCE.md",
    "source": ROOT,
}


def acquire(directory: Path, budget: int) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(directory).free < budget + 256 * 1024**2:
        raise ValueError("insufficient cache headroom")
    source = BoundedSource(directory, budget)
    inventory: dict[str, dict[str, list[str]]] = {}
    tasks: dict[str, int] = {}
    for drive, (start, end) in WINDOWS.items():
        observations = {}
        for sensor, count in (("lidar", 240), ("radar", 100)):
            listed = _keys(drive, sensor, start_us=start, count=count)
            kept = [key for key in listed if int(Path(key).stem) < end][::4]
            if len(kept) < 15 or int(Path(listed[-1]).stem) < end:
                raise ValueError(f"incomplete repeat-visit window: {drive}/{sensor}")
            observations[sensor] = kept
            tasks.update(
                (key, (4 if sensor == "radar" else 6) * 1024**2) for key in kept
            )
        inventory[drive] = observations
        for key in (
            "applanix/lidar_poses.csv",
            "applanix/radar_poses.csv",
            "calib/T_radar_lidar.txt",
            "calib/misc_calibrations.yaml",
        ):
            tasks[f"{drive}/{key}"] = 12 * 1024**2
    with ThreadPoolExecutor(max_workers=4) as pools:
        for future in [
            pools.submit(_fetch, source, key, cap) for key, cap in tasks.items()
        ]:
            future.result()
    with (directory / "inputs.json").open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "schema": "qvet.boreas_rt_localization_inputs/1",
                "attribution": ATTRIBUTION,
                "map": MAP,
                "windows": inventory,
                "objects": source.objects,
                "bytes": source.bytes,
            },
            stream,
            sort_keys=True,
        )
    print(f"{source.bytes:,} bytes across {len(source.objects)} objects")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if Path(".tmp").resolve() not in directory.parents:
        parser.error("use a dedicated directory inside ignored .tmp")
    if (directory / "inputs.json").exists():
        parser.error("input inventory already sealed")
    acquire(directory, 1_200_000_000)


if __name__ == "__main__":
    main()
