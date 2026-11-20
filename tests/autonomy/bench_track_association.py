"""Compare point association under crossings, missed detections, and clutter."""

from __future__ import annotations

import json
import math
import random
import statistics
import time
from dataclasses import asdict, dataclass

Point = tuple[float, float]
Detection = tuple[int | None, Point]
SIGMA_M = 0.18
STEP_S = 0.2


@dataclass(slots=True)
class Track:
    point: Point
    sample: int
    velocity: Point = (0.0, 0.0)
    truth: int | None = None


@dataclass(slots=True)
class Metrics:
    detections: int = 0
    matched_targets: int = 0
    id_switches: int = 0
    clutter_matches: int = 0


def sequence(seed: int) -> list[list[Detection]]:
    rng = random.Random(seed)
    crossing = seed % 2 == 0
    paths = (
        ((-9.0, rng.uniform(-0.7, 0.7)), (2.3, 0.12)),
        ((8.0, rng.uniform(-0.7, 0.7)), (-2.0, -0.12)),
        ((0.4 if crossing else 6.0, -7.0), (0.04, 1.85)),
    )
    frames: list[list[Detection]] = []
    for sample in range(44):
        t = sample * STEP_S
        frame: list[Detection] = []
        for target, (origin, velocity) in enumerate(paths):
            if sample > 1 and (
                rng.random() < 0.06 or (target == 1 and sample in (18, 19))
            ):
                continue
            frame.append(
                (
                    target,
                    (
                        origin[0] + t * velocity[0] + rng.gauss(0, SIGMA_M),
                        origin[1] + t * velocity[1] + rng.gauss(0, SIGMA_M),
                    ),
                )
            )
        if sample > 1:
            frame.extend(
                (None, (rng.uniform(-7, 7), rng.uniform(-3, 3))) for _ in range(2)
            )
        rng.shuffle(frame)
        frames.append(frame)
    return frames


def measure(frames: list[list[Detection]], *, predict: bool, metrics: Metrics) -> None:
    tracks = [Track(point, 0, truth=label) for label, point in frames[0]]
    for sample, detections in enumerate(frames[1:], 1):
        candidates: list[tuple[float, int, int]] = []
        for index, track in enumerate(tracks):
            age = sample - track.sample
            dt = age * STEP_S
            position = (
                (
                    track.point[0] + dt * track.velocity[0],
                    track.point[1] + dt * track.velocity[1],
                )
                if predict
                else track.point
            )
            variance = 2 * SIGMA_M**2 + (0.85 * dt) ** 2
            for detection, (_, point) in enumerate(detections):
                ratio = math.dist(position, point) ** 2 / variance
                if ratio <= 20:
                    candidates.append((ratio, index, detection))
        track_matches: set[int] = set()
        detection_matches: set[int] = set()
        metrics.detections += sum(label is not None for label, _ in detections)
        for _, index, detection in sorted(candidates):
            if index in track_matches or detection in detection_matches:
                continue
            track_matches.add(index)
            detection_matches.add(detection)
            label, point = detections[detection]
            track = tracks[index]
            dt = (sample - track.sample) * STEP_S
            track.velocity = (
                0.65 * track.velocity[0] + 0.35 * (point[0] - track.point[0]) / dt,
                0.65 * track.velocity[1] + 0.35 * (point[1] - track.point[1]) / dt,
            )
            track.point, track.sample = point, sample
            if label is None:
                metrics.clutter_matches += 1
                continue
            metrics.matched_targets += 1
            metrics.id_switches += int(track.truth != label)
            track.truth = label


def main() -> None:
    scenes = [sequence(seed) for seed in range(32)]
    report: dict[str, object] = {
        "scenes": len(scenes),
        "frames_per_scene": len(scenes[0]),
        "measurement_sigma_m": SIGMA_M,
    }
    for name, predict in (("last_detection", False), ("constant_velocity", True)):
        times: list[float] = []
        metrics = Metrics()
        for scene in scenes:
            started = time.perf_counter()
            measure(scene, predict=predict, metrics=metrics)
            times.append((time.perf_counter() - started) * 1_000)
        report[name] = {
            **asdict(metrics),
            "misses": metrics.detections - metrics.matched_targets,
            "p50_scene_ms": statistics.median(times),
            "p95_scene_ms": sorted(times)[math.ceil(0.95 * len(times)) - 1],
        }
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
