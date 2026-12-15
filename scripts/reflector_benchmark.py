"""Blind straight-pass reflector controls and the pinned Boreas-RT replay."""

from __future__ import annotations

import argparse
import json
import random
import tempfile
from dataclasses import replace
from hashlib import sha256
from math import cos, hypot, sin
from pathlib import Path
from time import perf_counter
from typing import NamedTuple

from pydantic import TypeAdapter

from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.localization.geo import enu_to_wgs84
from qvet_autonomy.perception.radar_adapter import RadarFrameSI, RadarPointSI
from qvet_autonomy.perception.reflector_presence import Proof, Survey, project
from qvet_autonomy.perception.static_landmarks import Point3, RigidTransform
from qvet_autonomy.replay.records import (
    DeviceConfigV1,
    ImuSampleV1,
    RadarObservationRecord,
)
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.replay.session_writer import SessionWriter
from scripts.corridor_consumer import PinnedRelease, reflector_summary

REFERENCE = (41.7151, 44.8271, 480.0)
EXTENT = (44.0, 41.0, 45.0, 42.0)
START = 1_800_000_000_000_000_000
# Physical scene in ENU. Only the forward simulator reads these coordinates.
ARRAY = ((4.0, 9.6, 1.0), (5.6, 9.6, 1.0), (2.8, 11.4, 1.5))
SEEDS = (103, 211, 307, 401)


class Scene(NamedTuple):
    reflectors: tuple[Point3, ...] = ARRAY
    bias: float = 0.0
    delay_ms: int = 0
    visible_frames: int = 28
    first_rig: bool = False
    replay: bool = False
    lever_bound_m: float = 0.01


def shifted(dx: float) -> tuple[Point3, ...]:
    return tuple((x + dx, y, z) for x, y, z in ARRAY)


# Labels live outside the observation builder and consumer.
CASES = {
    "true": ("present", Scene()),
    "perturbed": ("present", Scene(bias=0.018, delay_ms=3)),
    "drift": ("present", Scene(shifted(0.17))),
    "occluded": ("present", Scene(visible_frames=0)),
    "clock": ("present", Scene(delay_ms=35)),
    "neighbor": ("absent", Scene(((4.045, 9.6, 1.0),), bias=-0.036)),
    "replica": ("absent", Scene(shifted(0.32), bias=-0.038)),
    "transient": ("absent", Scene(visible_frames=2)),
    "empty": ("absent", Scene(())),
    "swap": ("absent", Scene()),
    "same_rig": ("invalid", Scene(first_rig=True)),
    "alias": ("invalid", Scene(first_rig=True, replay=True)),
}


def capture(path: Path, scene: Scene, seed: int, session: str, start: int) -> Survey:
    """Forward model. No pin, earlier points, associations or scoring metadata."""
    rng = random.Random(seed)
    sensor = "front-" + session
    lever = (-0.35, 0.1, 0.7) if scene.first_rig else (0.26, 0.21, 0.91)
    angle = -0.07 if scene.first_rig else 0.04
    config = "sha256:" + sha256(sensor.encode()).hexdigest()
    speed = rng.uniform(4.2, 4.8)
    lane = rng.uniform(-0.2, 0.2)
    with SessionWriter(path) as writer:
        writer.write_config(
            DeviceConfigV1(
                session_id=session,
                configured_at_ns=1_000_000_000,
                sensor_config_hash=config,
                firmware_version="trial-1",
                capture_profile="NORMAL",
                radar_frequency_band_ghz="76-81",
            ),
            log_time_ns=start,
        )
        for tick in range(141):
            elapsed = tick / 100
            ns = tick * 10_000_000
            t = start + ns
            mono = 1_000_000_000 + ns
            if tick % 10 == 0:
                lat, lon, alt = enu_to_wgs84(
                    lane + scene.bias, elapsed * speed, 0.0, *REFERENCE
                )
                writer.write_pose(
                    MobilePoseV1(
                        session_id=session,
                        seq=tick // 10,
                        device_monotonic_ns=mono,
                        utc_ns=t,
                        utc_uncertainty_ns=100_000,
                        utc_confidence=1.0,
                        lat_deg=lat,
                        lon_deg=lon,
                        alt_m=alt,
                        position_confidence=1.0,
                        orientation_enu_xyzw=(0.0, 0.0, 0.0, 1.0),
                        orientation_confidence=1.0,
                        velocity_enu_mps=(0.0, speed, 0.0),
                        velocity_confidence=1.0,
                        position_covariance_m2=None,
                        orientation_covariance_rad2=None,
                        source="gnss_imu_fusion",
                    ),
                    log_time_ns=t,
                )
            writer.write_imu(
                ImuSampleV1(
                    session_id=session,
                    seq=tick,
                    device_monotonic_ns=mono,
                    utc_ns=t,
                    coordinate_frame="device_body",
                    acceleration_mps2=(0.0, 0.0, 9.80665),
                    acceleration_confidence=1.0,
                    angular_velocity_rps=(0.0, 0.0, 0.0),
                    angular_velocity_confidence=1.0,
                ),
                log_time_ns=t,
            )
            if tick % 5 or tick == 0 or tick == 140:
                continue
            seq = tick // 5 - 1
            # A foreground screen supplies closer echoes, never negative rays.
            objects = (
                scene.reflectors if seq < scene.visible_frames else ((2.0, 6.0, 1.0),)
            )
            points = []
            for x, y, z in (*objects, (-3.0, 10.0, 1.2)):
                dx = x - lane - lever[0]
                dy = y - (elapsed - scene.delay_ms / 1000) * speed - lever[1]
                dz = z - lever[2]
                r = hypot(dx, dy, dz)
                if dy < 0 or r < 3:
                    continue
                points.append(
                    RadarPointSI(
                        dx * cos(angle) + dy * sin(angle) + rng.uniform(-0.006, 0.006),
                        dy * cos(angle) - dx * sin(angle) + rng.uniform(-0.006, 0.006),
                        dz + rng.uniform(-0.006, 0.006),
                        -speed * dy / r + rng.uniform(-0.03, 0.03),
                        None,
                        None,
                        1.0,
                    )
                )
            rng.shuffle(points)
            observation = MobileObservationV1(
                session_id=session,
                observation_id=f"obs-{seq}",
                time_ns=t,
                pose_ref=f"fix-{tick // 10}",
                pose_confidence=1.0,
                sensor_id=sensor,
                coordinate_frame="radar_sensor",
                radar_frame_ref=f"rad-{seq}",
                radar_confidence=1.0,
                clock_confidence=1.0,
                quality_confidence=1.0,
            )
            frame = RadarFrameSI(
                sensor,
                seq,
                mono - scene.delay_ms * 1_000_000,
                "radar_sensor",
                "76-81",
                tuple(points),
                1.0,
            )
            writer.write_radar(
                RadarObservationRecord(observation, frame), log_time_ns=t
            )
    digest = sha256(path.read_bytes()).hexdigest()
    return Survey(
        source="fixture",
        capture_sha256=digest,
        recording_sha256=digest,
        config_hash=config,
        independent_mount_record="A" if scene.first_rig else "B",
        sensor=sensor,
        radar_to_device=RigidTransform(
            lever, (0.0, 0.0, sin(angle / 2), cos(angle / 2))
        ),
        device_to_vehicle=RigidTransform(),
        measured_xyz_and_doppler=True,
        pose_bound_m=0.04,
        lever_bound_m=scene.lever_bound_m,
        xyz_bound_m=0.025,
        angle_bound_rad=0.002,
        radar_time_bound_ns=500_000,
    )


def build_pin(path: Path, survey: Survey) -> PinnedRelease:
    # Select the three eastern peaks from the first recording only.
    first = project(path, survey, REFERENCE)
    last = first.views[-1]
    points = sorted(p for p in last.points if p[0] > 0)
    if len(points) != 3:
        raise ValueError("earlier capture lacks the reference array")
    features = []
    for point in points:
        lat, lon, alt = enu_to_wgs84(*point, *REFERENCE)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat, alt]},
                "properties": {"last_seen_ns": str(last.stamp), "confidence": 1.0},
            }
        )
    raw = json.dumps(
        {"type": "FeatureCollection", "features": features}, sort_keys=True
    ).encode()
    manifest = {
        "schema": "qvet.corridor_release/1",
        "release_id": "reflectors",
        "version": 1,
        "source": "fixture",
        "content": "static_radar_landmarks",
        "policy": "private",
        "crs": "OGC:CRS84h",
        "artifact_format": "application/geo+json",
        "feature_count": len(features),
        "artifact_bytes": len(raw),
        "artifact_sha256": sha256(raw).hexdigest(),
    }
    return PinnedRelease(1, manifest, raw)


def relabel(root: Path, original: Survey) -> Survey:
    """Repackage the original observations under new IDs, epoch and point order."""
    delta = 60_000_000_000
    imu = TypeAdapter(ImuSampleV1)
    radar = TypeAdapter(RadarFrameSI)
    path = root / "after.mcap"
    with SessionWriter(path) as writer:
        for event in SessionReader(root / "before.mcap").iter_events():
            t = event.log_time_ns + delta
            body = event.payload
            if event.topic == "/qvet/device_config":
                writer.write_config(
                    replace(DeviceConfigV1.from_dict(body), session_id="later"),
                    log_time_ns=t,
                )
            elif event.topic == "/qvet/gnss":
                writer.write_pose(
                    replace(MobilePoseV1.from_dict(body), session_id="later", utc_ns=t),
                    log_time_ns=t,
                )
            elif event.topic == "/qvet/imu":
                writer.write_imu(
                    replace(imu.validate_python(body), session_id="later", utc_ns=t),
                    log_time_ns=t,
                )
            elif event.topic == "/qvet/radar":
                obs = body["observation"]
                if not isinstance(obs, dict):
                    raise TypeError("expected radar observation")
                frame = radar.validate_python(body["radar_frame"])
                writer.write_radar(
                    RadarObservationRecord(
                        replace(
                            MobileObservationV1.from_dict(obs),
                            session_id="later",
                            time_ns=t,
                        ),
                        replace(frame, points=frame.points[::-1]),
                    ),
                    log_time_ns=t,
                )
    digest = sha256(path.read_bytes()).hexdigest()
    return original.model_copy(
        update={
            "capture_sha256": digest,
            "recording_sha256": digest,
            "independent_mount_record": "B",
        }
    )


def trial(root: Path, scene: Scene, seed: int, visit: int) -> dict[str, object]:
    root.mkdir()
    before = capture(
        root / "before.mcap", Scene(first_rig=True), seed, "earlier", START
    )
    after = (
        relabel(root, before)
        if scene.replay
        else capture(
            root / "after.mcap",
            scene,
            seed * 100 + visit,
            "later",
            START + 60_000_000_000,
        )
    )
    pin = build_pin(root / "before.mcap", before)
    (root / "v1-manifest.json").write_text(json.dumps(pin.manifest), encoding="utf-8")
    (root / "v1.geojson").write_bytes(pin.artifact)
    proof = Proof(
        release_id="reflectors",
        version=1,
        artifact_sha256=sha256(pin.artifact).hexdigest(),
        features=(1, 0, 2),
        reference=REFERENCE,
        before=before,
        after=after,
    )
    raw = proof.model_dump_json().encode()
    (root / "survey.json").write_bytes(raw)
    return reflector_summary(
        root, sha256(raw).hexdigest(), proof.release_id, pin, EXTENT
    )


def recorded(cache: Path) -> dict[str, object]:
    from scripts.replay_target_change_recorded import run
    from scripts.worldgraph_localization import Recording

    def pinned(name: str, expected: str) -> bytes:
        raw = (cache / name).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError("recorded input mismatch")
        return raw

    rec = Recording(
        cache / "worldgraph-localization-inputs-01",
        "b2f897733c4c999898c49f460183b3509e90b591e3da47ef3c5824f5467b5542",
    )
    prior = pinned(
        "worldgraph-localization-results-01/poses.jsonl",
        "fba7254a796c3db451e3d7ecb4abd2b7fcae29d8e6e3af06c022f29b096c6fd3",
    )
    pool = pinned(
        "useful-coverage-ray-verified-bytes.json",
        "bb84f23ab3baf5e94e8cb9b7d33cff43deb7ef06003fd8f32a483d651a97500f",
    )
    result = run(rec, prior, pool)
    rows = result["trial_windows"]
    planar = result["radar_planar_candidates_without_lidar_support"]
    inputs = result["input_sha256"]
    if (
        not isinstance(rows, list)
        or not isinstance(planar, list)
        or not isinstance(inputs, dict)
    ):
        raise TypeError("unexpected recorded replay")
    return {
        "windows": len(rows),
        "decoded_radar": result["decoded_radar"],
        "lidar": sum(w["lidar_returns"] for w in rows),
        "radar": sum(w["radar_projected_returns"] for w in rows),
        "targets": result["target_count"],
        "both_lidar": result["lidar_targets_supported_in_both_visits"],
        "planar_only_by_pass": [len(group) for group in planar],
        "unique_radar_extrinsics": len(
            {v for k, v in inputs.items() if k.endswith("T_radar_lidar.txt")}
        ),
        "eligible": result["eligible_radar_rescues"],
        "reason": result["radar_gate"],
        "ms": result["elapsed_ms"],
    }


def score(labels: list[str], calls: set[int]) -> dict[str, int]:
    positives = {i for i, label in enumerate(labels) if label == "present"}
    return {
        "correct": len(calls & positives),
        "false": len(calls - positives),
        "missed": len(positives - calls),
        "abstained": len(labels) - len(calls),
        "confirmed": len(calls),
    }


def benchmark(root: Path) -> dict[str, object]:
    rows: list[dict[str, object]] = []
    labels = []
    for seed in SEEDS:
        for visit, (name, (label, scene)) in enumerate(CASES.items()):
            folder = f"pass-{len(rows):02d}"
            result = trial(root / folder, scene, seed, visit)
            rows.append({"case": name, "folder": folder, **result})
            labels.append(label)
    nearest = {i for i, r in enumerate(rows) if r["nearest"] == "confirmed"}
    array = {i for i, r in enumerate(rows) if r["array"] == "confirmed"}

    def rank(i: int) -> tuple[float, str]:
        distance = rows[i]["nearest_m"]
        digests = rows[i]["capture_sha256"]
        if not isinstance(distance, float) or not isinstance(digests, list):
            raise TypeError("nearest confirmation requires distance and lineage")
        return distance, str(digests[1])

    ranked = sorted(nearest, key=rank)
    if len(array) > len(ranked):
        raise ValueError("invalid coverage comparison")
    matched = set(ranked[: len(array)])
    return {
        "n": len(rows),
        "present": labels.count("present"),
        "absent": labels.count("absent"),
        "invalid": labels.count("invalid"),
        "nearest": score(labels, nearest),
        "nearest_at_array_coverage": score(labels, matched),
        "array": score(labels, array),
        "by_case_order": ["nearest", "nearest_at_array_coverage", "array"],
        "by_case": {
            name: [
                sum(i in method for i, r in enumerate(rows) if r["case"] == name)
                for method in (nearest, matched, array)
            ]
            for name in CASES
        },
        "decisions": [
            {**r, "matched_nearest": i in matched} for i, r in enumerate(rows)
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--recorded", type=Path, help="directory with frozen Boreas-RT inputs"
    )
    parser.add_argument(
        "--output", type=Path, help="new directory for synthetic proofs and decisions"
    )
    args = parser.parse_args()
    started = perf_counter()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        if args.output:
            root = args.output
            root.mkdir()
        result = benchmark(root)
        if args.output:
            (root / "results.json").write_text(
                json.dumps(result, indent=2), encoding="utf-8"
            )
        result.pop("decisions")
        result["ms"] = round((perf_counter() - started) * 1000)
        print(
            json.dumps(
                {"fixture": result, "independent_physical_trials": 0}, sort_keys=True
            )
        )
    if args.recorded:
        print(json.dumps({"same_rig": recorded(args.recorded)}, sort_keys=True))


if __name__ == "__main__":
    main()
