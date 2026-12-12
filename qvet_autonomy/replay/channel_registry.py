"""Canonical MCAP channel and embedded JSON Schema registry."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts._base import JsonValue

SCHEMA_ROOT = Path(__file__).resolve().parents[2] / "schemas" / "autonomy"


def normalize_json_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return [normalize_json_value(item) for item in value]
    if isinstance(value, dict):
        normalized: dict[str, JsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("JSON object keys must be strings")
            normalized[key] = normalize_json_value(item)
        return normalized
    raise TypeError(f"unsupported JSON value: {type(value).__name__}")


@cache
def load_schema_document(filename: str) -> dict[str, JsonValue]:
    raw: object = json.loads((SCHEMA_ROOT / filename).read_text(encoding="utf-8"))
    normalized = normalize_json_value(raw)
    if not isinstance(normalized, dict):
        raise TypeError(f"schema {filename} must contain a JSON object")
    Draft202012Validator.check_schema(normalized)
    return normalized


@dataclass(frozen=True, slots=True)
class ChannelDefinition:
    topic: str
    schema_name: str
    schema_filename: str

    @property
    def schema_document(self) -> dict[str, JsonValue]:
        return load_schema_document(self.schema_filename)

    @property
    def schema_data(self) -> bytes:
        return json.dumps(
            self.schema_document,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")


CHANNEL_DEFINITIONS = (
    ChannelDefinition(
        "/qvet/radar",
        "qvet.mobile_observation/1 / RadarFrameSI",
        "qvet.radar_observation.v1.json",
    ),
    ChannelDefinition("/qvet/gnss", "qvet.mobile_pose/1", "qvet.mobile_pose.v1.json"),
    ChannelDefinition("/qvet/imu", "qvet.imu_sample/1", "qvet.imu_sample.v1.json"),
    ChannelDefinition(
        "/qvet/device_health",
        "qvet.device_health/1",
        "qvet.device_health.v1.json",
    ),
    ChannelDefinition(
        "/qvet/device_config",
        "qvet.device_config/1",
        "qvet.device_config.v1.json",
    ),
)

CHANNEL_BY_TOPIC = {definition.topic: definition for definition in CHANNEL_DEFINITIONS}
LIDAR_CHANNEL = ChannelDefinition(
    "/qvet/lidar", "qvet.lidar_frame/1", "qvet.lidar_frame.v1.json"
)
CHANNEL_BY_TOPIC[LIDAR_CHANNEL.topic] = LIDAR_CHANNEL
