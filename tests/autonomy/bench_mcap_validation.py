"""Compare end-to-end WorldGraph build with the two MCAP validators."""

from __future__ import annotations

import json
import math
import os
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.world.tile_builder import build_world_tile


def main() -> None:
    samples: dict[str, list[float]] = {"python": [], "rust": []}
    cpu: dict[str, list[float]] = {"python": [], "rust": []}
    with tempfile.TemporaryDirectory(prefix="qvet-mcap-bench-") as directory:
        path = Path(directory) / "fixture.mcap"
        generate_deterministic_fixture(path)
        with patch.dict(os.environ, {"QVET_MCAP_SCHEMA_ENGINE": "python"}):
            reference = build_world_tile(path).to_json()
        for sample in range(15):
            order = ("python", "rust") if sample % 2 == 0 else ("rust", "python")
            for engine in order:
                with patch.dict(os.environ, {"QVET_MCAP_SCHEMA_ENGINE": engine}):
                    started, cpu_started = time.perf_counter(), time.process_time()
                    result = build_world_tile(path).to_json()
                    elapsed, cpu_elapsed = (
                        time.perf_counter() - started,
                        time.process_time() - cpu_started,
                    )
                if result != reference:
                    raise ValueError("MCAP validation engine changed WorldGraph output")
                if sample >= 3:
                    samples[engine].append(elapsed * 1_000)
                    cpu[engine].append(cpu_elapsed * 1_000)
    print(
        json.dumps(
            {
                engine: {
                    "samples": len(values),
                    "p50_ms": statistics.median(values),
                    "p95_ms": sorted(values)[math.ceil(0.95 * len(values)) - 1],
                    "p99_ms": sorted(values)[math.ceil(0.99 * len(values)) - 1],
                    "median_cpu_ms": statistics.median(cpu[engine]),
                }
                for engine, values in samples.items()
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
