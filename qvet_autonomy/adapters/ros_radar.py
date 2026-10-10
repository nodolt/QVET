"""Convert QVET radar observations into ROS 2 radar_msgs JSON structures."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.perception.radar_adapter import RadarFrameSI, RadarPointSI
from qvet_autonomy.replay.records import RadarObservationRecord
from qvet_autonomy.replay.session_reader import SessionReader

Covariance6 = tuple[float, float, float, float, float, float]
Vector3 = tuple[float, float, float]

ROS_NO_CLASSIFICATION = 0
ROS_STATIC_CLASSIFICATION = 1
ROS_DYNAMIC_CLASSIFICATION = 2
UNKNOWN_VARIANCE = 1_000_000.0


@dataclass(frozen=True, slots=True)
class RosRadarMessages:
    scan: dict[str, JsonValue]
    tracks: dict[str, JsonValue]
    session_id: str
    observation_id: str


def radar_observation_to_ros(record: RadarObservationRecord) -> RosRadarMessages:
    """Convert one normalized FMCW observation into ROS RadarScan and RadarTracks."""

    stamp = _ros_stamp(record.observation.time_ns)
    header: dict[str, JsonValue] = {
        "stamp": {"sec": stamp[0], "nanosec": stamp[1]},
        "frame_id": record.radar_frame.coordinate_frame,
    }
    returns: list[JsonValue] = []
    tracks: list[JsonValue] = []
    for index, point in enumerate(record.radar_frame.points):
        range_m = math.sqrt(point.x_m**2 + point.y_m**2 + point.z_m**2)
        planar_range_m = math.hypot(point.x_m, point.y_m)
        azimuth_rad = math.atan2(point.y_m, point.x_m)
        elevation_rad = math.atan2(point.z_m, planar_range_m)
        returns.append(
            {
                "range": range_m,
                "azimuth": azimuth_rad,
                "elevation": elevation_rad,
                "doppler_velocity": point.radial_velocity_mps,
                "amplitude": (
                    point.rcs_dbsm
                    if point.rcs_dbsm is not None
                    else point.power_db
                ),
            }
        )
        if point.radial_velocity_mps is None:
            continue
        ray = _unit_ray(point, range_m)
        velocity = tuple(
            component * point.radial_velocity_mps for component in ray
        )
        measurement_variance = max(0.0001, (1.0 - point.confidence) ** 2)
        velocity_variance = max(0.0025, measurement_variance * 4.0)
        tracks.append(
            {
                "uuid": {
                    "uuid": list(
                        _track_uuid(
                            record.observation.session_id,
                            record.observation.observation_id,
                            index,
                        )
                    )
                },
                "position": _vector(point.x_m, point.y_m, point.z_m),
                "velocity": _vector(*velocity),
                "acceleration": _vector(0.0, 0.0, 0.0),
                "size": _vector(0.0, 0.0, 0.0),
                "classification": (
                    ROS_STATIC_CLASSIFICATION
                    if abs(point.radial_velocity_mps) < 0.25
                    else ROS_DYNAMIC_CLASSIFICATION
                ),
                "position_covariance": list(
                    _diagonal_covariance(measurement_variance)
                ),
                "velocity_covariance": list(
                    _diagonal_covariance(velocity_variance)
                ),
                "acceleration_covariance": list(
                    _diagonal_covariance(UNKNOWN_VARIANCE)
                ),
                "size_covariance": list(_diagonal_covariance(UNKNOWN_VARIANCE)),
            }
        )
    return RosRadarMessages(
        scan={
            "ros_message_type": "radar_msgs/msg/RadarScan",
            "header": header,
            "returns": returns,
        },
        tracks={
            "ros_message_type": "radar_msgs/msg/RadarTracks",
            "header": header,
            "tracks": tracks,
        },
        session_id=record.observation.session_id,
        observation_id=record.observation.observation_id,
    )


def observation_chunk_to_ros(
    chunk: ObservationChunkV1,
) -> tuple[RosRadarMessages, ...]:
    """Decode one checksummed observation chunk and convert its radar events."""

    encoded = base64.b64decode(chunk.payload_base64, validate=True)
    actual_checksum = hashlib.sha256(encoded).hexdigest()
    if not hmac.compare_digest(actual_checksum, chunk.checksum_sha256):
        raise ValueError("observation chunk checksum does not match its payload")
    raw_payload: object = json.loads(encoded.decode("utf-8"))
    payload = _required_mapping(raw_payload, "observation chunk payload")
    if payload.get("schema") != "qvet.observation_chunk_payload/1":
        raise ValueError("observation chunk payload schema is not supported")
    if payload.get("session_id") != chunk.session_id:
        raise ValueError("observation chunk session lineage does not match")
    raw_events = payload.get("events")
    if not isinstance(raw_events, list):
        raise ValueError("observation chunk events must be an array")
    messages: list[RosRadarMessages] = []
    for raw_event in raw_events:
        event = _required_mapping(raw_event, "observation chunk event")
        if event.get("topic") != "/qvet/radar":
            continue
        record_payload = _required_mapping(event.get("payload"), "radar payload")
        record = radar_observation_from_payload(record_payload)
        if record.observation.session_id != chunk.session_id:
            raise ValueError("radar observation session lineage does not match")
        messages.append(radar_observation_to_ros(record))
    return tuple(messages)


def radar_observation_from_payload(
    payload: Mapping[str, object],
) -> RadarObservationRecord:
    observation_payload = _required_mapping(payload.get("observation"), "observation")
    radar_payload = _required_mapping(payload.get("radar_frame"), "radar_frame")
    raw_points = radar_payload.get("points")
    if not isinstance(raw_points, list):
        raise ValueError("radar_frame.points must be an array")
    points = tuple(
        _radar_point(_required_mapping(point, "radar point")) for point in raw_points
    )
    radar_frame = RadarFrameSI(
        sensor_id=_required_string(radar_payload, "sensor_id"),
        frame_seq=_required_integer(radar_payload, "frame_seq"),
        sensor_time_ns=_required_integer(radar_payload, "sensor_time_ns"),
        coordinate_frame=_required_string(radar_payload, "coordinate_frame"),
        frequency_band_ghz=_required_string(radar_payload, "frequency_band_ghz"),
        points=points,
        confidence=_required_confidence(radar_payload, "confidence"),
    )
    return RadarObservationRecord(
        observation=MobileObservationV1.from_dict(observation_payload),
        radar_frame=radar_frame,
    )


def export_mcap_to_ros(input_path: str | Path) -> dict[str, JsonValue]:
    scans: list[JsonValue] = []
    tracks: list[JsonValue] = []
    session_ids: set[str] = set()
    observation_ids: list[JsonValue] = []
    for event in SessionReader(input_path).iter_events():
        if event.topic != "/qvet/radar":
            continue
        record = radar_observation_from_payload(event.payload)
        converted = radar_observation_to_ros(record)
        scans.append(converted.scan)
        tracks.append(converted.tracks)
        session_ids.add(converted.session_id)
        observation_ids.append(converted.observation_id)
    if not scans:
        raise ValueError("ROS radar export requires at least one radar observation")
    return {
        "schema": "qvet.ros_radar_export/1",
        "source_session_ids": sorted(session_ids),
        "source_observation_ids": observation_ids,
        "scans": scans,
        "tracks": tracks,
    }


def write_ros_export(payload: dict[str, JsonValue], output_path: str | Path) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    return output


def _radar_point(payload: Mapping[str, object]) -> RadarPointSI:
    return RadarPointSI(
        x_m=_required_number(payload, "x_m"),
        y_m=_required_number(payload, "y_m"),
        z_m=_required_number(payload, "z_m"),
        radial_velocity_mps=_optional_number(payload, "radial_velocity_mps"),
        radial_velocity_confidence=_required_confidence(
            payload, "radial_velocity_confidence"
        ),
        rcs_dbsm=_optional_number(payload, "rcs_dbsm"),
        snr_db=_optional_number(payload, "snr_db"),
        power_db=_optional_number(payload, "power_db"),
        confidence=_required_confidence(payload, "confidence"),
    )


def _ros_stamp(timestamp_ns: int) -> tuple[int, int]:
    if timestamp_ns < 0:
        raise ValueError("ROS timestamps must be non-negative")
    return divmod(timestamp_ns, 1_000_000_000)


def _unit_ray(point: RadarPointSI, range_m: float) -> Vector3:
    if range_m <= 0.0:
        return 1.0, 0.0, 0.0
    return point.x_m / range_m, point.y_m / range_m, point.z_m / range_m


def _vector(x: float, y: float, z: float) -> dict[str, JsonValue]:
    return {"x": x, "y": y, "z": z}


def _diagonal_covariance(variance: float) -> Covariance6:
    return variance, 0.0, 0.0, variance, 0.0, variance


def _track_uuid(session_id: str, observation_id: str, index: int) -> tuple[int, ...]:
    digest = hashlib.sha256(
        f"{session_id}:{observation_id}:{index}".encode("utf-8")
    ).digest()
    return tuple(digest[:16])


def _required_mapping(value: object, name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be an object")
    return value


def _required_string(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _required_integer(payload: Mapping[str, object], key: str) -> int:
    value = payload.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return value


def _required_number(payload: Mapping[str, object], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{key} must be finite")
    return result


def _optional_number(payload: Mapping[str, object], key: str) -> float | None:
    if payload.get(key) is None:
        return None
    return _required_number(payload, key)


def _required_confidence(payload: Mapping[str, object], key: str) -> float:
    value = _required_number(payload, key)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{key} must be within [0, 1]")
    return value
