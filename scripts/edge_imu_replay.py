"""Train a compact IMU freeze detector using injected faults on recorded drives."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import onnxruntime as ort
import psutil
from skl2onnx import to_onnx
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from solders.keypair import Keypair

from qvet_autonomy.collection.imu_health import (
    WINDOW_SAMPLES,
    ImuVector,
    assess,
    features,
)
from qvet_autonomy.collection.signed_update import (
    SignedUpdate,
    UpdateManifest,
    UpdateStore,
)
from qvet_autonomy.world.multimodal_release import sha256_file
from scripts.multimodal_inputs import RUNS


def windows(path: Path, start_ns: int) -> Iterator[tuple[list[int], list[ImuVector]]]:
    stamps: list[int] = []
    samples: list[ImuVector] = []
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            stamp = int(row["time"])
            if stamp < start_ns:
                continue
            if stamp >= start_ns + 32_000_000_000:
                return
            stamps.append(stamp)
            samples.append(
                (
                    float(row["wx"]),
                    float(row["wy"]),
                    float(row["wz"]),
                    float(row["ax"]),
                    float(row["ay"]),
                    float(row["az"]),
                )
            )
            if len(stamps) == WINDOW_SAMPLES:
                yield stamps, samples
                stamps, samples = [], []


def cases(path: Path, start_ns: int, seed: int) -> list[tuple[int, tuple[float, ...]]]:
    rng = np.random.default_rng(seed)
    result = []
    for times, samples in windows(path, start_ns):
        try:
            nominal = features(times, samples)
        except ValueError:
            continue
        result.append((0, nominal))
        length = int(rng.integers(12, 111))
        first = int(rng.integers(0, WINDOW_SAMPLES - length + 1))
        axis = int(rng.integers(0, 6))
        faulty: list[ImuVector] = []
        for i, sample in enumerate(samples):
            channels = list(sample)
            if first <= i < first + length:
                channels[axis] = samples[first][axis]
            a, b, c, d, e, f = channels
            faulty.append((a, b, c, d, e, f))
        result.append((1, features(times, faulty)))
    if len(result) < 20:
        raise ValueError("insufficient validated recorded IMU windows")
    return result


def run(root: Path, out: Path) -> dict[str, object]:
    manifest = json.loads((root / "inputs.json").read_bytes())
    datasets = {}
    for i, drive in enumerate((*RUNS["validation"], *RUNS["test"])):
        key = f"{drive}/imu/dmu_imu_infilled.csv"
        path = root / key
        if sha256_file(path) != manifest["objects"][key]["sha256"]:
            raise ValueError("recorded IMU provenance check failed")
        start = int(Path(manifest["windows"][drive]["radar"][0]).stem) * 1000
        datasets[drive] = cases(path, start, i + 124)
    train = [item for drive in RUNS["validation"] for item in datasets[drive]]
    y, x = zip(*train, strict=True)
    advisory_threshold = max(vector[0] for label, vector in train if label == 0) + (
        1 / WINDOW_SAMPLES
    )
    model = LogisticRegression(random_state=4, class_weight="balanced").fit(
        np.array(x), y
    )
    graph = to_onnx(
        model,
        np.array(x[:1], dtype=np.float32),
        options={id(model): {"zipmap": False}},
        target_opset=17,
    ).SerializeToString()
    out.mkdir(exist_ok=False)
    (out / "imu-freeze.onnx").write_bytes(graph)
    key = Keypair()
    release = UpdateManifest(
        schema="qvet.edge_update/1",
        profile="radar",
        kind="model",
        key_id="host-experiment",
        release=1,
        artifact_bytes=len(graph),
        artifact_sha256=sha256_file(out / "imu-freeze.onnx"),
    )
    update = SignedUpdate(
        manifest=release, signature=str(key.sign_message(release.signing_bytes()))
    )
    trusted = {release.key_id: str(key.pubkey())}
    store = UpdateStore(out / "host-model.sqlite3", "radar")
    store.activate(update, graph, trusted)
    installed = store.load("model", trusted)
    assert installed is not None
    host = psutil.Process()
    initial_rss = host.memory_info().rss
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    engine = ort.InferenceSession(
        installed[1], sess_options=options, providers=["CPUExecutionProvider"]
    )
    input_name = engine.get_inputs()[0].name

    def infer(vector: tuple[float, ...]) -> float:
        prediction = engine.run(
            None, {input_name: np.asarray([vector], dtype=np.float32)}
        )[1]
        return float(prediction[0, 1])

    results = {}
    runtimes = []
    for drive in RUNS["test"]:
        truth, values = zip(*datasets[drive], strict=True)
        scores = []
        for vector in values:
            started = time.perf_counter()
            scores.append(infer(vector))
            runtimes.append((time.perf_counter() - started) * 1e6)
        deterministic = [vector[0] >= 0.8 for vector in values]
        advisory = [vector[0] >= advisory_threshold for vector in values]
        candidate = [
            p >= 0.5 or hard for p, hard in zip(scores, deterministic, strict=True)
        ]
        results[drive] = {
            "examples": len(truth),
            "average_precision": float(average_precision_score(truth, scores)),
            "baseline_detected": sum(
                label == 1 and found
                for label, found in zip(truth, deterministic, strict=True)
            ),
            "shadow_detected": sum(
                label == 1 and found
                for label, found in zip(truth, candidate, strict=True)
            ),
            "advisory_rule_detected": sum(
                label == 1 and found
                for label, found in zip(truth, advisory, strict=True)
            ),
            "advisory_rule_alerts_on_nominal": sum(
                label == 0 and found
                for label, found in zip(truth, advisory, strict=True)
            ),
            "baseline_alerts_on_nominal": sum(
                label == 0 and found
                for label, found in zip(truth, deterministic, strict=True)
            ),
            "shadow_alerts_on_nominal": sum(
                label == 0 and found
                for label, found in zip(truth, candidate, strict=True)
            ),
            "native_onnx_max_score_delta": float(
                np.max(np.abs(np.array(scores) - model.predict_proba(values)[:, 1]))
            ),
        }
    if assess([], [], infer=infer, model_id=release.artifact_sha256).advice != "HOLD":
        raise AssertionError("missing IMU samples must override model advice")
    result = {
        "classification": "injected channel freezes on recorded DMU-41 windows; not field faults",
        "mode": "host_cpu_shadow",
        "artifact": release.artifact_sha256,
        "artifact_bytes": len(graph),
        "training_examples": len(train),
        "advisory_rule_threshold": advisory_threshold,
        "test": results,
        "onnx_p50_p95_us": np.quantile(runtimes, [0.5, 0.95]).tolist(),
        "observed_inference_process_rss_growth_bytes": max(
            0, host.memory_info().rss - initial_rss
        ),
        "release_signer": str(key.pubkey()),
        "signed_host_activation": True,
    }
    with (out / "experiment.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if Path(".tmp").resolve() not in output.parents or output.exists():
        parser.error("choose a new directory in ignored .tmp")
    print(json.dumps(run(args.input, output), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
