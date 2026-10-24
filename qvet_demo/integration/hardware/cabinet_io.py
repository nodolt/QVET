"""Fail-safe detector-rack GPIO and simulated NEMA TS2 BIU integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from random import Random
from typing import Protocol

_FRAME_FLAG = 0x7E
_FRAME_ESCAPE = 0x7D
_ESCAPE_XOR = 0x20
_DETECTOR_CALL_FUNCTION = 0x21
_ALLOWED_PHASE_PAIRS = frozenset({(1, 5), (2, 6), (3, 7), (4, 8)})


class HardwareConflictError(ValueError):
    """Raised before a conflicting request can reach cabinet outputs."""


def _crc16_ccitt(payload: bytes) -> int:
    crc = 0xFFFF
    for byte in payload:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else crc << 1
    return crc ^ 0xFFFF


def _escape(payload: bytes) -> bytes:
    encoded = bytearray()
    for byte in payload:
        if byte in (_FRAME_FLAG, _FRAME_ESCAPE):
            encoded.extend((_FRAME_ESCAPE, byte ^ _ESCAPE_XOR))
        else:
            encoded.append(byte)
    return bytes(encoded)


def _unescape(payload: bytes) -> bytes:
    decoded = bytearray()
    escaped = False
    for byte in payload:
        if escaped:
            decoded.append(byte ^ _ESCAPE_XOR)
            escaped = False
        elif byte == _FRAME_ESCAPE:
            escaped = True
        else:
            decoded.append(byte)
    if escaped:
        raise ValueError("SDLC frame ends with an incomplete escape sequence")
    return bytes(decoded)


@dataclass(frozen=True, slots=True)
class SdlcBiuFrame:
    """Logical TS2 BIU detector-call frame with SDLC framing and CRC."""

    biu_address: int
    detector_call_mask: int
    control: int = 0x13
    function: int = _DETECTOR_CALL_FUNCTION

    def __post_init__(self) -> None:
        if not 1 <= self.biu_address <= 16:
            raise ValueError("BIU address must be within [1, 16]")
        if not 0 <= self.detector_call_mask <= 0xFF:
            raise ValueError("detector call mask must fit in one phase group")
        if not 0 <= self.control <= 0xFF or not 0 <= self.function <= 0xFF:
            raise ValueError("SDLC control and function fields must fit in one byte")

    def encode(self) -> bytes:
        payload = bytes(
            (self.biu_address, self.control, self.function, self.detector_call_mask)
        )
        crc = _crc16_ccitt(payload).to_bytes(2, "little")
        return bytes((_FRAME_FLAG,)) + _escape(payload + crc) + bytes((_FRAME_FLAG,))

    @classmethod
    def decode(cls, encoded: bytes) -> SdlcBiuFrame:
        if len(encoded) < 8 or encoded[0] != _FRAME_FLAG or encoded[-1] != _FRAME_FLAG:
            raise ValueError("invalid SDLC frame boundary")
        frame = _unescape(encoded[1:-1])
        if len(frame) != 6:
            raise ValueError("unexpected BIU frame length")
        payload, received_crc = frame[:-2], int.from_bytes(frame[-2:], "little")
        if _crc16_ccitt(payload) != received_crc:
            raise ValueError("SDLC frame CRC mismatch")
        address, control, function, mask = payload
        return cls(address, mask, control, function)


class CabinetBackend(Protocol):
    @property
    def closed_gpio_channels(self) -> tuple[int, ...]: ...

    def set_contact(self, channel: int, closed: bool) -> None: ...

    def write_sdlc(self, frame: bytes) -> None: ...


class FieldCabinetBackend:
    """Bind approved GPIO and serial drivers to the cabinet safety adapter."""

    def __init__(
        self,
        *,
        contact_writer: Callable[[int, bool], None],
        sdlc_writer: Callable[[bytes], None],
    ) -> None:
        self._contact_writer = contact_writer
        self._sdlc_writer = sdlc_writer
        self._closed_gpio_channels: set[int] = set()

    @property
    def closed_gpio_channels(self) -> tuple[int, ...]:
        return tuple(sorted(self._closed_gpio_channels))

    def set_contact(self, channel: int, closed: bool) -> None:
        if not 1 <= channel <= 64:
            raise ValueError("GPIO detector channel must be within [1, 64]")
        self._contact_writer(channel, closed)
        if closed:
            self._closed_gpio_channels.add(channel)
        else:
            self._closed_gpio_channels.discard(channel)

    def write_sdlc(self, frame: bytes) -> None:
        SdlcBiuFrame.decode(frame)
        self._sdlc_writer(frame)


class InMemoryCabinetBackend:
    """Deterministic cabinet loopback used by tests and HIL simulation."""

    def __init__(self) -> None:
        self._closed_gpio_channels: set[int] = set()
        self.sdlc_frames: list[bytes] = []

    @property
    def closed_gpio_channels(self) -> tuple[int, ...]:
        return tuple(sorted(self._closed_gpio_channels))

    def set_contact(self, channel: int, closed: bool) -> None:
        if not 1 <= channel <= 64:
            raise ValueError("GPIO detector channel must be within [1, 64]")
        if closed:
            self._closed_gpio_channels.add(channel)
        else:
            self._closed_gpio_channels.discard(channel)

    def write_sdlc(self, frame: bytes) -> None:
        SdlcBiuFrame.decode(frame)
        self.sdlc_frames.append(frame)


@dataclass(frozen=True, slots=True)
class CabinetOutputReceipt:
    active_phases: tuple[int, int]
    detector_call_mask: int
    applied_at_ms: int


@dataclass(frozen=True, slots=True)
class WatchdogRecovery:
    heartbeat_at_ms: int
    recovered_at_ms: int
    recovery_latency_ms: int


class CabinetIoAdapter:
    """Maps safe phase extensions to relay contacts and BIU detector calls."""

    def __init__(
        self,
        backend: CabinetBackend,
        *,
        watchdog_timeout_ms: int = 500,
        biu_address: int = 1,
    ) -> None:
        if watchdog_timeout_ms <= 0:
            raise ValueError("watchdog timeout must be positive")
        self.backend = backend
        self.watchdog_timeout_ms = watchdog_timeout_ms
        self.biu_address = biu_address
        self.active_phases: tuple[int, int] | None = None
        self.last_heartbeat_ms: int | None = None
        self.local_fallback_active = True
        self.interlock_preventions = 0
        self.mmu_conflict_trips = 0

    @staticmethod
    def _validate_pair(phases: tuple[int, int]) -> tuple[int, int]:
        ordered = tuple(sorted(phases))
        if ordered not in _ALLOWED_PHASE_PAIRS:
            raise HardwareConflictError(
                f"MMU interlock rejected conflicting phase outputs: {phases}"
            )
        return ordered

    @staticmethod
    def _phase_mask(phases: tuple[int, ...]) -> int:
        return sum(1 << (phase - 1) for phase in phases)

    def heartbeat(self, *, now_ms: int) -> None:
        if now_ms < 0:
            raise ValueError("heartbeat time must be non-negative")
        if self.last_heartbeat_ms is not None:
            elapsed = now_ms - self.last_heartbeat_ms
            if elapsed < 0:
                raise ValueError("heartbeat time must not move backward")
            if not self.local_fallback_active and elapsed >= self.watchdog_timeout_ms:
                self.release_to_local_control()
        self.last_heartbeat_ms = now_ms

    def apply_phase_extension(
        self, phases: tuple[int, int], *, now_ms: int
    ) -> CabinetOutputReceipt:
        if now_ms < 0:
            raise ValueError("output time must be non-negative")
        if self.last_heartbeat_ms is None:
            self.last_heartbeat_ms = now_ms
        else:
            elapsed = now_ms - self.last_heartbeat_ms
            if elapsed < 0:
                raise ValueError("output time must not precede the heartbeat")
            if elapsed >= self.watchdog_timeout_ms:
                self.release_to_local_control()
                raise RuntimeError("cabinet watchdog heartbeat is stale")
        try:
            pair = self._validate_pair(phases)
        except HardwareConflictError:
            self.interlock_preventions += 1
            raise
        mask = self._phase_mask(pair)
        self._write_outputs(pair, mask)
        self.active_phases = pair
        self.local_fallback_active = False
        return CabinetOutputReceipt(pair, mask, now_ms)

    def tick(self, *, now_ms: int) -> WatchdogRecovery | None:
        if self.last_heartbeat_ms is None or self.local_fallback_active:
            return None
        elapsed = now_ms - self.last_heartbeat_ms
        if elapsed < 0:
            raise ValueError("watchdog time must not precede the heartbeat")
        if elapsed < self.watchdog_timeout_ms:
            return None
        self.release_to_local_control()
        return WatchdogRecovery(self.last_heartbeat_ms, now_ms, elapsed)

    def release_to_local_control(self) -> None:
        self._write_outputs((), 0)
        self.active_phases = None
        self.local_fallback_active = True

    def _write_outputs(self, phases: tuple[int, ...], mask: int) -> None:
        desired = set(phases)
        for channel in range(1, 9):
            self.backend.set_contact(channel, channel in desired)
        self.backend.write_sdlc(SdlcBiuFrame(self.biu_address, mask).encode())
        asserted = self.backend.closed_gpio_channels
        if asserted and tuple(asserted) not in _ALLOWED_PHASE_PAIRS:
            self.mmu_conflict_trips += 1
            for channel in range(1, 9):
                self.backend.set_contact(channel, False)
            raise HardwareConflictError("MMU loopback detected conflicting outputs")


@dataclass(frozen=True, slots=True)
class HilReport:
    simulated_hours: int
    control_cycles: int
    sensor_noise_events: int
    packet_drop_events: int
    interlock_preventions: int
    mmu_conflict_trips: int
    watchdog_faults_injected: int
    watchdog_recoveries: int
    maximum_watchdog_recovery_ms: int


def run_hil_simulation(
    *, hours: int, seed: int, fail_safe_check: bool
) -> HilReport:
    """Run an accelerated, minute-resolution cabinet loopback soak test."""
    if hours <= 0:
        raise ValueError("HIL duration must be positive")
    random = Random(seed)
    backend = InMemoryCabinetBackend()
    adapter = CabinetIoAdapter(backend)
    allowed = tuple(sorted(_ALLOWED_PHASE_PAIRS))
    sensor_noise_events = 0
    packet_drop_events = 0
    injected = 0
    recovered = 0
    maximum_recovery_ms = 0
    cycles = hours * 60

    for cycle in range(cycles):
        now_ms = cycle * 60_000
        if random.random() < 0.08:
            sensor_noise_events += 1
        adapter.heartbeat(now_ms=now_ms)
        adapter.apply_phase_extension(allowed[random.randrange(len(allowed))], now_ms=now_ms)

        packet_dropped = fail_safe_check and cycle > 0 and cycle % 181 == 0
        if packet_dropped:
            packet_drop_events += 1
            injected += 1
            event = adapter.tick(now_ms=now_ms + adapter.watchdog_timeout_ms)
            if event is not None:
                recovered += 1
                maximum_recovery_ms = max(
                    maximum_recovery_ms, event.recovery_latency_ms
                )
        else:
            adapter.tick(now_ms=now_ms + 100)

        if cycle % 257 == 0:
            try:
                adapter.apply_phase_extension((1, 6), now_ms=now_ms + 200)
            except HardwareConflictError:
                pass

    return HilReport(
        simulated_hours=hours,
        control_cycles=cycles,
        sensor_noise_events=sensor_noise_events,
        packet_drop_events=packet_drop_events,
        interlock_preventions=adapter.interlock_preventions,
        mmu_conflict_trips=adapter.mmu_conflict_trips,
        watchdog_faults_injected=injected,
        watchdog_recoveries=recovered,
        maximum_watchdog_recovery_ms=maximum_recovery_ms,
    )
