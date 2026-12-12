"""Deterministic schema-aware MCAP session writer."""

from __future__ import annotations

from pathlib import Path
from types import TracebackType
from typing import Self

from jsonschema import Draft202012Validator
from mcap.writer import CompressionType, Writer

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1

from .channel_registry import CHANNEL_DEFINITIONS, LIDAR_CHANNEL, ChannelDefinition
from .records import (
    DeviceConfigV1,
    DeviceHealthV1,
    ImuSampleV1,
    RadarObservationRecord,
)

MCAP_PROFILE = "qvet.autonomy/1"
MCAP_LIBRARY = "qvet-autonomy/0.2.0"


class SessionWriter:
    """Write one timestamp-ordered QVET sensor session."""

    def __init__(self, output_path: str | Path) -> None:
        self.path = Path(output_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._stream = self.path.open("wb")
        self._writer = Writer(
            self._stream,
            compression=CompressionType.ZSTD,
            enable_crcs=True,
            enable_data_crcs=True,
        )
        self._writer.start(profile=MCAP_PROFILE, library=MCAP_LIBRARY)
        self._channel_ids: dict[str, int] = {}
        for definition in CHANNEL_DEFINITIONS:
            self._register_channel(definition)
        self._last_log_time_ns = -1
        self._next_sequence = 0
        self._closed = False

    def _register_channel(self, definition: ChannelDefinition) -> None:
        schema_id = self._writer.register_schema(
            name=definition.schema_name,
            encoding="jsonschema",
            data=definition.schema_data,
        )
        self._channel_ids[definition.topic] = self._writer.register_channel(
            topic=definition.topic,
            message_encoding="json",
            schema_id=schema_id,
            metadata={
                "qvet.schema": definition.schema_name,
                "qvet.schema_encoding": "jsonschema",
            },
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self.close()
        else:
            self._stream.close()
            self._closed = True

    def close(self) -> None:
        if self._closed:
            return
        self._writer.finish()
        self._stream.close()
        self._closed = True

    def write_radar(self, record: RadarObservationRecord, *, log_time_ns: int) -> int:
        return self._write("/qvet/radar", record.to_dict(), log_time_ns)

    def write_pose(self, pose: MobilePoseV1, *, log_time_ns: int) -> int:
        return self._write("/qvet/gnss", pose.to_dict(), log_time_ns)

    def write_lidar(self, frame: dict[str, JsonValue]) -> int:
        if self._closed:
            raise RuntimeError("MCAP session writer is closed")
        timestamp = frame.get("utc_ns")
        if type(timestamp) is not int or not Draft202012Validator(
            LIDAR_CHANNEL.schema_document
        ).is_valid(frame):
            raise ValueError("invalid LiDAR frame")
        if LIDAR_CHANNEL.topic not in self._channel_ids:
            self._register_channel(LIDAR_CHANNEL)
        return self._write(LIDAR_CHANNEL.topic, frame, timestamp)

    def write_imu(self, sample: ImuSampleV1, *, log_time_ns: int) -> int:
        return self._write("/qvet/imu", sample.to_dict(), log_time_ns)

    def write_health(self, health: DeviceHealthV1, *, log_time_ns: int) -> int:
        return self._write("/qvet/device_health", health.to_dict(), log_time_ns)

    def write_config(self, config: DeviceConfigV1, *, log_time_ns: int) -> int:
        return self._write("/qvet/device_config", config.to_dict(), log_time_ns)

    def _write(
        self, topic: str, payload: dict[str, JsonValue], log_time_ns: int
    ) -> int:
        if self._closed:
            raise RuntimeError("MCAP session writer is closed")
        if log_time_ns < self._last_log_time_ns:
            raise ValueError("MCAP message timestamps must not regress")
        sequence = self._next_sequence
        self._writer.add_message(
            channel_id=self._channel_ids[topic],
            log_time=log_time_ns,
            publish_time=log_time_ns,
            sequence=sequence,
            data=canonical_json(payload).encode("utf-8"),
        )
        self._last_log_time_ns = log_time_ns
        self._next_sequence += 1
        return sequence
