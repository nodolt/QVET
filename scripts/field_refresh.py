"""Score a byte-budgeted corridor refresh against independently revisited geometry."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Literal

import lz4.frame
import numpy as np
import psutil
from scipy.spatial import cKDTree

from qvet_autonomy.collection.planner import Opportunity, plan_collection
from qvet_autonomy.ingest.boreas_lidar import decode_sweep
from qvet_autonomy.localization.corridor import project
from qvet_autonomy.world.localization_prior import Points, PriorBuilder, load_prior
from scripts.localization_inputs import ATTRIBUTION, MAP, WINDOWS
from scripts.worldgraph_localization import Recording, _stamp, _structures

CELL_M = 10.0
BUDGET_PCTS = (40, 55, 69)
HIT_RADIUS_M = 0.5
MIN_SEGMENT_RECALL = 0.5
ENVELOPE_BYTES = 300  # Assumed request/response overhead, not a network trace.
Strategy = Literal["uniform", "demand"]


@dataclass(frozen=True, slots=True)
class Packet:
    index: int
    station_m: float
    wire_bytes: int
    quality_bps: int


def select(
    packets: tuple[Packet, ...],
    budget: int,
    shared_bytes: int,
    *,
    strategy: Strategy,
) -> tuple[Packet, ...]:
    if not packets or budget <= shared_bytes:
        return ()
    remaining = budget - shared_bytes
    selected: list[Packet] = []
    if strategy == "uniform":
        average = sum(item.wire_bytes for item in packets) / len(packets)
        count = min(len(packets), int(remaining / average))
        if not count:
            return ()
        midpoints = [
            packets[(2 * i + 1) * len(packets) // (2 * count)] for i in range(count)
        ]
        for item in midpoints:
            if item.wire_bytes <= remaining:
                selected.append(item)
                remaining -= item.wire_bytes
    else:
        unsent = {str(item.index): item for item in packets}
        cells = tuple(sorted({str(int(item.station_m // CELL_M)) for item in packets}))
        while unsent:
            plan = plan_collection(
                tuple(
                    Opportunity(
                        ident,
                        str(int(item.station_m // CELL_M)),
                        0,
                        item.quality_bps,
                        item.wire_bytes,
                    )
                    for ident, item in unsent.items()
                ),
                target_cells=cells,
                baseline={},
                minimum_quality_bps=1000,
                bounty_atomic=1_000_000,
                now_ns=0,
                byte_budget=remaining,
                spend_budget_atomic=1_000_000,
            )
            if not plan.selected:
                break
            selected.extend(unsent.pop(item.opportunity_id) for item in plan.selected)
            remaining -= plan.total_bytes
    return tuple(sorted(selected, key=lambda item: item.index))


def _cloud(rows: np.typing.NDArray[np.void]) -> Points:
    cloud = np.empty((len(rows), 3), dtype=np.float64)
    for index, name in enumerate(("x_m", "y_m", "z_m")):
        cloud[:, index] = rows[name]
    return cloud


def _seal(
    output: Path,
    origins: Points,
    version: str,
    scans: list[tuple[int, Points, str]],
    input_digest: str,
) -> tuple[str, Points]:
    output.mkdir()
    builder = PriorBuilder()
    for stamp, points, _ in scans:
        builder.add("lidar", stamp, points)
    digest = builder.seal(
        output,
        origin=(float(origins[0]), float(origins[1]), float(origins[2])),
        sources={
            "attribution": ATTRIBUTION,
            "visit": version,
            "inputs_sha256": input_digest,
            "scan_sha256": {str(stamp): sha for stamp, _, sha in scans},
        },
    )
    return digest, _cloud(load_prior(output, digest).rows)


def _distance(positions: Points) -> Points:
    stations = np.empty(len(positions), dtype=np.float64)
    stations[0] = 0.0
    np.cumsum(
        np.linalg.norm(np.diff(positions[:, :2], axis=0), axis=1), out=stations[1:]
    )
    return stations


def _score(
    tree: cKDTree,
    validation: Points,
    positions: Points,
) -> dict[str, float | int]:
    hits = tree.query(validation, distance_upper_bound=HIT_RADIUS_M)[0] < np.inf
    stations = _distance(positions)
    nearest = cKDTree(positions[:, :2]).query(validation[:, :2])[1]
    covered = 0.0
    recalls: list[float] = []
    for start in np.arange(0, stations[-1], CELL_M):
        end = min(start + CELL_M, stations[-1])
        points = (stations[nearest] >= start) & (stations[nearest] <= end)
        recall = float(np.mean(hits[points])) if points.any() else 0.0
        recalls.append(recall)
        if recall >= MIN_SEGMENT_RECALL:
            covered += float(end - start)
    return {
        "reference_landmarks": len(validation),
        "recovered_fraction": float(np.mean(hits)),
        "weakest_segment_fraction": min(recalls),
        "accepted_km": covered / 1000,
        "driven_km": float(stations[-1]) / 1000,
    }


def run(inputs: Path, input_sha256: str, output: Path) -> dict[str, object]:
    source = Recording(inputs, input_sha256)
    output.mkdir()
    start = perf_counter()
    positions = {visit: source.poses(visit, "lidar") for visit in WINDOWS}
    map_keys = source.keys(MAP, "lidar")
    origin = positions[MAP][_stamp(map_keys[0])][:3, 3]
    path = np.array([positions[MAP][_stamp(key)][:3, 3] for key in map_keys]) - origin
    stations = _distance(path)
    calibration = source.read(f"{MAP}/calib/T_radar_lidar.txt")
    shared_bytes = len(calibration) + ENVELOPE_BYTES
    scans: list[tuple[int, Points, str]] = []
    packets: list[Packet] = []
    for index, key in enumerate(map_keys):
        raw = source.read(key)
        stamp = _stamp(key)
        sweep = decode_sweep(raw, stamp)
        matrix = positions[MAP][stamp]
        points = _structures(sweep.xyz_m)
        world = project(points, matrix) - origin
        digest = hashlib.sha256(raw).digest()
        packet = struct.pack("<Q16d32s", sweep.timestamp_ns, *matrix.flat, digest)
        wire = len(packet) + len(lz4.frame.compress(raw)) + ENVELOPE_BYTES
        quality = min(10_000, round(10_000 * len(points) / len(sweep.xyz_m)))
        packets.append(Packet(index, float(stations[index]), wire, quality))
        scans.append((sweep.timestamp_ns, world, digest.hex()))
    all_packets = tuple(packets)
    total_bytes = shared_bytes + sum(item.wire_bytes for item in all_packets)
    validation = {}
    for visit in sorted(set(WINDOWS) - {MAP}):
        keys = source.keys(visit, "lidar")
        path_test = (
            np.array([positions[visit][_stamp(key)][:3, 3] for key in keys]) - origin
        )
        builder_path = output / f"reference-{visit}"
        holdout = []
        for key in keys:
            stamp = _stamp(key)
            raw = source.read(key)
            points = project(
                _structures(decode_sweep(raw, stamp).xyz_m), positions[visit][stamp]
            )
            holdout.append(
                (stamp * 1000, points - origin, hashlib.sha256(raw).hexdigest())
            )
        _, cloud = _seal(builder_path, origin, visit, holdout, input_sha256)
        validation[visit] = (cloud, path_test)
    strategies = {"full": all_packets}
    for percent in BUDGET_PCTS:
        budget = total_bytes * percent // 100
        for strategy in ("uniform", "demand"):
            strategies[f"{strategy}-{percent}"] = select(
                all_packets, budget, shared_bytes, strategy=strategy
            )
    results = {}
    for case, retained in strategies.items():
        release_sha, points = _seal(
            output / case,
            origin,
            MAP,
            [scans[item.index] for item in retained],
            input_sha256,
        )
        tree = cKDTree(points)
        wire = shared_bytes + sum(item.wire_bytes for item in retained)
        observations = {}
        for visit, (cloud, route) in validation.items():
            metrics = _score(tree, cloud, route)
            km = float(metrics["accepted_km"])
            observations[visit] = {
                **metrics,
                "bytes_per_accepted_km": wire / km if km else None,
            }
        results[case] = {
            "bytes": wire,
            "scans": len(retained),
            "release_sha256": release_sha,
            "retained_indices": [item.index for item in retained],
            "visits": observations,
        }
    elapsed = perf_counter() - start
    return {
        "inputs_sha256": input_sha256,
        "window_seconds": (scans[-1][0] - scans[0][0]) / 1e9,
        "mapping_distance_km": float(stations[-1]) / 1000,
        "envelope_bytes_assumed": ENVELOPE_BYTES,
        "packet_peak_bytes": max(item.wire_bytes for item in all_packets),
        "elapsed_seconds": elapsed,
        "process_rss_bytes_at_end": psutil.Process().memory_info().rss,
        "treat_as_eligible_for_payment": False,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("input_sha256")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if Path(".tmp").resolve() not in args.output.resolve().parents:
        parser.error("write research artifacts under ignored .tmp")
    report = run(args.inputs, args.input_sha256, args.output)
    with (args.output / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    main()
