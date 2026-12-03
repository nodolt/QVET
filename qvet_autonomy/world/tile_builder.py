"""Deterministic MCAP-to-WorldGraph tile construction baseline."""

from __future__ import annotations

from math import floor, hypot
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.localization.geo import wgs84_to_enu
from qvet_autonomy.localization.pose import interpolate_pose
from qvet_autonomy.perception.static_landmarks import (
    RigidTransform,
    StaticPointObservation,
    cluster_static_landmarks,
    localize_radar_point,
)
from qvet_autonomy.replay.channel_registry import load_schema_document
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader

PIPELINE_VERSION = "autonomy-world/0.3.0"
RESEARCH_RADAR_SUPPORT = "RESEARCH_PLANAR_RADAR_SUPPORT"
_IDENTITY_TRANSFORM = RigidTransform()


def build_world_tile(
    input_path: str | Path,
    *,
    radar_to_device: RigidTransform = _IDENTITY_TRANSFORM,
    device_to_vehicle: RigidTransform = _IDENTITY_TRANSFORM,
) -> WorldTileV1:
    events = tuple(SessionReader(input_path).iter_events())
    return build_world_tile_from_events(
        events,
        radar_to_device=radar_to_device,
        device_to_vehicle=device_to_vehicle,
    )


def build_world_tile_from_events(
    events: tuple[SessionEvent, ...],
    *,
    radar_to_device: RigidTransform = _IDENTITY_TRANSFORM,
    device_to_vehicle: RigidTransform = _IDENTITY_TRANSFORM,
    chunk_ids: tuple[str, ...] | None = None,
    canonical_origin: bool = False,
) -> WorldTileV1:
    """Build one tile from an already validated replay event sequence."""

    if not events:
        raise ValueError("WorldGraph construction requires a non-empty session")
    config = _single_topic_event(events, "/qvet/device_config")
    session_id = _required_string(config.payload, "session_id")
    sensor_config_hash = _required_string(config.payload, "sensor_config_hash")
    firmware_version = _required_string(config.payload, "firmware_version")
    research = (
        config.payload.get("source_dataset") is not None
        and config.payload.get("capture_profile") == "RAW_BENCH"
    )
    if chunk_ids is None:
        chunks = events_to_observation_chunks(
            events,
            session_id=session_id,
            sensor_config_hash=sensor_config_hash,
            firmware_version=firmware_version,
        )
        chunk_ids = tuple(chunk.chunk_id for chunk in chunks)
    poses = tuple(
        MobilePoseV1.from_dict(event.payload)
        for event in events
        if event.topic == "/qvet/gnss"
    )
    if not poses:
        raise ValueError("WorldGraph construction requires GNSS pose samples")
    origin_lat, origin_lon, origin_alt = _origin(poses[0])
    if canonical_origin:
        origin_lat = round(origin_lat, 6) or 0.0
        origin_lon = round(origin_lon, 6) or 0.0
        origin_alt = 0.0
    static_observations: list[StaticPointObservation] = []
    supports: dict[tuple[int, int], list[int]] = {}
    for event in events:
        if event.topic != "/qvet/radar":
            continue
        pose = interpolate_pose(poses, event.log_time_ns)
        pose_position_enu_m = wgs84_to_enu(
            pose.lat_deg,
            pose.lon_deg,
            pose.alt_m,
            origin_lat,
            origin_lon,
            origin_alt,
        )
        radar_frame = _required_object(event.payload, "radar_frame")
        visited: set[tuple[int, int]] = set()
        transform = RigidTransform(pose_position_enu_m, pose.orientation_enu_xyzw)
        for point in _required_array(radar_frame, "points"):
            if not isinstance(point, dict):
                raise TypeError("radar point must be a JSON object")
            radial_velocity = _optional_number(point, "radial_velocity_mps")
            xyz = (
                _required_number(point, "x_m"),
                _required_number(point, "y_m"),
                _required_number(point, "z_m"),
            )
            if research:
                if 3.0 <= hypot(*xyz[:2]) <= 60.0:
                    x, y, _ = transform.apply_point(
                        device_to_vehicle.apply_point(
                            radar_to_device.apply_point((xyz[0], xyz[1], 0.0))
                        )
                    )
                    visited.add((floor(x / 1.5), floor(y / 1.5)))
                continue
            if radial_velocity is None:
                continue
            localized = localize_radar_point(
                point_radar_m=xyz,
                radial_velocity_mps=radial_velocity,
                confidence=_required_number(point, "confidence"),
                pose=pose,
                pose_position_enu_m=pose_position_enu_m,
                radar_to_device=radar_to_device,
                device_to_vehicle=device_to_vehicle,
            )
            if localized is not None:
                static_observations.append(localized)
        for cell in visited:
            supports.setdefault(cell, []).append(event.log_time_ns)
    features = (
        tuple(
            WorldFeatureV1(
                feature_id=f"research-radar:{x}:{y}",
                feature_type=RESEARCH_RADAR_SUPPORT,
                coordinate_frame="local_enu",
                geometry_xyz_m=(((x + 0.5) * 1.5, (y + 0.5) * 1.5, 0.0),),
                first_seen_ns=times[0],
                last_seen_ns=times[-1],
                observation_count=len(times),
                confidence=min(1.0, len(times) / 8),
                status="PUBLISHED",
                source_session_ids=(session_id,),
                source_chunk_ids=chunk_ids,
            )
            for (x, y), times in sorted(supports.items())
            if len(times) >= 3
        )
        if research
        else cluster_static_landmarks(
            tuple(static_observations),
            session_id=session_id,
            chunk_ids=chunk_ids,
        )
    )
    observation_from_ns = events[0].log_time_ns
    observation_to_ns = events[-1].log_time_ns
    tile = WorldTileV1(
        tile_id=f"tile:enu:{origin_lat:.6f}:{origin_lon:.6f}",
        version=1,
        parent_version=None,
        produced_at_ns=observation_to_ns,
        observation_from_ns=observation_from_ns,
        observation_to_ns=observation_to_ns,
        coordinate_frame="local_enu",
        features=features,
        freshness_score=1.0,
        latest_useful_observation_ns=observation_to_ns,
        confidence=_tile_confidence(features),
        source_count=1,
        pipeline_version="autonomy-world/research-planar/1"
        if research
        else PIPELINE_VERSION,
        input_session_ids=(session_id,),
        input_chunk_ids=chunk_ids,
    )
    validation_errors = sorted(
        Draft202012Validator(
            load_schema_document("qvet.world_tile.v1.json")
        ).iter_errors(tile.to_dict()),
        key=lambda error: tuple(str(part) for part in error.path),
    )
    if validation_errors:
        location = ".".join(str(part) for part in validation_errors[0].path)
        raise ValueError(
            f"WorldTileV1 schema validation failed at {location or '<root>'}: "
            f"{validation_errors[0].message}"
        )
    return tile


def write_world_tile(tile: WorldTileV1, output_path: str | Path) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(tile.to_json() + "\n", encoding="utf-8")
    return output


def world_tile_summary(tile: WorldTileV1) -> dict[str, JsonValue]:
    geometry = tuple(
        point for feature in tile.features for point in feature.geometry_xyz_m
    )
    bounds: JsonValue = None
    if geometry:
        bounds = {
            "min_enu_m": [
                min(point[index] for point in geometry) for index in range(3)
            ],
            "max_enu_m": [
                max(point[index] for point in geometry) for index in range(3)
            ],
        }
    return {
        "tile_id": tile.tile_id,
        "feature_count": len(tile.features),
        "bounds": bounds,
        "freshness_score": tile.freshness_score,
        "observation_window": {
            "from_ns": tile.observation_from_ns,
            "to_ns": tile.observation_to_ns,
        },
    }


def _single_topic_event(events: tuple[SessionEvent, ...], topic: str) -> SessionEvent:
    matches = tuple(event for event in events if event.topic == topic)
    if len(matches) != 1:
        raise ValueError(f"session must contain exactly one {topic} message")
    return matches[0]


def _origin(pose: MobilePoseV1) -> tuple[float, float, float]:
    if pose.lat_deg is None or pose.lon_deg is None or pose.alt_m is None:
        raise ValueError("WorldGraph origin requires a complete WGS84 pose")
    return pose.lat_deg, pose.lon_deg, pose.alt_m


def _required_object(payload: dict[str, JsonValue], key: str) -> dict[str, JsonValue]:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise TypeError(f"{key} must be a JSON object")
    return value


def _required_array(payload: dict[str, JsonValue], key: str) -> list[JsonValue]:
    value = payload.get(key)
    if not isinstance(value, list):
        raise TypeError(f"{key} must be a JSON array")
    return value


def _required_string(payload: dict[str, JsonValue], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _required_number(payload: dict[str, JsonValue], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{key} must be numeric")
    return float(value)


def _optional_number(payload: dict[str, JsonValue], key: str) -> float | None:
    if payload.get(key) is None:
        return None
    return _required_number(payload, key)


def _tile_confidence(features: tuple[WorldFeatureV1, ...]) -> float:
    if not features:
        return 0.0
    return sum(feature.confidence for feature in features) / len(features)
