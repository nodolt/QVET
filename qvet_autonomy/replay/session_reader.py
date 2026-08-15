"""Validated timestamp-ordered replay of QVET Autonomy MCAP sessions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from io import BufferedReader, FileIO
from pathlib import Path
from typing import Iterator

from jsonschema import Draft202012Validator
from mcap.reader import make_reader

from qvet_autonomy.contracts._base import JsonValue, canonical_json

from .channel_registry import CHANNEL_BY_TOPIC, normalize_json_value
from .session_writer import MCAP_PROFILE


class SessionReadError(ValueError):
    """Raised when a QVET MCAP session fails integrity or schema validation."""


class _SequentialBufferedReader(BufferedReader):
    def seekable(self) -> bool:
        return False


@dataclass(frozen=True, slots=True)
class SessionEvent:
    topic: str
    schema_name: str
    log_time_ns: int
    publish_time_ns: int
    sequence: int
    payload: dict[str, JsonValue]
    encoded_data: bytes


@dataclass(frozen=True, slots=True)
class SessionSummary:
    duration_s: float
    total_frames: int
    radar_detections: int
    pose_samples: int
    health_samples: int
    byte_size: int

    def to_dict(self) -> dict[str, int | float]:
        return {
            "duration_s": self.duration_s,
            "total_frames": self.total_frames,
            "radar_detections": self.radar_detections,
            "pose_samples": self.pose_samples,
            "health_samples": self.health_samples,
            "byte_size": self.byte_size,
        }


class SessionReader:
    def __init__(self, input_path: str | Path) -> None:
        self.path = Path(input_path)

    def iter_events(self) -> Iterator[SessionEvent]:
        if not self.path.is_file():
            raise SessionReadError(f"MCAP session does not exist: {self.path}")
        try:
            yield from self._iter_validated_events()
        except SessionReadError:
            raise
        except Exception as exc:
            raise SessionReadError(
                f"MCAP session is corrupt or could not be decoded: {exc}"
            ) from exc

    def _iter_validated_events(self) -> Iterator[SessionEvent]:
        last_log_time_ns = -1
        last_sequence = -1
        validated_schema_ids: set[int] = set()
        validators = {
            topic: Draft202012Validator(definition.schema_document)
            for topic, definition in CHANNEL_BY_TOPIC.items()
        }
        with self.path.open("rb") as header_stream:
            header = make_reader(header_stream, validate_crcs=True).get_header()
        if header.profile != MCAP_PROFILE:
            raise SessionReadError(
                f"schema mismatch: expected MCAP profile {MCAP_PROFILE}"
            )
        with _SequentialBufferedReader(FileIO(self.path, "r")) as stream:
            reader = make_reader(stream, validate_crcs=True)
            for schema, channel, message in reader.iter_messages(
                log_time_order=False
            ):
                definition = CHANNEL_BY_TOPIC.get(channel.topic)
                if definition is None:
                    raise SessionReadError(
                        f"schema mismatch: unsupported QVET topic {channel.topic}"
                    )
                if schema is None or schema.name != definition.schema_name:
                    actual = "missing" if schema is None else schema.name
                    raise SessionReadError(
                        "schema mismatch for "
                        f"{channel.topic}: expected {definition.schema_name}, got {actual}"
                    )
                if channel.message_encoding != "json" or schema.encoding != "jsonschema":
                    raise SessionReadError(
                        f"schema mismatch: {channel.topic} must use JSON and JSON Schema"
                    )
                if schema.id not in validated_schema_ids:
                    embedded_raw: object = json.loads(schema.data.decode("utf-8"))
                    embedded = normalize_json_value(embedded_raw)
                    if embedded != definition.schema_document:
                        raise SessionReadError(
                            f"schema mismatch: embedded definition for {channel.topic} differs"
                        )
                    validated_schema_ids.add(schema.id)
                if message.log_time < last_log_time_ns:
                    raise SessionReadError(
                        "timestamp monotonicity violation in MCAP message stream"
                    )
                if message.sequence <= last_sequence:
                    raise SessionReadError(
                        "sequence monotonicity violation in MCAP message stream"
                    )
                payload_raw: object = json.loads(message.data.decode("utf-8"))
                payload = normalize_json_value(payload_raw)
                if not isinstance(payload, dict):
                    raise SessionReadError(
                        f"schema mismatch: {channel.topic} payload must be an object"
                    )
                errors = sorted(
                    validators[channel.topic].iter_errors(payload),
                    key=lambda error: tuple(str(part) for part in error.path),
                )
                if errors:
                    location = ".".join(str(part) for part in errors[0].path)
                    raise SessionReadError(
                        f"schema mismatch for {channel.topic} at {location or '<root>'}: "
                        f"{errors[0].message}"
                    )
                canonical_data = canonical_json(payload).encode("utf-8")
                if message.data != canonical_data:
                    raise SessionReadError(
                        f"decode error: {channel.topic} payload is not canonical JSON"
                    )
                event = SessionEvent(
                    topic=channel.topic,
                    schema_name=schema.name,
                    log_time_ns=message.log_time,
                    publish_time_ns=message.publish_time,
                    sequence=message.sequence,
                    payload=payload,
                    encoded_data=message.data,
                )
                last_log_time_ns = message.log_time
                last_sequence = message.sequence
                yield event

    def summary(self) -> SessionSummary:
        total_frames = 0
        radar_detections = 0
        pose_samples = 0
        health_samples = 0
        first_time_ns: int | None = None
        last_time_ns: int | None = None
        for event in self.iter_events():
            total_frames += 1
            if first_time_ns is None:
                first_time_ns = event.log_time_ns
            last_time_ns = event.log_time_ns
            if event.topic == "/qvet/radar":
                radar_detections += _radar_detection_count(event.payload)
            elif event.topic == "/qvet/gnss":
                pose_samples += 1
            elif event.topic == "/qvet/device_health":
                health_samples += 1
        duration_s = 0.0
        if first_time_ns is not None and last_time_ns is not None:
            duration_s = (last_time_ns - first_time_ns) / 1_000_000_000.0
        return SessionSummary(
            duration_s=duration_s,
            total_frames=total_frames,
            radar_detections=radar_detections,
            pose_samples=pose_samples,
            health_samples=health_samples,
            byte_size=self.path.stat().st_size,
        )


def _radar_detection_count(payload: dict[str, JsonValue]) -> int:
    radar_frame = payload.get("radar_frame")
    if not isinstance(radar_frame, dict):
        raise SessionReadError("schema mismatch: radar_frame must be an object")
    points = radar_frame.get("points")
    if not isinstance(points, list):
        raise SessionReadError("schema mismatch: radar points must be an array")
    return len(points)
