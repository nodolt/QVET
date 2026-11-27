"""Evaluate frozen soft association on an annotated LiDAR-only challenge."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import psutil

from qvet_autonomy.ingest.boreas_lidar import decode_sweep, read_poses
from qvet_autonomy.world.multimodal_release import sha256_file
from scripts.physical_ai_data import OBJECTS
from scripts.physical_ai_tracking import (
    PROPOSAL_FEATURES,
    read_frame,
    track_sequence,
    tracking_scores,
)

PROTOCOL = {
    "policy": "geometric gate first; max 25 percent in-gate distance discount",
    "promotion": "no additional misses or switches; 20 percent fewer unmatched outputs; independent drive required",
    "test_boundary": "annotated scene from same recording as model splits; no calibrated cross-drive claim",
}


def evaluate(root: Path, graph: Path, expected_graph_sha256: str) -> dict[str, object]:
    process = psutil.Process()
    start_rss = process.memory_info().rss
    challenge_path = root / "blind-challenge.json"
    challenge = json.loads(challenge_path.read_bytes())
    paths = challenge["input_objects"]
    if (
        expected_graph_sha256 != challenge["model_sha256"]
        or sha256_file(graph) != expected_graph_sha256
    ):
        raise ValueError("frozen proposal graph mismatch")
    for name, item in paths.items():
        asset = (root / name).resolve()
        if root not in asset.parents or sha256_file(asset) != item["sha256"]:
            raise ValueError(f"challenge evidence mismatch: {name}")
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    engine = ort.InferenceSession(
        str(graph), sess_options=options, providers=["CPUExecutionProvider"]
    )
    name = engine.get_inputs()[0].name
    poses = {
        p.timestamp_us: p
        for p in read_poses((root / OBJECTS / "applanix/lidar_poses.csv").read_bytes())
    }
    stamps = challenge["timestamps_us"]
    origin = poses[stamps[0]].world_from_sensor[:3, 3]
    frames = [
        read_frame(
            decode_sweep((root / OBJECTS / f"lidar/{stamp}.bin").read_bytes(), stamp),
            poses[stamp],
            (root / OBJECTS / f"labels_tracking/{stamp}.txt").read_bytes(),
            origin,
        )
        for stamp in stamps
    ]
    vectors = [
        np.array([p.features for p in frame.proposals], dtype=np.float32).reshape(
            -1, len(PROPOSAL_FEATURES)
        )
        for frame in frames
    ]
    scores = [
        np.asarray(engine.run(None, {name: vec})[1])[:, 1].tolist() for vec in vectors
    ]
    latency_ms = []
    for vec in vectors * 10:
        started = time.perf_counter()
        engine.run(None, {name: vec})
        latency_ms.append((time.perf_counter() - started) * 1000)
    inputs = [
        (frame.timestamp_ns, tuple(p.xy for p in frame.proposals)) for frame in frames
    ]
    hard = [
        (
            ns,
            tuple(
                p
                for p, score in zip(points, quality, strict=True)
                if score >= 0.1009444413
            ),
        )
        for (ns, points), quality in zip(inputs, scores, strict=True)
    ]
    truth = [frame.truth for frame in frames]
    results = {}
    for label, detections, prior in (
        ("raw", inputs, None),
        ("hard", hard, None),
        ("soft", inputs, scores),
    ):
        output, milliseconds = track_sequence(
            detections, global_assignment=True, proposal_scores=prior
        )
        results[label] = {
            **tracking_scores(output, truth),
            "p50_p95_ms": np.quantile(milliseconds, [0.5, 0.95]).tolist(),
        }
    return {
        "protocol": PROTOCOL,
        "scene": challenge["scene"],
        "model_sha256": expected_graph_sha256,
        "model_bytes": graph.stat().st_size,
        "challenge_sha256": hashlib.sha256(challenge_path.read_bytes()).hexdigest(),
        "onnx_runtime": ort.__version__,
        "onnx_frame_batch_p50_p95_ms": np.quantile(latency_ms, [0.5, 0.95]).tolist(),
        "observed_process_rss_growth_bytes": max(
            0, process.memory_info().rss - start_rss
        ),
        "decision": "shadow",
        "metrics": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("challenge", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-sha256", required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    if Path(".tmp").resolve() not in dest.parents or dest.exists():
        parser.error("choose a new report file under ignored .tmp")
    result = evaluate(args.challenge.resolve(), args.model, args.model_sha256)
    with dest.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
