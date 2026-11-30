"""Independently verify a release, fit causal cell models, and benchmark ONNX parity."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import duckdb
import numpy as np
import onnxruntime as ort
from skl2onnx import to_onnx
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from qvet_autonomy.perception.fusion import Array
from qvet_autonomy.world.multimodal_release import FUSION_SCHEMA, verify_release
from qvet_autonomy.world.occupancy_examples import FEATURES

PROMOTION = {"minimum_ap_gain": 0.01, "maximum_brier_regression": 0.002}


def metrics(truth: Array, scores: Array) -> dict[str, float | int]:
    predicted = scores >= 0.5
    positives = int(truth.sum())
    true_positives = int(truth[predicted].sum())
    return {
        "n": len(truth),
        "positives": positives,
        "negatives": len(truth) - positives,
        "ap": float(average_precision_score(truth, scores)),
        "brier": float(brier_score_loss(truth, scores)),
        "precision_at_half": true_positives / max(1, int(predicted.sum())),
        "recall_at_half": true_positives / max(1, positives),
        "mean_probability": float(scores.mean()),
    }


def fit(source: Path, sha256: str, output: Path) -> dict[str, object]:
    verified = verify_release(source, sha256)
    split = verified.get("training_split")
    if verified["schema"] != FUSION_SCHEMA or not isinstance(split, dict):
        raise ValueError("version 2 causal examples required")
    with duckdb.connect() as db:
        rows = db.execute(
            f"""SELECT drive, split, available_ns, target_start_ns, reobserved, {", ".join(FEATURES)}
                FROM read_parquet(?) LIMIT 400001""",
            [str(source / "occupancy.parquet")],
        ).fetchall()
    if (
        not rows
        or len(rows) > 400_000
        or any(split.get(d) != s or a >= t for d, s, a, t, *_ in rows)
    ):
        raise ValueError("unexpected split, time ordering or row bound")
    x = np.array([row[5:] for row in rows], dtype=np.float32)
    if not np.isfinite(x).all() or np.any(x < 0):
        raise ValueError("invalid measurement features")
    y = np.array([row[4] for row in rows], dtype=np.int32)
    train = np.array([row[1] == "train" for row in rows])
    drives = np.array([row[0] for row in rows])
    design = {
        "radar": (0, 2, 4, 6),
        "lidar": (1, 3, 5, 7),
        "joint": tuple(range(len(FEATURES))),
    }
    models = {}
    for name, cols in design.items():
        models[name] = make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=300, random_state=27)
        )
        models[name].fit(x[train][:, cols], y[train])
    support = (x[:, 0] > 0) & (x[:, 1] > 0)
    group = (x[:, 0] > 0).astype(int) + 2 * (x[:, 1] > 0).astype(int)
    group_rate = {
        i: (float(y[train & (group == i)].sum()) + 1)
        / (int(np.sum(train & (group == i))) + 2)
        for i in range(4)
    }
    model = models["joint"]
    graph = to_onnx(
        model, x[train][:1], options={id(model[-1]): {"zipmap": False}}, target_opset=17
    ).SerializeToString()
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    runtime = ort.InferenceSession(
        graph, sess_options=options, providers=["CPUExecutionProvider"]
    )
    inp = runtime.get_inputs()[0].name
    result = {}
    promotion = True
    batch_us = []
    for drive in sorted(d for d, s in split.items() if s == "test"):
        same = drives == drive
        if not same.any() or len(np.unique(y[same])) != 2:
            raise ValueError("held-out drive must have both target classes")
        sample = x[same]
        scores = {
            name: model.predict_proba(sample[:, design[name]])[:, 1]
            for name, model in models.items()
        }
        actual = np.asarray(runtime.run(None, {inp: sample})[1])[:, 1]
        max_delta = float(np.max(np.abs(actual - scores["joint"])))
        if max_delta > 1e-5:
            raise ValueError("ONNX output diverged from the fitted model")
        for _ in range(20):
            started = time.perf_counter()
            runtime.run(None, {inp: sample[:256]})
            batch_us.append((time.perf_counter() - started) * 1e6)
        scores["support_rule"] = support[same].astype(float)
        scores["calibrated_presence"] = np.array([group_rate[i] for i in group[same]])
        scores_by_mode = {
            name: metrics(y[same], score) for name, score in scores.items()
        }
        comparators = [m for name, m in scores_by_mode.items() if name != "joint"]
        promotion &= (
            scores_by_mode["joint"]["ap"]
            >= max(m["ap"] for m in comparators) + PROMOTION["minimum_ap_gain"]
            and scores_by_mode["joint"]["brier"]
            <= min(m["brier"] for m in comparators)
            + PROMOTION["maximum_brier_regression"]
        )
        conditions = {}
        for name, condition in {
            "both": (sample[:, 6] == 1) & (sample[:, 7] == 1),
            "no_radar": sample[:, 6] == 0,
            "no_lidar": sample[:, 7] == 0,
        }.items():
            subset_y = y[same][condition]
            conditions[name] = {
                "n": len(subset_y),
                "joint": (
                    metrics(subset_y, actual[condition])
                    if len(np.unique(subset_y)) == 2
                    else None
                ),
            }
        result[drive] = {
            "scores": scores_by_mode,
            "conditions": conditions,
            "onnx_max_probability_delta": max_delta,
        }
    output.mkdir(exist_ok=False)
    (output / "reobservation.onnx").write_bytes(graph)
    report = {
        "release_sha256": sha256,
        "model_sha256": hashlib.sha256(graph).hexdigest(),
        "model_bytes": len(graph),
        "features": FEATURES,
        "training_labels": "future LiDAR reobservation proxy",
        "training_rows": int(train.sum()),
        "training_positives": int(y[train].sum()),
        "proxy_gate": PROMOTION,
        "proxy_gate_passed": bool(promotion),
        "production_status": "shadow_requires_independent_target_and_field_validation",
        "onnx_256_row_batch_p95_us": float(np.quantile(batch_us, 0.95)),
        "drives": result,
    }
    with (output / "metrics.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, allow_nan=False, sort_keys=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() or Path(".tmp").resolve() not in output.parents:
        parser.error("choose a new directory in ignored .tmp")
    print(
        json.dumps(
            fit(args.release, args.sha256, output), allow_nan=False, sort_keys=True
        )
    )


if __name__ == "__main__":
    main()
