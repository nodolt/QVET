"""Private local capture intake. Reuse production chunk admission and worker as-is."""

from __future__ import annotations

import json
import os
from collections import Counter
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from qvet_autonomy.api.capture_worker import CaptureCalibration, CaptureWorker
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import canonical_json, serialize_value
from qvet_autonomy.ingest.boreas import RADAR_SENSOR_ID
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.records import DeviceConfigV1
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.world.landmark_revision import Echo, Visit
from qvet_autonomy.world.store import WorldGraphStore

OWNER = "lab"
CACHED = Path(".tmp/field-capture-boreas-01")
BOREAS_SHA = "1ad375601b0f0be9ef6fc3ba4bddf96147d8117295d3983f9a85f7c9142a2674"


def encode(value: object) -> bytes:
    return canonical_json(serialize_value(value)).encode()


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def write_once(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"immutable record differs: {path.name}")
        return
    # A killed writer must not leave a partial receipt at the archive path.
    with NamedTemporaryFile(dir=path.parent, delete=False) as target:
        target.write(data)
    try:
        os.link(target.name, path)
    finally:
        Path(target.name).unlink()


def profile(rig: str) -> CaptureCalibration:
    # Simulated surveyed lever arms, radar -> device -> vehicle, aligned axes.
    if rig not in {f"rig{i}" for i in range(9)}:
        raise ValueError("unregistered simulated rig")
    offset = int(rig.removeprefix("rig")) * 0.035
    return CaptureCalibration(
        "fixture-" + rig, rig, RigidTransform((offset, 0.15, 0.8))
    )


def cached_profile() -> CaptureCalibration:
    import numpy as np

    folder = CACHED / "boreas-2020-11-26-13-58/calib"
    body, radar = (folder / f for f in ("T_applanix_lidar.txt", "T_radar_lidar.txt"))
    m = np.loadtxt(body) @ np.linalg.inv(np.loadtxt(radar))
    # This particular Navtech calibration is a half-turn about a horizontal axis.
    x = float(((1 + m[0, 0]) / 2) ** 0.5)
    transform = RigidTransform(
        (float(m[0, 3]), float(m[1, 3]), float(m[2, 3])),
        (x, float(m[1, 0] / (2 * x)), 0.0, 0.0),
    )
    for i in range(3):
        if not np.allclose(
            transform.apply_point(tuple(np.eye(3)[i])), m[:3, i] + m[:3, 3]
        ):
            raise ValueError("unexpected cached transform")
    return CaptureCalibration(
        "sha256:" + digest(body.read_bytes() + radar.read_bytes()),
        RADAR_SENSOR_ID,
        transform,
    )


def intake(
    root: Path,
    path: Path,
    calibration: CaptureCalibration,
    received: int,
    *,
    interrupt: bool = False,
) -> tuple[Visit | None, dict[str, object]]:
    start = perf_counter()
    mcap = digest(path.read_bytes())
    events = tuple(SessionReader(path).iter_events())
    config = DeviceConfigV1.from_dict(events[0].payload)
    session = config.session_id
    rig = calibration.radar_sensor_id
    if rig is None or received < events[-1].log_time_ns:
        raise ValueError("invalid acquisition")
    recorded = config.source_dataset is not None
    if recorded:
        if (
            mcap != BOREAS_SHA
            or config.capture_profile != "RAW_BENCH"
            or config.source_license != "CC BY 4.0"
        ):
            raise ValueError("unexpected recording")
    elif (
        config.capture_profile != "NORMAL"
        or calibration != profile(rig)
        or config.sensor_config_hash != "sha256:" + calibration.sha256
    ):
        raise ValueError("unregistered fixture mount")
    radar = [e for e in events if e.topic == "/qvet/radar"]
    frames = [json.loads(encode(e.payload["radar_frame"])) for e in radar]
    # Ignore session, device and object identifiers when detecting a replay.
    acquisition = digest(encode([(f["sensor_time_ns"], f["points"]) for f in frames]))
    chunks = events_to_observation_chunks(
        events,
        session_id=session,
        sensor_config_hash=config.sensor_config_hash,
        firmware_version=config.firmware_version,
        max_events_per_chunk=32,
    )
    decode = perf_counter()
    with (
        EnterpriseStore(root / "access.db", root / "chunks") as access,
        WorldGraphStore(root / "tiles.db") as world,
    ):
        access.create_tenant(OWNER, OWNER)
        access.register_device(OWNER, rig)
        access.start_capture_session(
            tenant_id=OWNER,
            device_id=rig,
            session_id=session,
            expected_chunk_count=len(chunks),
            sensor_config_hash=config.sensor_config_hash,
            firmware_version=config.firmware_version,
            created_at_ns=received,
        )
        retries = sum(access.store_chunk(OWNER, c).replayed for c in chunks)
        status = access.complete_capture_session(OWNER, session, received)
        if interrupt:
            if not access.claim_capture(now_ns=received, lease_ns=1):
                raise RuntimeError("expected worker lease")
            return None, {"interrupted": session}
        worker = CaptureWorker(
            access,
            world,
            calibrations={(OWNER, rig, config.sensor_config_hash): calibration},
            clock=lambda: received + 2,
        )
        if status.status != "PUBLISHED" and worker.run_once() != "PUBLISHED":
            raise ValueError(
                f"worker rejected capture: {access.capture_processing_error(OWNER, session)}"
            )
        dataset = access.get_capture_dataset(OWNER, session)
        if not dataset or not isinstance(dataset["data"], dict):
            raise ValueError("missing worker data")
        data = dataset["data"]
        tile = world.version(str(dataset["tile_id"]), int(str(dataset["tile_version"])))
        if (
            session not in tile.input_session_ids
            or data["calibration_id"] != calibration.calibration_id
            or data["coordinate_frame"] != "local_enu"
            or data["input_chunk_sha256"] != [c.checksum_sha256 for c in chunks]
        ):
            raise ValueError("worker lineage mismatch")
        points = [p for f in frames for p in f["points"]]
        info: dict[str, object] = {
            "mcap_sha256": mcap,
            "calibration_sha256": calibration.sha256,
            "sensor_profile": config.capture_profile,
            "source": config.source_dataset or "fixture",
            "license": config.source_license,
            "channels": dict(Counter(e.topic for e in events)),
            "radar_time_ns": [radar[0].log_time_ns, radar[-1].log_time_ns],
            "radar_gaps_ns": [
                r.log_time_ns - l.log_time_ns for l, r in pairwise(radar)
            ],
            "points": len(points),
            "nonzero_z": sum(p["z_m"] != 0 for p in points),
            "nonzero_rate": sum(bool(p.get("radial_velocity_mps")) for p in points),
            "rate_present": sum(
                p.get("radial_velocity_mps") is not None for p in points
            ),
            "chunks": len(chunks),
            "replayed_chunks": retries,
            "tile_version": dataset["tile_version"],
            "features": len(data["features"]),
            "pipeline": data["pipeline_version"],
            "dataset_sha256": dataset["data_sha256"],
            "decode_chunk_ms": (decode - start) * 1000,
            "total_ms": (perf_counter() - start) * 1000,
        }
        if recorded:
            return None, info
        echoes = tuple(
            Echo(
                feature=f["feature_id"],
                xyz=tuple(f["geometry_xyz_m"][0]),
                last_ns=int(f["last_seen_ns"]),
                scans=f["observation_count"],
            )
            for f in data["features"]
        )
        visit = Visit(
            session=session,
            rig=rig,
            acquisition=acquisition,
            mcap=mcap,
            dataset=str(dataset["data_sha256"]),
            calibration=calibration.sha256,
            chunks=tuple(data["input_chunk_sha256"]),
            origin=tuple(data["origin_wgs84"]),
            start_ns=int(data["observation_from_ns"]),
            end_ns=int(data["observation_to_ns"]),
            received_ns=received,
            echoes=echoes,
        )
        return visit, info
