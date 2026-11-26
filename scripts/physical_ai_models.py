"""Fit compact held-out LiDAR research models and exercise ONNX CPU inference."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
import psutil
from skl2onnx import to_onnx
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from qvet_autonomy.ingest.boreas_lidar import Points


@dataclass(frozen=True, slots=True)
class Partition:
    x: Points
    y: Points
    baseline: Points


def classification(
    y: Points, scores: Points, threshold: float
) -> dict[str, float | int]:
    predicted = scores >= threshold
    positives = int(np.sum(y))
    tp = int(np.sum(predicted & (y == 1)))
    fp = int(np.sum(predicted & (y == 0)))
    return {
        "examples": len(y),
        "positives": positives,
        "accepted": int(np.sum(predicted)),
        "average_precision": float(average_precision_score(y, scores)),
        "brier": float(brier_score_loss(y, scores))
        if np.min(scores) >= 0 and np.max(scores) <= 1
        else -1.0,
        "precision": tp / max(1, tp + fp),
        "recall": tp / max(1, positives),
        "false_accept_rate": fp / max(1, len(y) - positives),
    }


def recall_cutoff(y: Points, probability: Points, recall: float) -> float:
    ranked = np.sort(probability[y == 1])[::-1]
    if not len(ranked):
        raise ValueError("validation split has no positive examples")
    return float(ranked[max(0, int(np.ceil(len(ranked) * recall)) - 1)])


def evaluated_model(
    kind: str,
    splits: dict[str, Partition],
    names: tuple[str, ...],
    output: Path,
) -> tuple[dict[str, object], Points]:
    train, validation, test = (splits[key] for key in ("train", "validation", "test"))
    for partition in (train, validation, test):
        if set(partition.y.tolist()) != {0, 1}:
            raise ValueError(
                f"{kind} requires both outcome classes in every independent partition"
            )
    if kind == "alignment":
        estimator = make_pipeline(
            StandardScaler(), LogisticRegression(C=1.0, max_iter=1000, random_state=126)
        )
        target_recall = 0.90
    else:
        estimator = RandomForestClassifier(
            n_estimators=40, max_depth=5, min_samples_leaf=4, random_state=126, n_jobs=1
        )
        target_recall = 0.80
    started = time.perf_counter()
    estimator.fit(train.x, train.y)
    fit_ms = (time.perf_counter() - started) * 1000
    validation_scores = estimator.predict_proba(validation.x)[:, 1]
    reference = estimator.predict_proba(test.x)[:, 1]
    cutoff = recall_cutoff(validation.y, validation_scores, target_recall)
    baseline_cutoff = recall_cutoff(validation.y, validation.baseline, target_recall)
    candidate = classification(test.y, reference, cutoff)
    baseline = classification(test.y, test.baseline, baseline_cutoff)

    sample = test.x.astype(np.float32)
    graph = to_onnx(
        estimator,
        sample[:1],
        options={
            id(estimator.steps[-1][1] if kind == "alignment" else estimator): {
                "zipmap": False
            }
        },
        target_opset=17,
    )
    model_bytes = graph.SerializeToString()
    digest = hashlib.sha256(model_bytes).hexdigest()
    (output / f"{kind}.onnx").write_bytes(model_bytes)
    process = psutil.Process()
    rss_before = process.memory_info().rss
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        model_bytes, sess_options=options, providers=["CPUExecutionProvider"]
    )
    input_name = session.get_inputs()[0].name
    onnx_probability = np.asarray(session.run(None, {input_name: sample})[1])[:, 1]
    max_error = float(np.max(np.abs(onnx_probability - reference)))
    if max_error > 1e-5:
        raise ValueError(f"ONNX probability parity failed for {kind}: {max_error}")
    inference = []
    for i in range(160):
        row = sample[i % len(sample) : i % len(sample) + 1]
        started = time.perf_counter_ns()
        session.run(None, {input_name: row})
        inference.append((time.perf_counter_ns() - started) / 1e6)
    promote = (
        int(candidate["positives"]) >= 10
        and candidate["recall"] >= target_recall
        and candidate["false_accept_rate"] < baseline["false_accept_rate"]
        and candidate["average_precision"] >= baseline["average_precision"] + 0.05
    )
    return {
        "model_version": f"{kind}/1",
        "estimator": "StandardScaler + LogisticRegression"
        if kind == "alignment"
        else "RandomForestClassifier",
        "target": "recover injected pose perturbation within 0.35 m"
        if kind == "alignment"
        else "cluster matches an independent annotated target",
        "runtime": "host CPU only",
        "fallback": "pose-only on uncertain registration"
        if kind == "alignment"
        else "leave tracker association unmodified",
        "status": "shadow",
        "feature_order": list(names),
        "train_examples": len(train.y),
        "validation_examples": len(validation.y),
        "test": candidate,
        "baseline": baseline,
        "train_positives": int(train.y.sum()),
        "validation_positives": int(validation.y.sum()),
        "threshold": cutoff,
        "baseline_threshold": baseline_cutoff,
        "validation_target_recall": target_recall,
        "promotion_gates": {
            "min_test_positives": 10,
            "min_recall": target_recall,
            "min_average_precision_gain": 0.05,
            "lower_false_accept_rate": True,
        },
        "statistical_gate_passed": promote,
        "fit_ms": fit_ms,
        "onnx": {
            "sha256": digest,
            "bytes": len(model_bytes),
            "cpu": True,
            "probability_max_abs_error": max_error,
            "single_row_p50_ms": float(np.median(inference)),
            "single_row_p95_ms": float(np.quantile(inference, 0.95)),
            "host_rss_before_session_bytes": rss_before,
            "host_rss_after_session_bytes": process.memory_info().rss,
        },
    }, onnx_probability.astype(np.float64)
