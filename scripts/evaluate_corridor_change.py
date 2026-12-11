"""Compare blind resurvey policies on labeled, seeded synthetic corridor decisions."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path

import h3  # type: ignore[import-untyped]

from qvet_autonomy.world.corridor_change import (
    ChangeReport,
    SurveyEvidence,
    evaluate_change,
    plan_verification,
)

SEED = 45601
COST = 1000
CELL_BUDGET = 8
START = 1_000_000_000_000
WINDOW = 2_000_000_000_000
DEADLINE = START + WINDOW


@dataclass(frozen=True, slots=True)
class Score:
    policy: str
    budget_atomic: int
    spend_atomic: int
    false_alerts: int
    missed_changes: int
    abstentions: int
    resolved: int
    resolved_latency_ns_total: int


def _fixture(
    rng: random.Random, cells: list[str]
) -> tuple[
    dict[str, bool], dict[str, tuple[int, int, int]], dict[str, list[SurveyEvidence]]
]:
    truth, estimates, observations = {}, {}, {}
    for cell in cells:
        changed = rng.random() < 0.35
        clear = rng.random() < 0.60
        latency = rng.randint(200, 1750) * 1_000_000_000
        # The planner knows collection conditions, not the label or the two outcomes.
        estimates[cell] = (COST, 8000 if clear else 2500, START + latency)
        resolvable = rng.random() < (0.80 if clear else 0.25)
        disturbance = rng.choice(
            ("normal",) * 16 + ("correlated", "misregistered", "conflicting")
        )
        truth[cell] = changed
        observations[cell] = [
            SurveyEvidence(
                cell=cell,
                digest=hashlib.sha256(rng.randbytes(32)).hexdigest(),
                operator=f"operator-{operator}",
                device=f"device-{operator}",
                independence_group=f"fleet-{0 if disturbance == 'correlated' else operator}",
                observed_at_ns=START + latency,
                frame="local_enu",
                calibration_sha256="a" * 64,
                observable=visible,
                registration_error_cm=35 if disturbance == "misregistered" else 5,
                displacement_cm=[
                    -110
                    if disturbance == "conflicting" and operator == 1
                    else 100 + rng.randint(-5, 5)
                    if changed
                    else rng.randint(-8, 8),
                    0,
                ]
                if visible
                else None,
            )
            for operator, visible in enumerate((True, resolvable))
        ]
    return truth, estimates, observations


def evaluate() -> tuple[list[Score], ChangeReport]:
    rng = random.Random(SEED)
    cells = sorted(h3.grid_disk(h3.latlng_to_cell(41.72, 44.78, 9), 2))
    reports: list[Score] = []
    representative: ChangeReport | None = None
    for _ in range(50):
        truth, estimates, observations = _fixture(rng, cells)
        baseline = evaluate_change(
            release_id="synthetic-corridor",
            versions=(1, 2),
            artifacts=("1" * 64, "2" * 64),
            cells=cells,
            as_of_ns=START,
            max_age_ns=WINDOW,
            source="fixture",
            surveys=[],
        )
        targeted = plan_verification(
            baseline,
            "benchmark",
            estimates,
            available_atomic=CELL_BUDGET * COST,
            now_ns=START,
            deadline_ns=DEADLINE,
        )
        for policy, selected in (
            ("fixed", cells[:CELL_BUDGET]),
            ("uniform", rng.sample(cells, CELL_BUDGET)),
            ("targeted", [mission.target_h3_cells[0] for mission in targeted]),
        ):
            report = evaluate_change(
                release_id=baseline.release_id,
                versions=baseline.versions,
                artifacts=baseline.artifacts,
                cells=cells,
                as_of_ns=DEADLINE,
                max_age_ns=WINDOW,
                source="fixture",
                surveys=[row for cell in selected for row in observations[cell]],
            )
            changes = {
                event.cell
                for event in report.events
                if event.conclusion == "supported_change"
            }
            resolved = {
                event.cell
                for event in report.events
                if event.conclusion != "insufficient_observation"
            }
            reports.append(
                Score(
                    policy,
                    CELL_BUDGET * COST,
                    len(selected) * COST,
                    sum(not truth[cell] for cell in changes),
                    sum(
                        changed and cell not in changes
                        for cell, changed in truth.items()
                    ),
                    len(cells) - len(resolved),
                    len(resolved),
                    sum(estimates[cell][2] - START for cell in resolved),
                )
            )
            if policy == "targeted":
                representative = report
    if representative is None:
        raise RuntimeError("the benchmark produced no report")
    return reports, representative


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--parquet", type=Path, help="optional offline change-feed export"
    )
    args = parser.parse_args()
    scores, representative = evaluate()
    totals: dict[str, object] = {}
    for policy in ("fixed", "uniform", "targeted"):
        rows = [score for score in scores if score.policy == policy]
        spend = sum(row.spend_atomic for row in rows)
        resolved = sum(row.resolved for row in rows)
        totals[policy] = {
            "spend_atomic": spend,
            "resolved": resolved,
            "resolution_rate": resolved / (len(rows) * CELL_BUDGET),
            "false_alerts": sum(row.false_alerts for row in rows),
            "missed_changes": sum(row.missed_changes for row in rows),
            "abstentions": sum(row.abstentions for row in rows),
            "atomic_per_resolution": spend / resolved if resolved else None,
            "mean_simulated_latency_seconds": sum(
                row.resolved_latency_ns_total for row in rows
            )
            / (resolved * 1_000_000_000)
            if resolved
            else None,
        }
    result = {
        "evidence_class": "synthetic_assumed_collectability",
        "seed": SEED,
        "episodes": 50,
        "policies": totals,
    }
    if args.parquet:
        import duckdb
        import pyarrow as pa
        import pyarrow.parquet as pq

        rows = [
            {
                **event.model_dump(mode="json"),
                "release_id": representative.release_id,
                "versions": list(representative.versions),
                "artifact_sha256": list(representative.artifacts),
                "source": representative.source,
                "as_of_ns": representative.as_of_ns,
            }
            for event in representative.events
        ]
        schema = pa.schema(
            [
                ("event_id", pa.string()),
                ("cell", pa.string()),
                ("outcome", pa.string()),
                ("conclusion", pa.string()),
                ("evidence", pa.list_(pa.string())),
                ("reason", pa.string()),
                ("supersedes", pa.string()),
                ("release_id", pa.string()),
                ("versions", pa.list_(pa.int32())),
                ("artifact_sha256", pa.list_(pa.string())),
                ("source", pa.string()),
                ("as_of_ns", pa.int64()),
            ],
            metadata={b"qvet.evidence_class": b"synthetic_assumed_collectability"},
        )
        with args.parquet.open("xb") as stream:
            pq.write_table(pa.Table.from_pylist(rows, schema=schema), stream)
        with duckdb.connect(":memory:") as reader:
            check = reader.execute(
                "SELECT outcome, count(*) FROM read_parquet(?) GROUP BY outcome ORDER BY outcome",
                [str(args.parquet)],
            ).fetchall()
        if sum(count for _, count in check) != len(rows):
            raise RuntimeError(
                "Parquet reader did not recover the full pinned change feed"
            )
        result["duckdb_outcomes"] = dict(check)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
