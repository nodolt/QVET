"""Measure only post-worker spatial decision work on identical synthetic workloads."""

from __future__ import annotations

import tracemalloc
from statistics import median
from time import perf_counter_ns

from qvet_autonomy.world.landmark_revision import (
    Answer,
    Echo,
    RevisionIndex,
    Visit,
    rebuild,
)
from scripts.worldgraph_score import CLOCKS


def expand(visit: Visit, count: int, shift: float) -> Visit:
    echoes = tuple(
        Echo(feature=f"p{i}", xyz=(i * 4.0, shift, 1.0), last_ns=visit.end_ns, scans=6)
        for i in range(count)
    )
    return visit.model_copy(update={"echoes": echoes})


def measure(prefix: tuple[Visit, ...]) -> list[dict[str, object]]:
    rows = []
    for n in (4, 64, 512):
        base = expand(prefix[0], n, 0.0)
        first = (expand(prefix[-2], n, 1.0),)
        for count in sorted({max(1, n // 100), n // 4, n}):
            second = (expand(prefix[-1], count, 1.0),)
            row: dict[str, object] = {"pins": n, "dirty": count, "fraction": count / n}
            ref: dict[str, Answer] | None = None
            for method in ("rebuild", "incremental"):
                totals = []
                updates = []
                for sample in range(6):
                    if sample == 5:
                        tracemalloc.start()
                    start = perf_counter_ns()
                    if method == "rebuild":
                        prior = rebuild(base, first, CLOCKS[0], {})
                        mid = perf_counter_ns()
                        result = rebuild(base, first + second, CLOCKS[1], prior)
                        touched = n
                    else:
                        index = RevisionIndex(base)
                        prior = index.update(first, CLOCKS[0])
                        mid = perf_counter_ns()
                        result = index.update(second, CLOCKS[1])
                        touched = len(index.recomputed)
                        if touched != count:
                            raise ValueError("unexpected spatial invalidation")
                    end = perf_counter_ns()
                    if sample == 5:
                        peak = tracemalloc.get_traced_memory()[1]
                        tracemalloc.stop()
                    else:
                        totals.append((end - start) / 1e6)
                        updates.append((end - mid) / 1e6)
                    if ref is not None and ref != result:
                        raise ValueError("measurement parity failure")
                    ref = result
                    del result, prior
                    if method == "incremental":
                        del index
                row[method] = {
                    "total_ms": median(totals),
                    "late_ms": median(updates),
                    "late_samples_ms": updates,
                    "peak_bytes": peak,
                    "recomputed": touched,
                }
            rows.append(row)
    return rows
