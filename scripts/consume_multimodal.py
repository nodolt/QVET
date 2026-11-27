"""Verify a pinned research release and prepare held-out occupancy features."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import duckdb

from qvet_autonomy.world.multimodal_release import verify_release


def consume(
    directory: Path,
    digest: str,
    *,
    drive: str,
    north_east: tuple[float, ...],
    start_ns: int,
    end_ns: int,
) -> dict[str, object]:
    manifest = verify_release(directory, digest)
    splits = manifest["split"]
    if not isinstance(splits, dict) or splits.get(drive) != "test":
        raise ValueError("choose a held-out drive recorded in the release")
    west, south, east, north = north_east
    if not all(math.isfinite(v) for v in north_east) or west >= east or south >= north:
        raise ValueError("invalid local ENU bounding box")
    if not 0 <= start_ns < end_ns <= 2**63 - 1:
        raise ValueError("invalid UTC nanosecond time range")
    with duckdb.connect() as db:
        locations, frames, tracks = (
            str(directory / f"{name}.parquet")
            for name in ("points", "frames", "tracks")
        )
        result = db.execute(
            """
            WITH next_lidar AS (
              SELECT frame_ns, radar_ns IS NOT NULL AS radar_paired FROM read_parquet(?)
              WHERE drive = ? AND lidar_ns IS NOT NULL
                AND frame_ns BETWEEN ? AND ?
            ),
            sequence AS (
              SELECT frame_ns, radar_paired, lead(frame_ns) OVER (ORDER BY frame_ns) AS next_ns
              FROM next_lidar
            ),
            cells AS (
              SELECT frame_ns AS frame, floor(east_m) AS e, floor(north_m) AS n,
                     bool_or(modality = 'lidar') AS lidar,
                     bool_or(modality = 'radar') AS radar,
                     bool_or(cross_sensor_support IS TRUE) AS agrees
              FROM read_parquet(?)
              WHERE drive = ? AND frame_ns BETWEEN ? AND ?
                AND east_m BETWEEN ? AND ? AND north_m BETWEEN ? AND ?
              GROUP BY 1, 2, 3
            )
            SELECT count(*) AS example_cells,
                   count(DISTINCT s.frame_ns) AS paired_source_frames,
                   count_if(a.radar) AS radar_cells,
                   count_if(a.lidar) AS lidar_cells,
                   count_if(b.lidar IS TRUE) AS occupied_in_next_lidar,
                   count_if(a.radar AND NOT a.lidar) AS radar_only_cells,
                   count_if(a.lidar AND NOT a.radar) AS lidar_only_cells,
                   count_if(a.agrees) AS cross_supported_cells,
                   count_if(a.radar AND b.lidar IS TRUE) AS radar_cells_reobserved,
                   count_if(a.lidar AND b.lidar IS TRUE) AS lidar_cells_reobserved,
                   count_if(a.agrees AND b.lidar IS TRUE) AS supported_cells_reobserved
            FROM sequence s JOIN cells a ON a.frame = s.frame_ns
            LEFT JOIN cells b ON b.frame = s.next_ns AND a.e = b.e AND a.n = b.n
            WHERE s.radar_paired AND s.next_ns IS NOT NULL
              AND s.next_ns - s.frame_ns <= 150000000
            """,
            [
                frames,
                drive,
                start_ns,
                end_ns,
                locations,
                drive,
                start_ns,
                end_ns,
                west,
                east,
                south,
                north,
            ],
        )
        row = result.fetchone()
        if row is None or not row[0] or result.description is None:
            raise ValueError(
                "filter returned no sequence of consecutive occupancy examples"
            )
        columns = [record[0] for record in result.description]
        trajectory = db.execute(
            """
            SELECT count(*), count(DISTINCT track_id), count_if(radar_nearby IS NULL)
            FROM read_parquet(?) WHERE drive = ? AND time_ns BETWEEN ? AND ?
            AND east_m BETWEEN ? AND ? AND north_m BETWEEN ? AND ?
            """,
            [tracks, drive, start_ns, end_ns, west, east, south, north],
        ).fetchone()
        availability = db.execute(
            """
            SELECT count_if(radar_ns IS NULL), count_if(lidar_ns IS NULL)
            FROM read_parquet(?) WHERE drive = ? AND frame_ns BETWEEN ? AND ?
            """,
            [frames, drive, start_ns, end_ns],
        ).fetchone()
        assert trajectory is not None and availability is not None
    return {
        "drive": drive,
        "verified_release_sha256": digest,
        "task": "predict next LiDAR observation from present one-metre occupancy features",
        "evaluation_target": "next recorded LiDAR sweep, not physical ground truth",
        **dict(zip(columns, row, strict=True)),
        "track_rows_in_region": trajectory[0],
        "tracks_in_region": trajectory[1],
        "track_rows_without_radar": trajectory[2],
        "frames_without_radar": availability[0],
        "frames_without_lidar": availability[1],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--drive", required=True)
    parser.add_argument(
        "--bounds", type=float, nargs=4, required=True, metavar=("W", "S", "E", "N")
    )
    parser.add_argument("--start-ns", type=int, default=0)
    parser.add_argument("--end-ns", type=int, default=2**63 - 1)
    args = parser.parse_args()
    print(
        json.dumps(
            consume(
                args.release,
                args.sha256,
                drive=args.drive,
                north_east=tuple(args.bounds),
                start_ns=args.start_ns,
                end_ns=args.end_ns,
            ),
            sort_keys=True,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
