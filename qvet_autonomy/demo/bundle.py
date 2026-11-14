"""Canonical end-to-end artifact for the QVET Autonomy product demo."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from dataclasses import replace
from pathlib import Path

import h3

from qvet_autonomy.behavior.extractor import extract_behavior_from_events
from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.freshness.decay import (
    DEFAULT_HALF_LIFE_SECONDS,
    FreshnessObservation,
    aggregate_h3_freshness,
)
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.localization.geo import wgs84_to_enu
from qvet_autonomy.missions.manager import generate_mapping_mission
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader
from qvet_autonomy.rewards.fees import split_protocol_fee
from qvet_autonomy.rewards.quoter import quote_reward
from qvet_autonomy.world.tile_builder import build_world_tile_from_events

DEMO_ORIGIN_LAT = 41.7151
DEMO_ORIGIN_LON = 44.8271
DEMO_H3_RESOLUTION = 9
DEMO_BASELINE_FRESHNESS = 0.27
DEMO_CAMPAIGN_ID = "qvet-demo-campaign"
DEMO_FEE_BPS = 200


def build_demo_bundle(input_path: str | Path) -> dict[str, JsonValue]:
    """Run the complete deterministic pipeline and return one web artifact."""

    source = Path(input_path)
    source_bytes = source.read_bytes()
    events = tuple(SessionReader(source).iter_events())
    if not events:
        raise ValueError("demo bundle requires a non-empty MCAP session")
    config = _single_event(events, "/qvet/device_config")
    session_id = _required_string(config.payload, "session_id")
    chunks = events_to_observation_chunks(
        events,
        session_id=session_id,
        sensor_config_hash=_required_string(config.payload, "sensor_config_hash"),
        firmware_version=_required_string(config.payload, "firmware_version"),
    )
    tile = build_world_tile_from_events(events)
    behavior = extract_behavior_from_events(events)
    end_ns = events[-1].log_time_ns
    start_ns = events[0].log_time_ns
    target_h3 = h3.latlng_to_cell(
        DEMO_ORIGIN_LAT, DEMO_ORIGIN_LON, DEMO_H3_RESOLUTION
    )
    baseline_age_seconds = -math.log(DEMO_BASELINE_FRESHNESS) * (
        DEFAULT_HALF_LIFE_SECONDS / math.log(2.0)
    )
    baseline_observed_ns = end_ns - round(baseline_age_seconds * 1_000_000_000)
    baseline_freshness = aggregate_h3_freshness(
        target_h3,
        (FreshnessObservation(last_observed_ns=baseline_observed_ns),),
        current_time_ns=end_ns,
    )
    refreshed_freshness = aggregate_h3_freshness(
        target_h3,
        (FreshnessObservation(last_observed_ns=end_ns),),
        current_time_ns=end_ns,
    )
    mission = generate_mapping_mission(
        campaign_id=DEMO_CAMPAIGN_ID,
        target_cells=(target_h3,),
        valid_from_ns=end_ns - 1_000_000_000,
        valid_until_ns=end_ns + 86_400_000_000_000,
        minimum_quality=0.0,
        budget_atomic=50_000_000,
        max_bounty_atomic=2_500_000,
        created_at_ns=end_ns - 2_000_000_000,
    )
    quote = quote_reward(
        mission=mission,
        session_id=session_id,
        chunk_ids=tuple(chunk.chunk_id for chunk in chunks),
        coverage_score=1.0,
        quality_score=1.0,
        freshness_multiplier=2.0 - baseline_freshness.score,
        base_bounty_atomic=mission.max_bounty_atomic,
        created_at_ns=end_ns,
    )
    contributor_atomic, fee_atomic = split_protocol_fee(
        quote.amount_atomic, DEMO_FEE_BPS
    )
    world_after = replace(
        tile,
        tile_id=target_h3,
        version=42,
        parent_version=41,
        freshness_score=refreshed_freshness.score,
    )
    world_before = replace(
        tile,
        tile_id=target_h3,
        version=41,
        parent_version=40,
        produced_at_ns=baseline_observed_ns,
        observation_from_ns=baseline_observed_ns,
        observation_to_ns=baseline_observed_ns,
        freshness_score=baseline_freshness.score,
        latest_useful_observation_ns=baseline_observed_ns,
    )
    counts = Counter(event.topic for event in events)
    first_pose = next(
        (event for event in events if event.topic == "/qvet/gnss"),
        None,
    )
    radar_detection_count = sum(
        len(raw_points)
        for event in events
        if event.topic == "/qvet/radar"
        for frame in (event.payload.get("radar_frame"),)
        if isinstance(frame, dict)
        for raw_points in (frame.get("points"),)
        if isinstance(raw_points, list)
    )
    bundle: dict[str, JsonValue] = {
        "schema": "qvet.autonomy_demo_bundle/1",
        "schema_version": 1,
        "session_metadata": {
            "session_id": session_id,
            "mcap_sha256": hashlib.sha256(source_bytes).hexdigest(),
            "byte_size": len(source_bytes),
            "duration_s": (end_ns - start_ns) / 1_000_000_000,
            "observation_from_ns": start_ns,
            "observation_to_ns": end_ns,
            "total_messages": len(events),
            "radar_detections": radar_detection_count,
            "message_counts": dict(sorted(counts.items())),
            "observation_chunk_ids": [chunk.chunk_id for chunk in chunks],
            "source_dataset": config.payload.get("source_dataset"),
            "source_license": config.payload.get("source_license"),
            "source_attribution": config.payload.get("source_attribution"),
            "source_url": config.payload.get("source_url"),
            "pose_source": (
                first_pose.payload.get("source")
                if first_pose is not None
                else None
            ),
        },
        "trajectory": _trajectory(events, start_ns),
        "radar_frames": _radar_frames(events, start_ns),
        "world_before": world_before.to_dict(),
        "world_after": world_after.to_dict(),
        "behavior_events": [event.to_dict() for event in behavior.events],
        "target_h3_cell": {
            "index": target_h3,
            "resolution": DEMO_H3_RESOLUTION,
            "center_wgs84_deg": [DEMO_ORIGIN_LAT, DEMO_ORIGIN_LON],
            "boundary_wgs84_deg": [
                [latitude, longitude]
                for latitude, longitude in h3.cell_to_boundary(target_h3)
            ],
            "baseline_freshness": baseline_freshness.score,
            "refreshed_freshness": refreshed_freshness.score,
        },
        "mission_and_reward": {
            "mission": mission.to_dict(),
            "reward_quote": quote.to_dict(),
            "fee_bps": DEMO_FEE_BPS,
            "fee_breakdown": {
                "gross_reward_atomic": quote.amount_atomic,
                "contributor_payout_atomic": contributor_atomic,
                "treasury_fee_atomic": fee_atomic,
            },
        },
    }
    normalized = _normalize_numbers(bundle)
    if not isinstance(normalized, dict):
        raise TypeError("demo bundle must normalize to an object")
    payload_hash = hashlib.sha256(canonical_json(normalized).encode("utf-8")).hexdigest()
    normalized["bundle_payload_sha256"] = payload_hash
    return normalized


def write_demo_bundle(
    bundle: dict[str, JsonValue], output_path: str | Path
) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(canonical_json(bundle) + "\n", encoding="utf-8")
    return output


def _trajectory(
    events: tuple[SessionEvent, ...], start_ns: int
) -> list[JsonValue]:
    poses = tuple(
        MobilePoseV1.from_dict(event.payload)
        for event in events
        if event.topic == "/qvet/gnss"
    )
    if not poses:
        raise ValueError("demo bundle requires GNSS poses")
    origin = poses[0]
    if origin.lat_deg is None or origin.lon_deg is None or origin.alt_m is None:
        raise ValueError("demo bundle requires a complete origin pose")
    imu_by_time = {
        event.log_time_ns: event.payload
        for event in events
        if event.topic == "/qvet/imu"
    }
    result: list[JsonValue] = []
    for pose in poses:
        if (
            pose.utc_ns is None
            or pose.lat_deg is None
            or pose.lon_deg is None
            or pose.alt_m is None
            or pose.velocity_enu_mps is None
            or pose.orientation_enu_xyzw is None
        ):
            raise ValueError("demo trajectory requires complete poses")
        imu = imu_by_time.get(pose.utc_ns)
        acceleration = _number_array(imu, "acceleration_mps2") if imu else [0.0, 0.0, 0.0]
        angular = _number_array(imu, "angular_velocity_rps") if imu else [0.0, 0.0, 0.0]
        raw_position = wgs84_to_enu(
            pose.lat_deg,
            pose.lon_deg,
            pose.alt_m,
            origin.lat_deg,
            origin.lon_deg,
            origin.alt_m,
        )
        position = [round(axis, 6) or 0.0 for axis in raw_position]
        qx, qy, qz, qw = pose.orientation_enu_xyzw
        yaw = math.atan2(2.0 * (qw * qz + qx * qy), 1.0 - 2.0 * (qy * qy + qz * qz))
        speed = math.hypot(pose.velocity_enu_mps[0], pose.velocity_enu_mps[1])
        result.append(
            {
                "timestamp_ns": pose.utc_ns,
                "time_s": (pose.utc_ns - start_ns) / 1_000_000_000,
                "position_enu_m": list(position),
                "velocity_enu_mps": list(pose.velocity_enu_mps),
                "speed_mps": speed,
                "acceleration_mps2": acceleration[0],
                "yaw_rad": yaw,
                "yaw_rate_rps": angular[2],
            }
        )
    return result


def _radar_frames(
    events: tuple[SessionEvent, ...], start_ns: int
) -> list[JsonValue]:
    frames: list[JsonValue] = []
    for event in events:
        if event.topic != "/qvet/radar":
            continue
        frame = event.payload.get("radar_frame")
        if not isinstance(frame, dict):
            raise ValueError("radar_frame must be an object")
        raw_points = frame.get("points")
        if not isinstance(raw_points, list):
            raise ValueError("radar points must be an array")
        points: list[JsonValue] = []
        for raw_point in raw_points:
            if not isinstance(raw_point, dict):
                raise ValueError("radar point must be an object")
            x_m = _number(raw_point, "x_m")
            y_m = _number(raw_point, "y_m")
            z_m = _number(raw_point, "z_m")
            points.append(
                {
                    "range_m": math.sqrt(x_m * x_m + y_m * y_m + z_m * z_m),
                    "azimuth_rad": math.atan2(x_m, y_m),
                    "elevation_rad": math.atan2(z_m, math.hypot(x_m, y_m)),
                    "doppler_velocity_mps": _optional_number(
                        raw_point, "radial_velocity_mps"
                    ),
                    "snr_db": _optional_number(raw_point, "snr_db"),
                    "power_db": _optional_number(raw_point, "power_db"),
                    "position_radar_m": [x_m, y_m, z_m],
                }
            )
        frames.append(
            {
                "timestamp_ns": event.log_time_ns,
                "time_s": (event.log_time_ns - start_ns) / 1_000_000_000,
                "coordinate_frame": "radar_sensor",
                "frequency_band_ghz": "76-81",
                "detections": points,
            }
        )
    return frames


def _single_event(events: tuple[SessionEvent, ...], topic: str) -> SessionEvent:
    matches = tuple(event for event in events if event.topic == topic)
    if len(matches) != 1:
        raise ValueError(f"session must contain exactly one {topic} message")
    return matches[0]


def _required_string(payload: dict[str, JsonValue], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _number(payload: dict[str, JsonValue], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be numeric")
    return float(value)


def _optional_number(payload: dict[str, JsonValue], key: str) -> float | None:
    if payload.get(key) is None:
        return None
    return _number(payload, key)


def _number_array(payload: dict[str, JsonValue], key: str) -> list[float]:
    value = payload.get(key)
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{key} must contain three numeric values")
    return [float(item) for item in value]


def _normalize_numbers(value: JsonValue) -> JsonValue:
    if isinstance(value, float):
        if abs(value) < 1e-6:
            return 0.0
        return round(value, 9)
    if isinstance(value, list):
        return [_normalize_numbers(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize_numbers(item) for key, item in value.items()}
    return value
