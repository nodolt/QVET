"""Physical TI TLV and CAN radar ingestion with bounded async buffering."""

from __future__ import annotations

import asyncio
import socket
import struct
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from math import radians
from typing import Protocol, Self

from qvet_demo.perception.radar.models import RadarFrame, RadarPoint
from qvet_demo.perception.radar.synthetic import (
    SyntheticRadarGenerator,
    SyntheticTarget,
    WeatherCondition,
)

TI_MAGIC_WORD = bytes((2, 1, 4, 3, 6, 5, 8, 7))
TI_HEADER = struct.Struct("<8s8I")
TI_TLV_HEADER = struct.Struct("<II")
TI_CARTESIAN_POINT = struct.Struct("<ffff")
TI_SIDE_INFO = struct.Struct("<hh")
TI_RCS_TLV_TYPE = 0x51564554
TI_MAX_PACKET_BYTES = 1_048_576
TI_MAX_POINTS = 4_096
CAN_KINEMATICS_PREFIX = 0x18FF5000
CAN_QUALITY_PREFIX = 0x18FF6000
CAN_FD_TARGET_PREFIX = 0x18FF7000
CAN_TARGET_MASK = 0xFFFFF000


class RadarPacketError(ValueError):
    """Raised when a physical radar packet fails structural validation."""


@dataclass(frozen=True, slots=True)
class TiMmWavePacket:
    frame_number: int
    firmware_version: str
    platform: int
    subframe_number: int
    reported_noise_floor_db: float | None
    frame: RadarFrame


class TiMmWavePacketDecoder:
    """Decode the TI mmWave demo header and point-cloud TLVs."""

    def decode(self, packet: bytes) -> TiMmWavePacket:
        if len(packet) < TI_HEADER.size:
            raise RadarPacketError("TI packet is shorter than its frame header")
        (
            magic,
            version,
            total_length,
            platform,
            frame_number,
            cpu_cycles,
            detected_objects,
            tlv_count,
            subframe_number,
        ) = TI_HEADER.unpack_from(packet)
        if magic != TI_MAGIC_WORD:
            raise RadarPacketError("TI packet magic word is invalid")
        if total_length != len(packet) or total_length > TI_MAX_PACKET_BYTES:
            raise RadarPacketError("TI packet length does not match its header")
        if detected_objects > TI_MAX_POINTS or tlv_count > 128:
            raise RadarPacketError("TI packet count exceeds configured safety limits")

        offset = TI_HEADER.size
        coordinates: tuple[tuple[float, float, float, float], ...] = ()
        side_info: tuple[tuple[float, float], ...] = ()
        rcs_values: tuple[float, ...] = ()
        for _ in range(tlv_count):
            if offset + TI_TLV_HEADER.size > len(packet):
                raise RadarPacketError("TI packet contains a truncated TLV header")
            tlv_type, payload_length = TI_TLV_HEADER.unpack_from(packet, offset)
            offset += TI_TLV_HEADER.size
            payload_end = offset + payload_length
            if payload_end > len(packet):
                raise RadarPacketError("TI packet contains a truncated TLV payload")
            payload = packet[offset:payload_end]
            offset = payload_end
            if tlv_type == 1:
                coordinates = self._decode_coordinates(payload)
            elif tlv_type == 7:
                side_info = self._decode_side_info(payload)
            elif tlv_type == TI_RCS_TLV_TYPE:
                rcs_values = self._decode_rcs(payload)
        if offset != len(packet):
            raise RadarPacketError("TI packet contains trailing bytes")
        if len(coordinates) != detected_objects:
            raise RadarPacketError("TI detected-object count does not match point TLV")
        if side_info and len(side_info) != len(coordinates):
            raise RadarPacketError("TI side-information count does not match point TLV")
        if rcs_values and len(rcs_values) != len(coordinates):
            raise RadarPacketError("TI RCS count does not match point TLV")

        points: list[RadarPoint] = []
        for index, (x, y, z, velocity) in enumerate(coordinates):
            snr_db = side_info[index][0] if side_info else 0.0
            rcs_dbsm = rcs_values[index] if rcs_values else 0.0
            points.append(
                RadarPoint.from_cartesian(
                    x,
                    y,
                    z,
                    velocity,
                    rcs_dbsm,
                    snr_db,
                )
            )
        version_parts = tuple((version >> shift) & 0xFF for shift in (24, 16, 8, 0))
        return TiMmWavePacket(
            frame_number=frame_number,
            firmware_version=".".join(str(part) for part in version_parts),
            platform=platform,
            subframe_number=subframe_number,
            reported_noise_floor_db=(
                sum(noise for _snr, noise in side_info) / len(side_info)
                if side_info
                else None
            ),
            frame=RadarFrame(timestamp_us=cpu_cycles, points=tuple(points)),
        )

    @staticmethod
    def _decode_coordinates(
        payload: bytes,
    ) -> tuple[tuple[float, float, float, float], ...]:
        if len(payload) % TI_CARTESIAN_POINT.size:
            raise RadarPacketError("TI Cartesian point TLV length is invalid")
        return tuple(
            TI_CARTESIAN_POINT.unpack_from(payload, offset)
            for offset in range(0, len(payload), TI_CARTESIAN_POINT.size)
        )

    @staticmethod
    def _decode_side_info(payload: bytes) -> tuple[tuple[float, float], ...]:
        if len(payload) % TI_SIDE_INFO.size:
            raise RadarPacketError("TI side-information TLV length is invalid")
        return tuple(
            (snr * 0.1, noise * 0.1)
            for snr, noise in (
                TI_SIDE_INFO.unpack_from(payload, offset)
                for offset in range(0, len(payload), TI_SIDE_INFO.size)
            )
        )

    @staticmethod
    def _decode_rcs(payload: bytes) -> tuple[float, ...]:
        if len(payload) % 4:
            raise RadarPacketError("TI RCS TLV length is invalid")
        return tuple(value[0] for value in struct.iter_unpack("<f", payload))


@dataclass(frozen=True, slots=True)
class CanRadarFrame:
    arbitration_id: int
    data: bytes
    timestamp_us: int
    is_fd: bool

    def __post_init__(self) -> None:
        maximum = 64 if self.is_fd else 8
        if not 0 <= self.arbitration_id <= 0x1FFFFFFF:
            raise ValueError("CAN arbitration ID must fit CAN 2.0B")
        if len(self.data) > maximum:
            raise ValueError(f"CAN payload exceeds {maximum} bytes")
        if self.timestamp_us < 0:
            raise ValueError("CAN timestamp must be non-negative")


@dataclass(frozen=True, slots=True)
class CanRadarTarget:
    target_id: int
    range_m: float
    azimuth_deg: float
    elevation_deg: float
    radial_velocity_mps: float
    snr_db: float
    rcs_dbsm: float
    timestamp_us: int

    def to_radar_point(self) -> RadarPoint:
        return RadarPoint(
            range_m=self.range_m,
            azimuth_rad=radians(self.azimuth_deg),
            elevation_rad=radians(self.elevation_deg),
            radial_velocity_mps=self.radial_velocity_mps,
            rcs_dbsm=self.rcs_dbsm,
            snr_db=self.snr_db,
        )


@dataclass(frozen=True, slots=True)
class _CanKinematics:
    range_m: float
    azimuth_deg: float
    radial_velocity_mps: float
    timestamp_us: int


@dataclass(frozen=True, slots=True)
class _CanQuality:
    elevation_deg: float
    snr_db: float
    rcs_dbsm: float
    timestamp_us: int


class CanRadarDecoder:
    """Decode the QVET target profile carried over CAN 2.0B or CAN FD."""

    def __init__(self) -> None:
        self._kinematics: dict[int, _CanKinematics] = {}
        self._quality: dict[int, _CanQuality] = {}

    def decode(self, frame: CanRadarFrame) -> tuple[CanRadarTarget, ...]:
        family = frame.arbitration_id & CAN_TARGET_MASK
        if family == CAN_FD_TARGET_PREFIX:
            if not frame.is_fd or len(frame.data) != 14:
                raise RadarPacketError("CAN FD target frame must contain 14 bytes")
            target_id, range_cm, azimuth, elevation, velocity, snr, rcs = struct.unpack(
                "<HHhhhhh", frame.data
            )
            self._validate_target_id(frame, target_id)
            return (
                CanRadarTarget(
                    target_id,
                    range_cm * 0.01,
                    azimuth * 0.01,
                    elevation * 0.01,
                    velocity * 0.01,
                    snr * 0.1,
                    rcs * 0.1,
                    frame.timestamp_us,
                ),
            )
        if family not in (CAN_KINEMATICS_PREFIX, CAN_QUALITY_PREFIX):
            return ()
        if frame.is_fd or len(frame.data) != 8:
            raise RadarPacketError("classical CAN target fragments must contain 8 bytes")
        target_id, first, second, third = struct.unpack("<HHhh", frame.data)
        self._validate_target_id(frame, target_id)
        if family == CAN_KINEMATICS_PREFIX:
            self._kinematics[target_id] = _CanKinematics(
                first * 0.01,
                second * 0.01,
                third * 0.01,
                frame.timestamp_us,
            )
        else:
            self._quality[target_id] = _CanQuality(
                first * 0.01,
                second * 0.1,
                third * 0.1,
                frame.timestamp_us,
            )
        kinematics = self._kinematics.get(target_id)
        quality = self._quality.get(target_id)
        if kinematics is None or quality is None:
            return ()
        self._kinematics.pop(target_id, None)
        self._quality.pop(target_id, None)
        return (
            CanRadarTarget(
                target_id,
                kinematics.range_m,
                kinematics.azimuth_deg,
                quality.elevation_deg,
                kinematics.radial_velocity_mps,
                quality.snr_db,
                quality.rcs_dbsm,
                max(kinematics.timestamp_us, quality.timestamp_us),
            ),
        )

    @staticmethod
    def _validate_target_id(frame: CanRadarFrame, target_id: int) -> None:
        encoded_id = frame.arbitration_id & 0xFFF
        if target_id != encoded_id:
            raise RadarPacketError("CAN target ID does not match arbitration ID")


@dataclass(frozen=True, slots=True)
class RadarIngestStats:
    decoded_packets: int
    malformed_packets: int
    sensor_packet_drops: int
    buffer_overwrites: int


class RadarIngestDriver:
    """Sustain packet ingestion without allowing unbounded memory growth."""

    def __init__(self, *, buffer_capacity: int = 256) -> None:
        if buffer_capacity <= 0:
            raise ValueError("radar ring-buffer capacity must be positive")
        self._frames: deque[TiMmWavePacket] = deque(maxlen=buffer_capacity)
        self._decoder = TiMmWavePacketDecoder()
        self._decoded_packets = 0
        self._malformed_packets = 0
        self._sensor_packet_drops = 0
        self._buffer_overwrites = 0
        self._last_frame_number: int | None = None

    @property
    def frames(self) -> tuple[TiMmWavePacket, ...]:
        return tuple(self._frames)

    @property
    def stats(self) -> RadarIngestStats:
        return RadarIngestStats(
            self._decoded_packets,
            self._malformed_packets,
            self._sensor_packet_drops,
            self._buffer_overwrites,
        )

    async def ingest_ti_packets(self, packets: AsyncIterator[bytes]) -> None:
        async for payload in packets:
            try:
                decoded = self._decoder.decode(payload)
            except RadarPacketError:
                self._malformed_packets += 1
                continue
            if (
                self._last_frame_number is not None
                and decoded.frame_number > self._last_frame_number + 1
            ):
                self._sensor_packet_drops += (
                    decoded.frame_number - self._last_frame_number - 1
                )
            self._last_frame_number = decoded.frame_number
            if len(self._frames) == self._frames.maxlen:
                self._buffer_overwrites += 1
            self._frames.append(decoded)
            self._decoded_packets += 1


class SyntheticRadarFrameSource:
    """Generate a seeded adverse-weather radar fallback at up to 100 Hz."""

    def __init__(self, *, seed: int, rate_hz: int = 100, realtime: bool = True) -> None:
        if not 1 <= rate_hz <= 100:
            raise ValueError("synthetic radar rate must be within [1, 100] Hz")
        self.seed = seed
        self.rate_hz = rate_hz
        self.realtime = realtime
        self._generator = SyntheticRadarGenerator(seed=seed)

    async def frames(self, *, limit: int | None = None) -> AsyncIterator[RadarFrame]:
        if limit is not None and limit < 0:
            raise ValueError("synthetic radar frame limit must be non-negative")
        interval = 1.0 / self.rate_hz
        sequence = 0
        while limit is None or sequence < limit:
            timestamp_us = round(sequence * interval * 1_000_000)
            targets = tuple(
                SyntheticTarget(
                    target_id=f"FALLBACK-{index + 1:02d}",
                    x=((sequence * (0.06 + index * 0.002) + index * 11.0) % 120.0)
                    - 60.0,
                    y=(-5.25, -1.75, 1.75, 5.25)[index % 4],
                    vx=6.0 + (index % 4),
                    vy=0.0,
                    rcs_dbsm=7.0 + index,
                    points_per_target=10,
                )
                for index in range(7)
            )
            yield self._generator.frame(
                targets,
                timestamp_us=timestamp_us,
                weather=WeatherCondition.HEAVY_RAIN,
            )
            sequence += 1
            if self.realtime:
                await asyncio.sleep(interval)
            else:
                await asyncio.sleep(0)


class AsyncByteReader(Protocol):
    async def read(self, size: int) -> bytes: ...


class TiSerialPacketSource:
    """Frame TI UART bytes supplied by an async serial transport adapter."""

    def __init__(self, reader: AsyncByteReader) -> None:
        self._reader = reader
        self._buffer = bytearray()

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> bytes:
        while True:
            start = self._buffer.find(TI_MAGIC_WORD)
            if start > 0:
                del self._buffer[:start]
            if len(self._buffer) >= TI_HEADER.size:
                total_length = struct.unpack_from("<I", self._buffer, 12)[0]
                if not TI_HEADER.size <= total_length <= TI_MAX_PACKET_BYTES:
                    del self._buffer[0]
                    continue
                if len(self._buffer) >= total_length:
                    packet = bytes(self._buffer[:total_length])
                    del self._buffer[:total_length]
                    return packet
            chunk = await self._reader.read(4096)
            if not chunk:
                raise StopAsyncIteration
            self._buffer.extend(chunk)


class _TiUdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, queue: asyncio.Queue[bytes]) -> None:
        self.queue = queue

    def datagram_received(self, data: bytes, address: tuple[str, int]) -> None:
        del address
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait(bytes(data))


class TiUdpPacketSource:
    """Receive one TI mmWave TLV packet per Ethernet UDP datagram."""

    def __init__(self, *, host: str, port: int, queue_capacity: int = 256) -> None:
        if not 0 <= port <= 65_535 or queue_capacity <= 0:
            raise ValueError("UDP source configuration is invalid")
        self.host = host
        self.port = port
        self._queue: asyncio.Queue[bytes] = asyncio.Queue(queue_capacity)
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _TiUdpProtocol(self._queue), local_addr=(self.host, self.port)
        )
        self._transport = transport

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> bytes:
        return await self._queue.get()

    def close(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None


class SocketCanRadarSource:
    """Read Classical CAN and CAN FD target frames from a Linux SocketCAN link."""

    def __init__(self, interface: str) -> None:
        if not interface:
            raise ValueError("SocketCAN interface is required")
        self.interface = interface
        self._socket: socket.socket | None = None

    async def start(self) -> None:
        if not hasattr(socket, "AF_CAN"):
            raise RuntimeError("SocketCAN is available only on supported Linux systems")
        can_socket = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
        if hasattr(socket, "CAN_RAW_FD_FRAMES"):
            can_socket.setsockopt(
                socket.SOL_CAN_RAW,
                socket.CAN_RAW_FD_FRAMES,
                1,
            )
        can_socket.bind((self.interface,))
        can_socket.setblocking(False)
        self._socket = can_socket

    async def frames(self) -> AsyncIterator[CanRadarFrame]:
        if self._socket is None:
            raise RuntimeError("SocketCAN source has not been started")
        loop = asyncio.get_running_loop()
        while True:
            raw = await loop.sock_recv(self._socket, 72)
            timestamp_us = int(loop.time() * 1_000_000)
            if len(raw) == 16:
                arbitration_id, length, payload = struct.unpack("=IB3x8s", raw)
                yield CanRadarFrame(
                    arbitration_id & 0x1FFFFFFF,
                    payload[:length],
                    timestamp_us,
                    False,
                )
            elif len(raw) == 72:
                arbitration_id, length, _flags, _res0, _res1, payload = struct.unpack(
                    "=IBBBB64s", raw
                )
                yield CanRadarFrame(
                    arbitration_id & 0x1FFFFFFF,
                    payload[:length],
                    timestamp_us,
                    True,
                )

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None
