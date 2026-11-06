import argparse
import json
import math
import tracemalloc
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from timeit import repeat

from qvet_autonomy.contracts.world_tile import WorldTileV1
from qvet_autonomy.world.store import WorldGraphStore
from tests.autonomy.test_world_store import _tile


def uniform() -> None:
    bounds = {
        "min_latitude": -1.0,
        "max_latitude": 1.0,
        "min_longitude": -1.0,
        "max_longitude": 1.0,
    }
    tile_count = 1_000
    page_size = 20
    repeats, queries = 7, 10
    ids = tuple(f"tile:enu:0:0:{index:064x}" for index in range(tile_count))
    entitled = frozenset(ids[::4])
    fixture = _tile(session="benchmark-session", chunk="benchmark-chunk")
    with (
        TemporaryDirectory() as directory,
        WorldGraphStore(Path(directory) / "worldgraph.sqlite3") as store,
    ):
        for tile_id in ids:
            store.publish(replace(fixture, tile_id=tile_id))

        def eager() -> tuple[tuple[WorldTileV1, ...], int]:
            visible = tuple(
                tile
                for tile in store.query_geographic_coverage(**bounds, match="extent")
                if tile.tile_id in entitled
            )
            return visible[:page_size], len(visible)

        def paged() -> tuple[tuple[WorldTileV1, ...], int]:
            return store.query_coverage_page(
                **bounds,
                match="extent",
                entitled_tile_ids=entitled,
                limit=page_size,
            )

        if eager() != paged():
            raise RuntimeError("coverage plans returned different entitled pages")
        eager_ms = (
            median(repeat(eager, repeat=repeats, number=queries)) * 1_000 / queries
        )
        paged_ms = (
            median(repeat(paged, repeat=repeats, number=queries)) * 1_000 / queries
        )

    print(f"{tile_count} matches, {len(entitled)} entitled, {page_size} per page")
    print(f"eager median: {eager_ms:.2f} ms; SQL page median: {paged_ms:.2f} ms")


def diverse() -> None:
    clusters = ((41.715, 44.827), (43.239, 76.891), (-36.850, 179.999))
    with (
        TemporaryDirectory() as directory,
        WorldGraphStore(Path(directory) / "worldgraph.sqlite3") as store,
    ):
        ids: list[str] = []
        for index in range(1200):
            latitude, longitude = clusters[index % len(clusters)]
            latitude += ((index // 3) % 20 - 10) * 0.002
            longitude += ((index // 60) - 10) * 0.002
            longitude = (longitude + 180) % 360 - 180
            tile_id = f"tile:enu:{latitude:.6f}:{longitude:.6f}:{index:064x}"
            ids.append(tile_id)
            for generation in range(2 if index % 3 == 0 else 1):
                lineage = f"capture-{index}-{generation}"
                fixture = _tile(
                    session=lineage,
                    chunk=lineage,
                    tile_id=tile_id,
                    produced_at_ns=200 + 200 * generation,
                )
                feature = replace(
                    fixture.features[0],
                    geometry_xyz_m=((0.0, 0.0, 0.0), (20.0 + index % 400, 12.0, 0.0)),
                )
                store.publish(replace(fixture, features=(feature,)))
        workloads = (
            ("neighbourhood", (41.695, 41.735, 44.807, 44.847), 4, 0, 20),
            ("street-window", (43.232, 43.246, 76.881, 76.901), 2, 10, 10),
            ("antimeridian", (-36.86, -36.84, 179.989, -179.99), 8, 0, 5),
            ("empty", (0, 0.1, 10, 10.1), 2, 0, 50),
        )
        for name, (south, north, west, east), stride, offset, limit in workloads:
            entitled = frozenset(ids[::stride])
            bounds = {
                "min_latitude": south,
                "max_latitude": north,
                "min_longitude": west,
                "max_longitude": east,
            }

            def eager(
                bounds: dict[str, float] = bounds,
                entitled: frozenset[str] = entitled,
                offset: int = offset,
                limit: int = limit,
            ) -> tuple[tuple[WorldTileV1, ...], int]:
                matches = tuple(
                    tile
                    for tile in store.query_geographic_coverage(
                        **bounds, match="extent"
                    )
                    if tile.tile_id in entitled
                )
                return matches[offset : offset + limit], len(matches)

            def paged(
                bounds: dict[str, float] = bounds,
                entitled: frozenset[str] = entitled,
                offset: int = offset,
                limit: int = limit,
            ) -> tuple[tuple[WorldTileV1, ...], int]:
                return store.query_coverage_page(
                    **bounds,
                    match="extent",
                    entitled_tile_ids=entitled,
                    limit=limit,
                    offset=offset,
                )

            wanted = eager()
            if wanted != paged() or (name != "empty" and not wanted[0]):
                raise RuntimeError(
                    f"coverage plans did not return the expected page: {name}"
                )
            print(
                json.dumps(
                    {
                        "workload": name,
                        "tiles": len(ids),
                        "versions": 1600,
                        "entitled": len(entitled),
                        "matches": wanted[1],
                        "offset": offset,
                        "limit": limit,
                        "samples": 36,
                        "eager": _sample(eager),
                        "sql": _sample(paged),
                    }
                )
            )


def _sample(query: Callable[[], object]) -> dict[str, float | int]:
    timings = []
    for _ in range(36):
        started = perf_counter()
        query()
        timings.append((perf_counter() - started) * 1000)
    tracemalloc.start()
    try:
        query()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {
        "median_ms": median(timings),
        "p95_ms": sorted(timings)[math.ceil(0.95 * len(timings)) - 1],
        "peak_traced_bytes": peak,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--diverse", action="store_true")
    if parser.parse_args().diverse:
        diverse()
    else:
        uniform()


if __name__ == "__main__":
    main()
