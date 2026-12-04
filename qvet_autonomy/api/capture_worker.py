"""Process completed enterprise captures into versioned intelligence datasets."""

from __future__ import annotations

import json
import sqlite3
import time
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from qvet_autonomy.api.device_proof import chunk_commitment
from qvet_autonomy.api.store import (
    CaptureLease,
    CaptureLeaseLost,
    CaptureSession,
    EnterpriseStore,
)
from qvet_autonomy.behavior.extractor import extract_behavior_from_events
from qvet_autonomy.collection.health import HealthReport, analyze_health
from qvet_autonomy.contracts._base import (
    JsonValue,
    canonical_json,
    deterministic_id,
    serialize_value,
)
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.contracts.world_tile import WorldTileV1
from qvet_autonomy.ingest.pipeline import decode_observation_chunk
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.records import DeviceConfigV1
from qvet_autonomy.replay.session_reader import SessionEvent
from qvet_autonomy.world.store import WorldGraphStore
from qvet_autonomy.world.tile_builder import build_world_tile_from_events

_MAX_CHUNKS = 256
_MAX_CAPTURE_BYTES = 32 * 1024 * 1024
_MAX_EVENTS = 8192
_MAX_POSE_GAP_NS = 250_000_000
_MAX_RADAR_RANGE_M = 500


@dataclass(frozen=True, slots=True)
class CaptureCalibration:
    calibration_id: str
    radar_sensor_id: str | None
    radar_to_device: RigidTransform = field(default_factory=RigidTransform)
    device_to_vehicle: RigidTransform = field(default_factory=RigidTransform)

    @property
    def sha256(self) -> str:
        return sha256(canonical_json(serialize_value(self)).encode("utf-8")).hexdigest()


def load_capture_calibrations(
    path: Path,
) -> dict[tuple[str, str, str], CaptureCalibration]:
    with path.open("rb") as source:
        raw = source.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("calibration manifest is too large")
    document: object = json.loads(raw)
    if (
        not isinstance(document, dict)
        or document.keys() != {"schema", "profiles"}
        or document["schema"] != "qvet.capture_calibrations/1"
        or not isinstance(document["profiles"], list)
        or not document["profiles"]
    ):
        raise ValueError("invalid capture calibration manifest")
    profiles: dict[tuple[str, str, str], CaptureCalibration] = {}
    for profile in document["profiles"]:
        if not isinstance(profile, dict) or profile.keys() != {
            "tenant_id",
            "device_id",
            "sensor_config_hash",
            "radar_sensor_id",
            "radar_to_device",
            "device_to_vehicle",
        }:
            raise ValueError("invalid capture calibration profile")
        identity = tuple(
            profile[name]
            for name in (
                "tenant_id",
                "device_id",
                "sensor_config_hash",
                "radar_sensor_id",
            )
        )
        tenant, device, config, sensor = identity
        if not all(isinstance(value, str) and value for value in identity):
            raise ValueError(
                "capture calibration identifiers must be non-empty strings"
            )
        radar = _parse_transform(profile["radar_to_device"])
        vehicle = _parse_transform(profile["device_to_vehicle"])
        key = (tenant, device, config)
        if key in profiles:
            raise ValueError("duplicate capture calibration profile")
        material: dict[str, JsonValue] = {
            "sensor": sensor,
            "radar": [*radar.translation_xyz_m, *radar.rotation_xyzw],
            "vehicle": [*vehicle.translation_xyz_m, *vehicle.rotation_xyzw],
        }
        profiles[key] = CaptureCalibration(
            "sha256:" + sha256(canonical_json(material).encode()).hexdigest(),
            sensor,
            radar,
            vehicle,
        )
    return profiles


def _parse_transform(value: object) -> RigidTransform:
    if not isinstance(value, list) or len(value) != 7:
        raise ValueError(
            "calibration transform must contain XYZ metres and an XYZW quaternion"
        )
    x, y, z, qx, qy, qz, qw = value
    if any(type(item) not in (float, int) for item in value):
        raise ValueError("calibration transform must contain only numbers")
    return RigidTransform(
        (float(x), float(y), float(z)),
        (float(qx), float(qy), float(qz), float(qw)),
    )


class CaptureWorker:
    def __init__(
        self,
        access: EnterpriseStore,
        world: WorldGraphStore,
        *,
        calibrations: dict[tuple[str, str, str], CaptureCalibration] | None = None,
        assume_aligned: bool = False,
        clock: Callable[[], int] = time.time_ns,
        lease_ns: int = 180_000_000_000,
    ) -> None:
        self.access = access
        self.world = world
        self.calibrations = dict(calibrations or {})
        self.assume_aligned = assume_aligned
        self.clock = clock
        self.lease_ns = lease_ns

    def run_once(self) -> str | None:
        lease = self.access.claim_capture(now_ns=self.clock(), lease_ns=self.lease_ns)
        if lease is None:
            return None
        session = lease.session
        calibration = self.calibrations.get(
            (session.tenant_id, session.device_id, session.sensor_config_hash)
        )
        if calibration is None:
            if not self.assume_aligned:
                return self._fail(lease, "CALIBRATION_NOT_CONFIGURED", retry=False)
            calibration = CaptureCalibration("assumed-aligned", None)
        try:
            tile, dataset, health = self._build(session, calibration)
        except (
            ValueError,
            TypeError,
            ArithmeticError,
            RecursionError,
            PermissionError,
        ):
            return self._fail(lease, "INVALID_OR_UNSUPPORTED_CAPTURE", retry=False)
        except (sqlite3.OperationalError, OSError):
            return self._fail(lease, "CAPTURE_STORAGE_UNAVAILABLE", retry=True)
        try:
            self.access.publish_capture_tile(
                tenant_id=session.tenant_id,
                session_id=session.session_id,
                tile=tile,
                world_store=self.world,
                processed_at_ns=self.clock(),
                lease=lease,
                dataset_json=dataset,
                health=health,
            )
        except CaptureLeaseLost:
            return "LEASE_LOST"
        except ValueError:
            return self._fail(lease, "WORLDGRAPH_PUBLICATION_REJECTED", retry=False)
        except (sqlite3.OperationalError, OSError):
            return self._fail(lease, "WORLDGRAPH_STORAGE_UNAVAILABLE", retry=True)
        return "PUBLISHED"

    def _fail(self, lease: CaptureLease, code: str, *, retry: bool) -> str:
        if not self.access.fail_capture(lease, code, now_ns=self.clock(), retry=retry):
            return "LEASE_LOST"
        session = lease.session
        return self.access.capture_session(session.tenant_id, session.session_id).status

    def _build(
        self, session: CaptureSession, calibration: CaptureCalibration
    ) -> tuple[WorldTileV1, str, HealthReport | None]:
        if not 1 <= session.expected_chunk_count <= _MAX_CHUNKS:
            raise ValueError("capture exceeds the processing chunk limit")
        attestation = self.access.capture_attestation(
            session.tenant_id, session.session_id
        )
        signed = None
        if attestation is not None:
            signed, key, _ = attestation
            signed.verify(key)
            if (
                calibration.calibration_id == "assumed-aligned"
                or signed.manifest.calibration_sha256 != calibration.sha256
            ):
                raise ValueError(
                    "signed calibration does not match the registered transforms"
                )
        events: list[SessionEvent] = []
        input_chunks: list[str] = []
        input_checksums: list[JsonValue] = []
        size = 0
        for chunk in self.access.iter_capture_chunks(session):
            if signed is not None:
                entry = signed.manifest.chunks[len(input_chunks)]
                if (entry.chunk_id, entry.sha256) != (
                    chunk.chunk_id,
                    chunk_commitment(chunk),
                ):
                    raise ValueError("stored chunk does not match the signed manifest")
            size += chunk.uncompressed_size_bytes
            if size > _MAX_CAPTURE_BYTES:
                raise ValueError("capture exceeds the processing byte limit")
            batch = decode_observation_chunk(
                chunk, max_events=_MAX_EVENTS - len(events)
            )
            if events and (
                batch[0].sequence != events[-1].sequence + 1
                or batch[0].log_time_ns < events[-1].log_time_ns
            ):
                raise ValueError("capture events are discontinuous")
            events.extend(batch)
            input_chunks.append(chunk.chunk_id)
            input_checksums.append(chunk.checksum_sha256)
        if not events or len(input_chunks) != session.expected_chunk_count:
            raise ValueError("capture manifest is incomplete")
        if signed is not None and (
            events[0].log_time_ns != int(signed.manifest.observation_from_ns)
            or events[-1].log_time_ns != int(signed.manifest.observation_to_ns)
            or events[0].sequence != int(signed.manifest.sequence_start)
            or events[-1].sequence != int(signed.manifest.sequence_end)
        ):
            raise ValueError("decoded events do not match signed capture bounds")
        configs = [
            event.payload for event in events if event.topic == "/qvet/device_config"
        ]
        if (
            len(configs) != 1
            or events[0].topic != "/qvet/device_config"
            or configs[0]["sensor_config_hash"] != session.sensor_config_hash
            or configs[0]["firmware_version"] != session.firmware_version
        ):
            raise ValueError("capture configuration does not match ingestion metadata")
        configuration = DeviceConfigV1.from_dict(configs[0])
        if (
            attestation is not None
            and attestation[2] == "operational"
            and (
                configuration.source_dataset is not None
                or configuration.capture_profile != "NORMAL"
            )
        ):
            raise ValueError("operational captures require normal, non-research input")
        poses = _validated_poses(events)
        _validate_radar_timing(
            events, [timestamp for timestamp, _ in poses], calibration
        )
        chunk_ids = tuple(input_chunks)
        tile = build_world_tile_from_events(
            tuple(events),
            chunk_ids=chunk_ids,
            canonical_origin=True,
            radar_to_device=calibration.radar_to_device,
            device_to_vehicle=calibration.device_to_vehicle,
        )
        if not tile.features:
            raise ValueError("capture did not produce localized landmarks")
        namespace = deterministic_id(
            "qvet.worldgraph.research_tenant/1"
            if configuration.source_dataset is not None
            else "qvet.worldgraph.tenant/1",
            session.tenant_id,
            length=64,
        )
        tile = replace(tile, tile_id=f"{tile.tile_id}:{namespace}")
        behavior = extract_behavior_from_events(tuple(events), chunk_ids=chunk_ids)
        first_pose = poses[0][1]
        data: dict[str, JsonValue] = {
            "session_id": session.session_id,
            "sensor_config_hash": session.sensor_config_hash,
            "firmware_version": session.firmware_version,
            "calibration_id": calibration.calibration_id,
            "pipeline_version": tile.pipeline_version,
            "input_chunk_ids": [item for item in input_chunks],
            "input_chunk_sha256": input_checksums,
            "observation_from_ns": str(tile.observation_from_ns),
            "observation_to_ns": str(tile.observation_to_ns),
            "coordinate_frame": tile.coordinate_frame,
            "origin_wgs84": [
                float(tile.tile_id.split(":")[2]),
                float(tile.tile_id.split(":")[3]),
                0,
            ],
            "quality": {
                "message_counts": dict(Counter(event.topic for event in events)),
                "landmark_count": len(tile.features),
                "landmark_confidence": tile.confidence,
            },
            "features": [
                _stringify_timestamps(feature.to_dict()) for feature in tile.features
            ],
            "ego_trajectory": [
                _pose_record(timestamp, pose) for timestamp, pose in poses
            ],
            "ego_behavior_origin_wgs84": [
                first_pose.lat_deg,
                first_pose.lon_deg,
                first_pose.alt_m,
            ],
            "ego_behavior": _stringify_timestamps(behavior.to_dict()),
        }
        if configuration.source_dataset is not None:
            data["research_provenance"] = {
                "dataset": configuration.source_dataset,
                "license": configuration.source_license,
                "attribution": configuration.source_attribution,
                "url": configuration.source_url,
            }
        if signed is not None:
            data["capture_manifest_sha256"] = signed.sha256
            data["calibration_sha256"] = calibration.sha256
            data["capture_authentication"] = "enrolled_ed25519"
            if attestation is not None:
                data["capture_source"] = attestation[2]
        health = None
        if signed is not None and attestation is not None:
            health = analyze_health(
                events,
                manifest_sha256=signed.sha256,
                source=attestation[2],
                key_epoch=signed.manifest.key_epoch,
            )
        return tile, canonical_json(data), health


def _validated_poses(events: list[SessionEvent]) -> list[tuple[int, MobilePoseV1]]:
    poses = [
        (event.log_time_ns, MobilePoseV1.from_dict(event.payload))
        for event in events
        if event.topic == "/qvet/gnss"
    ]
    if (
        len(poses) < 2
        or any(right[0] <= left[0] for left, right in pairwise(poses))
        or any(
            pose.utc_ns != timestamp
            or not pose.utc_confidence
            or pose.utc_uncertainty_ns is None
            or pose.utc_uncertainty_ns > _MAX_POSE_GAP_NS
            or pose.position_confidence <= 0
            for timestamp, pose in poses
        )
    ):
        raise ValueError("capture requires ordered, synchronized GNSS positions")
    return poses


def _validate_radar_timing(
    events: list[SessionEvent], times: list[int], calibration: CaptureCalibration
) -> None:
    radar_count = 0
    observed_sensor = calibration.radar_sensor_id
    previous_sensor_time = -1
    for event in events:
        if event.topic != "/qvet/radar":
            continue
        radar_count += 1
        observation = event.payload["observation"]
        frame = event.payload["radar_frame"]
        if not isinstance(observation, dict) or not isinstance(frame, dict):
            raise TypeError("invalid radar payload")
        if observed_sensor is None and isinstance(frame["sensor_id"], str):
            observed_sensor = frame["sensor_id"]
        sensor_time = frame["sensor_time_ns"]
        if (
            observation["time_ns"] != event.log_time_ns
            or observation["sensor_id"] != observed_sensor
            or frame["sensor_id"] != observed_sensor
            or type(sensor_time) is not int
            or sensor_time <= previous_sensor_time
        ):
            raise ValueError(
                "radar payload does not match the calibrated sensor clock or identity"
            )
        previous_sensor_time = sensor_time
        points = frame["points"]
        if not isinstance(points, list) or any(
            not isinstance(point, dict)
            or any(
                not isinstance(value, (int, float)) or abs(value) > _MAX_RADAR_RANGE_M
                for value in (point["x_m"], point["y_m"], point["z_m"])
            )
            for point in points
        ):
            raise ValueError("radar points exceed the supported coordinate bounds")
        index = bisect_left(times, event.log_time_ns)
        if index < len(times) and times[index] == event.log_time_ns:
            continue
        if (
            not 0 < index < len(times)
            or times[index] - times[index - 1] > _MAX_POSE_GAP_NS
        ):
            raise ValueError("radar measurement has no synchronized GNSS bracket")
    if not radar_count:
        raise ValueError("capture requires radar observations")


def _pose_record(timestamp: int, pose: MobilePoseV1) -> dict[str, JsonValue]:
    return {
        "timestamp_ns": str(timestamp),
        "lat_deg": pose.lat_deg,
        "lon_deg": pose.lon_deg,
        "alt_m": pose.alt_m,
        "position_confidence": pose.position_confidence,
        "velocity_enu_mps": None
        if pose.velocity_enu_mps is None
        else list(pose.velocity_enu_mps),
    }


def _stringify_timestamps(value: JsonValue) -> JsonValue:
    if isinstance(value, list):
        return [_stringify_timestamps(item) for item in value]
    if isinstance(value, dict):
        return {
            key: str(item)
            if key.endswith("_ns") and type(item) is int
            else _stringify_timestamps(item)
            for key, item in value.items()
        }
    return value
