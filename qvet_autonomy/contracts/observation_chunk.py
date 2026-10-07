"""Bounded, checksummed mobile upload chunk contract."""

from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import require_confidence, require_identifier, require_non_negative


@dataclass(frozen=True, slots=True, kw_only=True)
class ObservationChunkV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.observation_chunk/1"
    session_id: str
    chunk_id: str
    sequence_start: int
    sequence_end: int
    capture_start_ns: int
    capture_end_ns: int
    sensor_config_hash: str
    firmware_version: str
    codec: str
    checksum_sha256: str
    payload_base64: str
    uncompressed_size_bytes: int
    compressed_size_bytes: int
    confidence: float

    def __post_init__(self) -> None:
        for value, name in (
            (self.session_id, "session_id"),
            (self.chunk_id, "chunk_id"),
            (self.sensor_config_hash, "sensor_config_hash"),
            (self.firmware_version, "firmware_version"),
            (self.codec, "codec"),
        ):
            require_identifier(value, name)
        for value, name in (
            (self.sequence_start, "sequence_start"),
            (self.sequence_end, "sequence_end"),
            (self.capture_start_ns, "capture_start_ns"),
            (self.capture_end_ns, "capture_end_ns"),
            (self.uncompressed_size_bytes, "uncompressed_size_bytes"),
            (self.compressed_size_bytes, "compressed_size_bytes"),
        ):
            require_non_negative(value, name)
        if (
            self.sequence_end < self.sequence_start
            or self.capture_end_ns < self.capture_start_ns
        ):
            raise ValueError("chunk sequence and time ranges must be ordered")
        if len(self.checksum_sha256) != 64:
            raise ValueError("checksum_sha256 must be a 32-byte hexadecimal digest")
        try:
            bytes.fromhex(self.checksum_sha256)
            base64.b64decode(self.payload_base64, validate=True)
        except ValueError as exc:
            raise ValueError("chunk checksum and payload must be valid encodings") from exc
        require_confidence(self.confidence)

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> ObservationChunkV1:
        cls.check_header(payload)
        return cls(
            session_id=str(payload["session_id"]),
            chunk_id=str(payload["chunk_id"]),
            sequence_start=int(payload["sequence_start"]),
            sequence_end=int(payload["sequence_end"]),
            capture_start_ns=int(payload["capture_start_ns"]),
            capture_end_ns=int(payload["capture_end_ns"]),
            sensor_config_hash=str(payload["sensor_config_hash"]),
            firmware_version=str(payload["firmware_version"]),
            codec=str(payload["codec"]),
            checksum_sha256=str(payload["checksum_sha256"]),
            payload_base64=str(payload["payload_base64"]),
            uncompressed_size_bytes=int(payload["uncompressed_size_bytes"]),
            compressed_size_bytes=int(payload["compressed_size_bytes"]),
            confidence=float(payload["confidence"]),
        )
