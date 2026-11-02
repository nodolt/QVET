"""Convert validated MCAP events into lineage-preserving upload chunks."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Iterable
from functools import cache

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.replay.channel_registry import CHANNEL_BY_TOPIC, normalize_json_value
from qvet_autonomy.replay.session_reader import SessionEvent


def events_to_observation_chunks(
    events: Iterable[SessionEvent],
    *,
    session_id: str,
    sensor_config_hash: str,
    firmware_version: str,
    max_events_per_chunk: int = 256,
) -> tuple[ObservationChunkV1, ...]:
    if max_events_per_chunk <= 0:
        raise ValueError("max_events_per_chunk must be positive")
    ordered = tuple(events)
    _validate_event_order(ordered)
    chunks: list[ObservationChunkV1] = []
    for chunk_index, offset in enumerate(range(0, len(ordered), max_events_per_chunk)):
        batch = ordered[offset : offset + max_events_per_chunk]
        payload: dict[str, JsonValue] = {
            "schema": "qvet.observation_chunk_payload/1",
            "schema_version": 1,
            "session_id": session_id,
            "events": [_event_payload(event) for event in batch],
        }
        encoded = canonical_json(payload).encode("utf-8")
        chunks.append(
            ObservationChunkV1(
                session_id=session_id,
                chunk_id=f"{session_id}:chunk:{chunk_index:06d}",
                sequence_start=batch[0].sequence,
                sequence_end=batch[-1].sequence,
                capture_start_ns=batch[0].log_time_ns,
                capture_end_ns=batch[-1].log_time_ns,
                sensor_config_hash=sensor_config_hash,
                firmware_version=firmware_version,
                codec="qvet.canonical-json/1",
                checksum_sha256=hashlib.sha256(encoded).hexdigest(),
                payload_base64=base64.b64encode(encoded).decode("ascii"),
                uncompressed_size_bytes=len(encoded),
                compressed_size_bytes=len(encoded),
                confidence=1.0,
            )
        )
    return tuple(chunks)


def _validate_event_order(events: tuple[SessionEvent, ...]) -> None:
    previous_time_ns = -1
    previous_sequence = -1
    for event in events:
        if event.log_time_ns < previous_time_ns:
            raise ValueError("MCAP events must be timestamp ordered before ingestion")
        if event.sequence <= previous_sequence:
            raise ValueError("MCAP event sequences must be strictly increasing")
        previous_time_ns = event.log_time_ns
        previous_sequence = event.sequence


def _event_payload(event: SessionEvent) -> dict[str, JsonValue]:
    return {
        "topic": event.topic,
        "schema_name": event.schema_name,
        "log_time_ns": event.log_time_ns,
        "publish_time_ns": event.publish_time_ns,
        "sequence": event.sequence,
        "payload": event.payload,
    }


@cache
def _event_validator(topic: str) -> Draft202012Validator:
    return Draft202012Validator(CHANNEL_BY_TOPIC[topic].schema_document)


def decode_observation_chunk(
    chunk: ObservationChunkV1, *, max_events: int
) -> tuple[SessionEvent, ...]:
    """Verify one uploaded chunk and reconstruct its canonical replay events."""
    if chunk.codec != "qvet.canonical-json/1":
        raise ValueError("unsupported observation chunk codec")
    encoded = base64.b64decode(chunk.payload_base64, validate=True)
    if (
        len(encoded) != chunk.compressed_size_bytes
        or len(encoded) != chunk.uncompressed_size_bytes
        or hashlib.sha256(encoded).hexdigest() != chunk.checksum_sha256
    ):
        raise ValueError("observation chunk failed payload integrity verification")
    document = normalize_json_value(json.loads(encoded))
    if (
        not isinstance(document, dict)
        or document.keys() != {"schema", "schema_version", "session_id", "events"}
        or document["schema"] != "qvet.observation_chunk_payload/1"
        or type(document["schema_version"]) is not int
        or document["schema_version"] != 1
        or document["session_id"] != chunk.session_id
    ):
        raise ValueError("invalid observation chunk envelope")
    records = document["events"]
    if (
        not isinstance(records, list)
        or not 1 <= len(records) <= max_events
        or len(records) != chunk.sequence_end - chunk.sequence_start + 1
        or encoded != canonical_json(document).encode("utf-8")
    ):
        raise ValueError("invalid observation chunk event range or encoding")
    events: list[SessionEvent] = []
    for sequence, record in enumerate(records, chunk.sequence_start):
        if not isinstance(record, dict) or record.keys() != {
            "topic",
            "schema_name",
            "log_time_ns",
            "publish_time_ns",
            "sequence",
            "payload",
        }:
            raise ValueError("invalid observation event envelope")
        topic = record["topic"]
        schema = record["schema_name"]
        logged = record["log_time_ns"]
        published = record["publish_time_ns"]
        payload = record["payload"]
        if (
            not isinstance(topic, str)
            or topic not in CHANNEL_BY_TOPIC
            or not isinstance(schema, str)
            or schema != CHANNEL_BY_TOPIC[topic].schema_name
            or type(logged) is not int
            or type(published) is not int
            or not 0 <= logged < 2**63
            or not 0 <= published < 2**63
            or type(record["sequence"]) is not int
            or record["sequence"] != sequence
            or not isinstance(payload, dict)
            or not _event_validator(topic).is_valid(payload)
        ):
            raise ValueError("invalid or unsupported observation event")
        lineage = payload.get("observation") if topic == "/qvet/radar" else payload
        if (
            not isinstance(lineage, dict)
            or lineage.get("session_id") != chunk.session_id
        ):
            raise ValueError("observation event is from a different session")
        events.append(
            SessionEvent(
                topic,
                schema,
                logged,
                published,
                sequence,
                payload,
                canonical_json(payload).encode("utf-8"),
            )
        )
    result = tuple(events)
    _validate_event_order(result)
    if (
        result[0].log_time_ns != chunk.capture_start_ns
        or result[-1].log_time_ns != chunk.capture_end_ns
    ):
        raise ValueError("observation event timestamps do not match the chunk range")
    return result
