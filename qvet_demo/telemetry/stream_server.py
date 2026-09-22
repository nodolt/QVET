"""Privacy-safe WebSocket gateway for the QVET operator digital twin."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from qvet_demo.perception.radar.models import RadarFrame

_WEBSOCKET_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


@dataclass(frozen=True, slots=True)
class StreamRadarTarget:
    target_id: str
    x: float
    y: float
    z: float
    velocity_mps: float

    def artifact(self) -> dict[str, str | float]:
        return {
            "targetId": self.target_id,
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "z": round(self.z, 4),
            "velocityMps": round(self.velocity_mps, 4),
        }


@dataclass(frozen=True, slots=True)
class DigitalTwinSnapshot:
    schema: str
    sequence: int
    timestamp_us: int
    scenario: str
    source: str
    active_signal_phase: int
    corridor_pressure: float
    targets: tuple[StreamRadarTarget, ...]

    def artifact(self) -> dict[str, object]:
        return {
            "schema": self.schema,
            "sequence": self.sequence,
            "timestampUs": self.timestamp_us,
            "scenario": self.scenario,
            "source": self.source,
            "activeSignalPhase": self.active_signal_phase,
            "corridorPressure": round(self.corridor_pressure, 6),
            "targets": [target.artifact() for target in self.targets],
        }

    def to_json(self) -> str:
        return json.dumps(self.artifact(), sort_keys=True, separators=(",", ":"))


def deterministic_snapshot(
    *, scenario: str, sequence: int, seed: int
) -> DigitalTwinSnapshot:
    if not scenario or sequence < 0:
        raise ValueError("stream scenario and sequence must be valid")
    targets: list[StreamRadarTarget] = []
    for index in range(12):
        lane = index % 4
        progression = ((sequence * (0.55 + lane * 0.08) + index * 7.25 + seed) % 72) - 36
        lateral = (-5.4, -1.8, 1.8, 5.4)[lane]
        if lane % 2:
            x, y = progression, lateral
        else:
            x, y = lateral, progression
        velocity = 5.5 + ((index * 13 + seed) % 70) / 10.0
        targets.append(
            StreamRadarTarget(
                target_id=f"SIM-{index + 1:02d}",
                x=x,
                y=y,
                z=0.8 + (index % 3) * 0.15,
                velocity_mps=velocity,
            )
        )
    pressure = 0.45 + 0.18 * math.sin((sequence + seed) / 18.0)
    return DigitalTwinSnapshot(
        schema="qvet.digital-twin.v1",
        sequence=sequence,
        timestamp_us=sequence * 100_000,
        scenario=scenario,
        source="simulated",
        active_signal_phase=(2, 6, 4, 8)[(sequence // 80) % 4],
        corridor_pressure=max(0.0, min(1.0, pressure)),
        targets=tuple(targets),
    )


class RadarTelemetryState:
    """Hold only transformed radar targets for the next digital-twin snapshot."""

    def __init__(self) -> None:
        self._frame: RadarFrame | None = None
        self._active_phase = 2
        self._corridor_pressure = 0.0
        self._source = "physical-radar"

    def update(
        self,
        frame: RadarFrame,
        *,
        active_phase: int,
        corridor_pressure: float,
        source: str = "physical-radar",
    ) -> None:
        if active_phase <= 0 or not 0.0 <= corridor_pressure <= 1.0:
            raise ValueError("digital-twin signal state is invalid")
        if source not in {"physical-radar", "simulated"}:
            raise ValueError("digital-twin radar source is invalid")
        self._frame = frame
        self._active_phase = active_phase
        self._corridor_pressure = corridor_pressure
        self._source = source

    def snapshot(self, *, scenario: str, sequence: int) -> DigitalTwinSnapshot | None:
        if self._frame is None:
            return None
        targets = tuple(
            StreamRadarTarget(
                target_id=f"RADAR-{index + 1:03d}",
                x=point.cartesian[0],
                y=point.cartesian[1],
                z=point.cartesian[2],
                velocity_mps=point.radial_velocity_mps,
            )
            for index, point in enumerate(self._frame.points)
        )
        return DigitalTwinSnapshot(
            schema="qvet.digital-twin.v1",
            sequence=sequence,
            timestamp_us=self._frame.timestamp_us,
            scenario=scenario,
            source=self._source,
            active_signal_phase=self._active_phase,
            corridor_pressure=self._corridor_pressure,
            targets=targets,
        )


def _encode_websocket_text(payload: str) -> bytes:
    encoded = payload.encode("utf-8")
    length = len(encoded)
    if length < 126:
        header = bytes((0x81, length))
    elif length <= 65_535:
        header = bytes((0x81, 126)) + length.to_bytes(2, "big")
    else:
        header = bytes((0x81, 127)) + length.to_bytes(8, "big")
    return header + encoded


class DigitalTwinStreamServer:
    """Broadcast digital-twin snapshots at a fixed and bounded cadence."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        scenario: str,
        seed: int,
        rate_hz: int = 10,
        radar_state: RadarTelemetryState | None = None,
        snapshot_factory: Callable[[str, int, int], DigitalTwinSnapshot]
        | None = None,
    ) -> None:
        if not host or not 0 <= port <= 65_535:
            raise ValueError("stream address is invalid")
        if not 1 <= rate_hz <= 100:
            raise ValueError("stream rate must be within [1, 100] Hz")
        self.host = host
        self.port = port
        self.scenario = scenario
        self.seed = seed
        self.rate_hz = rate_hz
        self.radar_state = radar_state
        self._snapshot_factory = snapshot_factory
        self._server: asyncio.Server | None = None
        self._producer: asyncio.Task[None] | None = None
        self._clients: set[asyncio.StreamWriter] = set()
        self._sequence = 0

    async def start(self) -> int:
        if self._server is not None:
            raise RuntimeError("digital-twin stream server is already running")
        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
            limit=65_536,
        )
        sockets = self._server.sockets
        if not sockets:
            raise RuntimeError("stream server did not bind a socket")
        self._producer = asyncio.create_task(self._broadcast_loop())
        return int(sockets[0].getsockname()[1])

    async def serve_forever(self) -> None:
        if self._server is None:
            await self.start()
        if self._server is None:
            raise RuntimeError("stream server failed to start")
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._producer is not None:
            self._producer.cancel()
            try:
                await self._producer
            except asyncio.CancelledError:
                pass
            self._producer = None
        for writer in tuple(self._clients):
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass
        self._clients.clear()
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def __aenter__(self) -> Self:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        del exc_type, exc_value, traceback
        await self.stop()

    def _next_snapshot(self) -> DigitalTwinSnapshot:
        if self.radar_state is not None:
            physical = self.radar_state.snapshot(
                scenario=self.scenario,
                sequence=self._sequence,
            )
            if physical is not None:
                return physical
        if self._snapshot_factory is not None:
            return self._snapshot_factory(self.scenario, self._sequence, self.seed)
        return deterministic_snapshot(
            scenario=self.scenario,
            sequence=self._sequence,
            seed=self.seed,
        )

    async def _broadcast_loop(self) -> None:
        interval = 1.0 / self.rate_hz
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        while True:
            snapshot = self._next_snapshot()
            self._sequence += 1
            frame = _encode_websocket_text(snapshot.to_json())
            disconnected: list[asyncio.StreamWriter] = []
            for writer in tuple(self._clients):
                try:
                    writer.write(frame)
                    await writer.drain()
                except (ConnectionError, OSError):
                    disconnected.append(writer)
            for writer in disconnected:
                self._clients.discard(writer)
                writer.close()
            deadline += interval
            await asyncio.sleep(max(0.0, deadline - loop.time()))

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            request = await asyncio.wait_for(
                reader.readuntil(b"\r\n\r\n"), timeout=2.0
            )
            headers = self._parse_upgrade_request(request)
            key = headers.get("sec-websocket-key")
            if key is None:
                raise ValueError("WebSocket key is missing")
            accept = base64.b64encode(
                hashlib.sha1((key + _WEBSOCKET_GUID).encode("ascii")).digest()
            ).decode("ascii")
            writer.write(
                (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                ).encode("ascii")
            )
            await writer.drain()
            self._clients.add(writer)
            await reader.read()
        except (asyncio.IncompleteReadError, TimeoutError, ValueError):
            if not writer.is_closing():
                writer.write(b"HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n")
                try:
                    await writer.drain()
                except ConnectionError:
                    pass
        finally:
            self._clients.discard(writer)
            writer.close()
            try:
                await writer.wait_closed()
            except ConnectionError:
                pass

    @staticmethod
    def _parse_upgrade_request(request: bytes) -> dict[str, str]:
        try:
            decoded = request.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("WebSocket request must be ASCII") from exc
        lines = decoded.split("\r\n")
        if not lines or not lines[0].startswith("GET "):
            raise ValueError("WebSocket upgrade requires GET")
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if not line:
                continue
            name, separator, value = line.partition(":")
            if not separator:
                raise ValueError("WebSocket header is malformed")
            headers[name.strip().lower()] = value.strip()
        if headers.get("upgrade", "").lower() != "websocket":
            raise ValueError("WebSocket Upgrade header is missing")
        if "upgrade" not in headers.get("connection", "").lower():
            raise ValueError("WebSocket Connection header is missing")
        if headers.get("sec-websocket-version") != "13":
            raise ValueError("WebSocket version 13 is required")
        return headers
