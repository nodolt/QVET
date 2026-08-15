"""Convert validated MCAP events into lineage-preserving upload chunks."""

from __future__ import annotations

import base64
import hashlib
from collections.abc import Iterable

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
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
    for chunk_index, offset in enumerate(
        range(0, len(ordered), max_events_per_chunk)
    ):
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
