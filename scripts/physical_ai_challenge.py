"""Check frozen proposal filtering on a new, disjoint Boreas Objects scene."""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import numpy as np
import onnxruntime as ort

from qvet_autonomy.ingest.boreas_lidar import decode_sweep
from qvet_autonomy.world.research_layer import read_layer
from scripts.physical_ai_data import ATTRIBUTION, OBJECTS, BoundedSource, _labels
from scripts.physical_ai_replay import compare_trackers, score_filtered_tracking
from scripts.physical_ai_tracking import PROPOSAL_FEATURES, read_frame


def run(frozen: Path, expected_sha256: str, destination: Path) -> None:
    layer = read_layer(frozen, expected_sha256=expected_sha256)
    models = layer["models"]
    if not isinstance(models, list):
        raise TypeError("research layer has no fitted model manifest")
    proposal = next(
        item
        for item in models
        if isinstance(item, dict) and item.get("model_version") == "proposal/1"
    )
    if not isinstance(proposal, dict):
        raise TypeError("invalid proposal model manifest")
    manifest, cutoff = proposal["onnx"], proposal["threshold"]
    if (
        not isinstance(manifest, dict)
        or not isinstance(cutoff, float)
        or proposal["feature_order"] != list(PROPOSAL_FEATURES)
    ):
        raise ValueError("proposal input or threshold contract has drifted")
    graph = (frozen / "proposal.onnx").read_bytes()
    if hashlib.sha256(graph).hexdigest() != manifest["sha256"]:
        raise ValueError("frozen proposal weights do not match their digest")
    source = BoundedSource(destination, 65_000_000)
    destination.mkdir(parents=True, exist_ok=True)
    poses = {pose.timestamp_us: pose for pose in source.poses(OBJECTS)}
    rows = (
        source.fetch(f"{OBJECTS}/applanix/seqtimes.txt", 12_000).decode().splitlines()
    )
    for index in range(24, 44):
        start, end = [int(Decimal(item) * 1_000_000) for item in rows[index].split()]
        stamps = _labels(start, end, 12)
        if len(stamps) == 12 and set(stamps).issubset(poses):
            break
    else:
        raise ValueError(
            "no independently available challenge scene in the fixed range"
        )
    names = [
        (f"{OBJECTS}/lidar/{stamp}.bin", f"{OBJECTS}/labels_tracking/{stamp}.txt")
        for stamp in stamps
    ]
    with ThreadPoolExecutor(6) as pool:
        pending = [
            (
                pool.submit(source.fetch, sweep, 6 * 1024**2),
                pool.submit(source.fetch, labels, 100_000),
            )
            for sweep, labels in names
        ]
        frames = [
            read_frame(
                decode_sweep(sweep.result(), stamp),
                poses[stamp],
                labels.result(),
                poses[stamps[0]].world_from_sensor[:3, 3],
            )
            for (sweep, labels), stamp in zip(pending, stamps, strict=True)
        ]
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    engine = ort.InferenceSession(
        graph, sess_options=options, providers=["CPUExecutionProvider"]
    )
    candidates = np.array(
        [item.features for frame in frames for item in frame.proposals],
        dtype=np.float32,
    )
    scores = np.asarray(engine.run(None, {engine.get_inputs()[0].name: candidates})[1])[
        :, 1
    ]
    inputs = [
        (frame.timestamp_ns, tuple(candidate.xy for candidate in frame.proposals))
        for frame in frames
    ]
    truth = [frame.truth for frame in frames]
    raw, _ = compare_trackers(inputs, truth)
    filtered = score_filtered_tracking(frames, scores, cutoff)
    del filtered["label"]
    result = {
        "protocol": "frozen_model_and_validation_cutoff_first_complete_scene_24_to_43",
        "acceptance": "20 percent fewer unmatched outputs and no extra misses or ID switches versus unfiltered Stone Soup",
        "evidence": ATTRIBUTION,
        "input_objects": source.objects,
        "scene": index,
        "timestamps_us": stamps,
        "bytes": source.bytes,
        "source_layer_sha256": expected_sha256,
        "model_sha256": manifest["sha256"],
        "unfiltered": raw,
        "filtered": filtered,
    }
    with (destination / "blind-challenge.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "input_objects"},
            sort_keys=True,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output == Path(".tmp").resolve() or not output.is_relative_to(
        Path(".tmp").resolve()
    ):
        parser.error("choose a dedicated ignored .tmp challenge directory")
    if (output / "blind-challenge.json").exists():
        parser.error("use a new challenge directory")
    run(args.frozen, args.expected_sha256, output)


if __name__ == "__main__":
    main()
