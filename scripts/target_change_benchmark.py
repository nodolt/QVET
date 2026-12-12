"""Frozen forward model and scoring for the bounded target comparison."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import tracemalloc
from collections import Counter
from dataclasses import asdict, dataclass
from math import cos, sin
from pathlib import Path

import h3  # type: ignore[import-untyped]
import numpy as np

from qvet_autonomy.world.corridor_change import SurveyEvidence, evaluate_change
from qvet_autonomy.world.target_change import (
    AGREEMENT_M,
    CHANGED_M,
    CONTROL_ERROR,
    REFERENCE_ERROR,
    REVISIT_ERROR,
    SCALES,
    STABLE_M,
    Calibration,
    Controls,
    LocalVisit,
    Pose,
    Reading,
    Replay,
    compare_target,
)

NS = 1_000_000_000
TRAIN = (
    (-13.0, 5.0),
    (-7.0, 10.0),
    (6.0, 9.0),
    (13.0, -5.0),
    (-10.0, -7.0),
    (9.0, 4.0),
)
HOLDOUT = ((-3.0, -8.0), (15.0, 5.0), (4.0, -7.0))


@dataclass(frozen=True)
class Case:
    name: str
    expected: str
    changed: bool = False
    clock_s: float = 0.0
    pose_xy_yaw: tuple[float, float, float] = (0.0, 0.0, 0.0)
    mount_xy_yaw: tuple[float, float, float] = (0.0, 0.0, 0.0)
    straight: bool = False


# Values, separation of fit/validation landmarks and expected actions are fixed.
cases = (
    Case("static", "observed_unchanged"),
    Case("static-pose", "observed_unchanged", pose_xy_yaw=(0.91, -0.12, 0.016)),
    Case("static-clock", "observed_unchanged", clock_s=0.039),
    Case("static-mount", "observed_unchanged", mount_xy_yaw=(0.24, -0.08, 0.017)),
    Case("straight-clock", "alignment_suspect", clock_s=0.039, straight=True),
    Case("changed", "supported_change", changed=True),
    Case(
        "drift-and-change",
        "supported_change",
        changed=True,
        clock_s=-0.027,
        pose_xy_yaw=(0.67, 0.42, -0.019),
    ),
    Case("close-targets", "unresolved", changed=True),
    Case("bad-withheld-controls", "alignment_suspect"),
    Case("occluded", "unresolved", changed=True),
    Case("truncated", "unresolved", changed=True),
    Case("stale", "unresolved", changed=True),
    Case("reused-look", "unresolved", changed=True),
    Case("contradictory", "unresolved", changed=True),
    Case("radar-only", "unresolved", changed=True),
)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def rotate(x: float, y: float, angle: float) -> tuple[float, float]:
    return (x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle))


def trajectory(t: float, straight: bool) -> tuple[float, float, float]:
    if straight:
        return (16.5 * t - 19.0, -3.2, 0.0)
    return (
        7.0 * t + 2.5 * t * t - 19.0,
        -3.2 + 0.32 * sin(2.8 * t),
        0.045 * sin(2.1 * t),
    )


def make_visit(case: Case, index: int) -> LocalVisit:
    base = (1 if index == 0 else 11) * NS
    use_fault = index > 0
    offset, turn = case.pose_xy_yaw[:2], case.pose_xy_yaw[2]
    fit_clock = case.clock_s if use_fault else 0.0
    extrinsic = Calibration(
        xy=(0.1 * index, -0.04 * index),
        yaw=0.012 * index,
        valid_from_ns=1,
        valid_until_ns=20 * NS,
    )
    mx, my, ma = case.mount_xy_yaw if use_fault else (0.0, 0.0, 0.0)
    knots = []
    for i in range(161):
        t = i / 40
        x, y, yaw = trajectory(t, case.straight)
        if use_fault:
            x, y = rotate(x, y, turn)
            x, y, yaw = x + offset[0], y + offset[1], yaw + turn
        knots.append(Pose(time_ns=base + round(t * NS), xy=(x, y), yaw=yaw))

    features = [(xy, 0.28 + i * 0.36, "lidar") for i, xy in enumerate(TRAIN + HOLDOUT)]
    if use_fault and case.name == "bad-withheld-controls":
        features[-3:] = [
            ((xy[0] + 0.56, xy[1]), t, modality) for xy, t, modality in features[-3:]
        ]
    change = (
        use_fault and case.changed and not (case.name == "contradictory" and index == 2)
    )
    target = (0.0, 1.42 if change else 0.0)
    if not use_fault or case.name not in {"truncated", "occluded"}:
        stamp = (0.40 if use_fault and case.name == "stale" else 3.48) + 0.035 * index
        modality = "radar" if use_fault and case.name == "radar-only" else "lidar"
        features.append((target, stamp, modality))
        if use_fault and case.name == "close-targets":
            features.append(((0.44, target[1]), stamp, "lidar"))
    if use_fault and case.name == "occluded":
        x, y, _ = trajectory(1.0, case.straight)
        features.append(((0.75 * x, 0.75 * y), 1.0, "lidar"))
    readings = []
    for (x, y), stamp, modality_name in features:
        sensor_x, sensor_y, yaw = trajectory(stamp, case.straight)
        ex, ey = rotate(extrinsic.xy[0] + mx, extrinsic.xy[1] + my, yaw)
        for jitter in (-0.014, -0.005, 0.007, 0.017):
            dx, dy = rotate(
                x + jitter - sensor_x - ex,
                y - jitter / 2 - sensor_y - ey,
                -yaw - extrinsic.yaw - ma,
            )
            z = (
                -0.25
                if use_fault and case.name == "occluded" and stamp == 1.0
                else -1.0
            )
            readings.append(
                Reading(
                    time_ns=base + round((stamp + fit_clock) * NS),
                    xyz=(dx, dy, z),
                    modality="radar" if modality_name == "radar" else "lidar",
                )
            )
    return LocalVisit(
        capture_sha256=digest(f"{case.name}-capture-{index}"),
        recording_sha256=digest(f"{case.name}-recording-{index}"),
        independence_group=f"synthetic-rig-{index}",
        calibration=extrinsic,
        poses=tuple(knots),
        readings=tuple(readings),
    )


def packet(case: Case, artifacts: tuple[str, str] | None = None) -> Replay:
    visits = tuple(make_visit(case, i) for i in range(3))
    if case.name == "reused-look":
        v = visits[1]
        visits = (
            visits[0],
            v,
            v.model_copy(
                update={
                    "capture_sha256": digest("new-alias"),
                    "recording_sha256": digest("new-recording-alias"),
                    "independence_group": "alias",
                }
            ),
        )
    return Replay(
        release_id="target-fixture",
        versions=(1, 2),
        artifacts=artifacts or (digest("fixture-1"), digest("fixture-2")),
        source="fixture",
        frame="fixture-local-enu",
        target_id="fixture-target",
        anchor=(0.0, 0.0, 0.0),
        cell="8928308280fffff",
        baseline_cutoff_ns=6 * NS,
        as_of_ns=15 * NS,
        max_age_ns=(2 if case.name == "stale" else 5) * NS,
        controls=Controls(fit=TRAIN, validation=HOLDOUT),
        before=visits[0],
        after=visits[1:],
    )


def _incumbent(survey: Replay, case: Case) -> str:
    observed = compare_target(survey, "nominal")
    # Feed the incumbent the same positive associations and measured withheld error.
    # Different calibration digests are deliberately not replaced with a common ID.
    rows = [
        SurveyEvidence(
            cell=survey.cell,
            digest=digest(f"incumbent-{case.name}-{i}"),
            operator=f"operator-{i}",
            device=f"device-{i}",
            independence_group=survey.after[i - 1].independence_group,
            observed_at_ns=row["oldest_ns"],
            frame="local_enu",
            calibration_sha256=observed["provenance"][i]["calibration_sha256"],
            observable=True,
            registration_error_cm=round(min(200.0, row["validation_rmse_m"]) * 100),
            displacement_cm=[round(v * 100) for v in row["vector_m"]],
        )
        for row in observed["nominal_observations"]
        for i in (row["visit_index"],)
    ]
    result = evaluate_change(
        release_id=survey.release_id,
        versions=survey.versions,
        artifacts=survey.artifacts,
        cells=[survey.cell],
        as_of_ns=survey.as_of_ns,
        max_age_ns=survey.max_age_ns,
        source="fixture",
        surveys=rows,
    )
    conclusion = result.events[0].conclusion
    return "unresolved" if conclusion == "insufficient_observation" else conclusion


def _json(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()


def export_example(directory: Path) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=False)
    lat, lon = h3.cell_to_latlng(packet(cases[0]).cell)
    artifacts = []
    for i in (1, 2):
        wire = _json(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [lon, lat, 0.0]},
                        "properties": {
                            "last_seen_ns": str((4 if i == 1 else 14) * NS),
                            "confidence": 0.9,
                        },
                    }
                ],
            }
        )
        sha = hashlib.sha256(wire).hexdigest()
        artifacts.append(sha)
        with (directory / f"v{i}.geojson").open("xb") as stream:
            stream.write(wire)
        with (directory / f"v{i}-manifest.json").open("xb") as stream:
            stream.write(
                _json(
                    {
                        "schema": "qvet.corridor_release/1",
                        "version": i,
                        "release_id": "target-fixture",
                        "source": "fixture",
                        "policy": "private",
                        "crs": "OGC:CRS84h",
                        "content": "static_radar_landmarks",
                        "feature_count": 1,
                        "artifact_format": "application/geo+json",
                        "artifact_bytes": len(wire),
                        "artifact_sha256": sha,
                    }
                )
            )
    output = {}
    for case in (
        item for item in cases if item.name in {"drift-and-change", "occluded"}
    ):
        wire = packet(case, (artifacts[0], artifacts[1])).model_dump_json().encode()
        with (directory / f"{case.name}.json").open("xb") as stream:
            stream.write(wire)
        output[case.name] = hashlib.sha256(wire).hexdigest()
    return output


def run() -> dict[str, object]:
    samples = []
    rows = []
    inputs = {case.name: packet(case).model_dump_json().encode() for case in cases}
    for case in cases:
        raw = inputs[case.name]
        survey = Replay.model_validate_json(raw)
        started = time.perf_counter_ns()
        # Model validation, input digest, projection, correspondence, fit and decision.
        input_sha = hashlib.sha256(raw).hexdigest()
        candidate = compare_target(Replay.model_validate_json(raw))
        samples.append((time.perf_counter_ns() - started) / 1e6)
        rigid = compare_target(survey, "rigid")
        rows.append(
            {
                "case": case.name,
                "expected": case.expected,
                "scene_changed": case.changed,
                "input_sha256": input_sha,
                "incumbent": _incumbent(survey, case),
                "rigid": rigid["decision"],
                "candidate": candidate["decision"],
                "independent_support": candidate["independent_support"],
                "reasons": candidate["reasons"],
                "bounds_m": candidate["displacement_bounds_m"],
                "validation_rmse_m": candidate["validation_rmse_m"],
                "rank_ratio": candidate["rank_ratio"],
                "effective_parameters": candidate["effective_parameters"],
            }
        )
    tracemalloc.start()
    for raw in inputs.values():
        compare_target(Replay.model_validate_json(raw))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    score = {}
    for name in ("incumbent", "rigid", "candidate"):
        count = Counter(str(row[name]) for row in rows)
        score[name] = {
            "counts": dict(count),
            "decision_coverage": count["observed_unchanged"]
            + count["supported_change"],
            "false_changes": sum(
                row[name] == "supported_change" and not row["scene_changed"]
                for row in rows
            ),
            "missed_changes_including_abstentions": sum(
                row[name] != "supported_change" and bool(row["scene_changed"])
                for row in rows
            ),
            "expected_actions": sum(row[name] == row["expected"] for row in rows),
        }
    protocol = {
        "cases": [asdict(case) for case in cases],
        "fit": TRAIN,
        "withheld": HOLDOUT,
        "alignment_scales": SCALES,
        "control_error_m": CONTROL_ERROR,
        "reference_error_m": REFERENCE_ERROR,
        "revisit_error_m": REVISIT_ERROR,
        "decision_thresholds_m": (STABLE_M, CHANGED_M, AGREEMENT_M),
    }
    # At one vehicle pose, global yaw and mount yaw differ by a constant
    # lever-arm term in the nuisance translation span.
    rows_yaw = [[[1.0, 0.0, -y, -y - 1.0], [0.0, 1.0, x, x - 2.0]] for x, y in TRAIN]
    single_look = np.array([row for pair in rows_yaw for row in pair])
    return {
        "protocol_sha256": hashlib.sha256(_json(protocol)).hexdigest(),
        "protocol": protocol,
        "source": "synthetic forward model; no physical accuracy labels",
        "score": score,
        "cases": rows,
        "single_look_pose_yaw_and_mount_yaw_rank": int(
            np.linalg.matrix_rank(single_look)
        ),
        "single_look_pose_yaw_and_mount_yaw_columns": 4,
        # Nearest-rank p95 is the maximum of the 15 fixed fixture timings.
        "candidate_p95_ms": max(samples),
        "candidate_python_traced_peak_bytes": peak,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--demo-dir", type=Path)
    args = parser.parse_args()
    result = run()
    if args.demo_dir:
        result["demo_packet_sha256"] = export_example(args.demo_dir)
    wire = _json(result)
    if args.output:
        with args.output.open("xb") as stream:
            stream.write(wire)
    print(wire.decode(), end="")


if __name__ == "__main__":
    main()
