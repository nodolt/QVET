"""Controller safety state machine and NTCIP phase-command gateway."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from time import monotonic

from qvet_demo.integration.ntcip.objects import NtcipObject, phase_group_mask
from qvet_demo.integration.ntcip.transport import NtcipTransport


class Interval(str, Enum):
    GREEN = "green"
    YELLOW = "yellow"
    ALL_RED = "all_red"


class ControllerMode(str, Enum):
    REMOTE_COORDINATION = "remote_coordination"
    LOCAL_FALLBACK = "local_fallback"


@dataclass(frozen=True, slots=True)
class SafetyTiming:
    minimum_green_seconds: float = 7.0
    yellow_seconds: float = 4.0
    all_red_seconds: float = 2.0
    minimum_yellow_seconds: float = 3.5
    maximum_yellow_seconds: float = 4.5
    watchdog_seconds: float = 0.5

    def yellow_for_speed(self, approach_speed_mps: float | None) -> float:
        if approach_speed_mps is None:
            return self.yellow_seconds
        normalized = min(max((approach_speed_mps - 13.4) / 13.4, 0.0), 1.0)
        return self.minimum_yellow_seconds + normalized * (
            self.maximum_yellow_seconds - self.minimum_yellow_seconds
        )


@dataclass(frozen=True, slots=True)
class GatewayState:
    active_phases: tuple[int, int]
    pending_phases: tuple[int, int] | None
    interval: Interval
    interval_started_at: float
    mode: ControllerMode
    pedestrian_clearance_until: float


_ALLOWED_CONCURRENT_PAIRS = {(1, 5), (2, 6), (3, 7), (4, 8)}
_DEFAULT_SAFETY_TIMING = SafetyTiming()


class NtcipControllerGateway:
    def __init__(
        self,
        transport: NtcipTransport,
        *,
        timing: SafetyTiming = _DEFAULT_SAFETY_TIMING,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self._transport = transport
        self._timing = timing
        self._clock = clock
        self._state = GatewayState(
            active_phases=(2, 6),
            pending_phases=None,
            interval=Interval.GREEN,
            interval_started_at=0.0,
            mode=ControllerMode.LOCAL_FALLBACK,
            pedestrian_clearance_until=0.0,
        )
        self._last_heartbeat: float | None = None
        self._yellow_duration = timing.yellow_seconds

    @property
    def state(self) -> GatewayState:
        return self._state

    @staticmethod
    def _validate_pair(phases: tuple[int, int]) -> tuple[int, int]:
        ordered = tuple(sorted(phases))
        if ordered not in _ALLOWED_CONCURRENT_PAIRS:
            raise ValueError(f"conflicting or invalid dual-ring phase pair: {phases}")
        return ordered

    def start(self, phases: tuple[int, int], *, now: float | None = None) -> None:
        timestamp = self._clock() if now is None else now
        if timestamp < 0.0:
            raise ValueError("controller timestamp must be non-negative")
        pair = self._validate_pair(phases)
        self._state = GatewayState(
            active_phases=pair,
            pending_phases=None,
            interval=Interval.GREEN,
            interval_started_at=timestamp,
            mode=ControllerMode.REMOTE_COORDINATION,
            pedestrian_clearance_until=timestamp,
        )
        self._last_heartbeat = timestamp
        self._write_control(NtcipObject.PHASE_CONTROL_HOLD, pair)

    def heartbeat(self, *, now: float | None = None) -> None:
        timestamp = self._clock() if now is None else now
        if timestamp < 0.0:
            raise ValueError("heartbeat timestamp must be non-negative")
        if self._last_heartbeat is not None:
            elapsed = timestamp - self._last_heartbeat
            if elapsed < 0.0:
                raise ValueError("heartbeat timestamp must not move backward")
            if (
                self._state.mode == ControllerMode.REMOTE_COORDINATION
                and elapsed >= self._timing.watchdog_seconds
            ):
                self.release_to_local_control(now=timestamp)
        self._last_heartbeat = timestamp

    def preserve_pedestrian_clearance(self, *, until: float) -> None:
        self._state = GatewayState(
            active_phases=self._state.active_phases,
            pending_phases=self._state.pending_phases,
            interval=self._state.interval,
            interval_started_at=self._state.interval_started_at,
            mode=self._state.mode,
            pedestrian_clearance_until=max(
                self._state.pedestrian_clearance_until, until
            ),
        )

    def request_phase_pair(
        self,
        phases: tuple[int, int],
        *,
        now: float | None = None,
        approach_speed_mps: float | None = None,
    ) -> bool:
        timestamp = self._clock() if now is None else now
        pair = self._validate_pair(phases)
        if self._state.mode != ControllerMode.REMOTE_COORDINATION:
            return False
        if self._heartbeat_is_stale(timestamp):
            self.release_to_local_control(now=timestamp)
            return False
        if self._state.interval != Interval.GREEN or pair == self._state.active_phases:
            return False
        green_elapsed = timestamp - self._state.interval_started_at
        if green_elapsed < self._timing.minimum_green_seconds:
            return False
        if timestamp < self._state.pedestrian_clearance_until:
            return False

        self._yellow_duration = self._timing.yellow_for_speed(approach_speed_mps)
        self._write_control(
            NtcipObject.PHASE_CONTROL_FORCE_OFF, self._state.active_phases
        )
        self._state = GatewayState(
            active_phases=self._state.active_phases,
            pending_phases=pair,
            interval=Interval.YELLOW,
            interval_started_at=timestamp,
            mode=self._state.mode,
            pedestrian_clearance_until=self._state.pedestrian_clearance_until,
        )
        return True

    def tick(self, *, now: float | None = None) -> GatewayState:
        timestamp = self._clock() if now is None else now
        if (
            self._state.mode == ControllerMode.REMOTE_COORDINATION
            and self._heartbeat_is_stale(timestamp)
        ):
            self.release_to_local_control(now=timestamp)
            return self._state

        elapsed = timestamp - self._state.interval_started_at
        if self._state.interval == Interval.YELLOW and elapsed >= self._yellow_duration:
            self._write_control(NtcipObject.PHASE_CONTROL_FORCE_OFF, ())
            self._state = GatewayState(
                active_phases=self._state.active_phases,
                pending_phases=self._state.pending_phases,
                interval=Interval.ALL_RED,
                interval_started_at=timestamp,
                mode=self._state.mode,
                pedestrian_clearance_until=self._state.pedestrian_clearance_until,
            )
        elif (
            self._state.interval == Interval.ALL_RED
            and elapsed >= self._timing.all_red_seconds
        ):
            if self._state.pending_phases is None:
                raise RuntimeError("all-red interval has no pending phase pair")
            pending = self._state.pending_phases
            self._write_control(NtcipObject.PHASE_CONTROL_VEHICLE_CALL, pending)
            self._write_control(NtcipObject.PHASE_CONTROL_HOLD, pending)
            self._state = GatewayState(
                active_phases=pending,
                pending_phases=None,
                interval=Interval.GREEN,
                interval_started_at=timestamp,
                mode=self._state.mode,
                pedestrian_clearance_until=timestamp,
            )
        return self._state

    def _heartbeat_is_stale(self, timestamp: float) -> bool:
        if self._last_heartbeat is None:
            return True
        elapsed = timestamp - self._last_heartbeat
        return elapsed < 0.0 or elapsed >= self._timing.watchdog_seconds

    def release_to_local_control(self, *, now: float | None = None) -> None:
        timestamp = self._clock() if now is None else now
        for control in (
            NtcipObject.PHASE_CONTROL_OMIT,
            NtcipObject.PHASE_CONTROL_HOLD,
            NtcipObject.PHASE_CONTROL_FORCE_OFF,
            NtcipObject.PHASE_CONTROL_VEHICLE_CALL,
            NtcipObject.PHASE_CONTROL_PED_CALL,
        ):
            self._transport.set_integer(control.oid_for_group(1), 0)
        self._state = GatewayState(
            active_phases=self._state.active_phases,
            pending_phases=None,
            interval=self._state.interval,
            interval_started_at=timestamp,
            mode=ControllerMode.LOCAL_FALLBACK,
            pedestrian_clearance_until=self._state.pedestrian_clearance_until,
        )

    def _write_control(self, control: NtcipObject, phases: tuple[int, ...]) -> None:
        self._transport.set_integer(control.oid_for_group(1), phase_group_mask(phases))
