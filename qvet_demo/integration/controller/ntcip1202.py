"""NTCIP 1202 translation at the universal controller boundary."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from time import monotonic_ns, time_ns

from qvet_demo.contracts.control_proposal import ControllerCommandV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.integration.ntcip.objects import NtcipObject, phase_group_mask
from qvet_demo.integration.ntcip.transport import NtcipTransport

from .base import ControllerBackend


def _phases_from_mask(mask: int) -> tuple[int, ...]:
    return tuple(phase for phase in range(1, 9) if mask & (1 << (phase - 1)))


class Ntcip1202Backend(ControllerBackend):
    def __init__(
        self,
        transport: NtcipTransport,
        *,
        stage_phase_map: Mapping[str, tuple[int, ...]],
        controller_id: str = "NTCIP-CTRL-001",
        monotonic_clock: Callable[[], int] = monotonic_ns,
        utc_clock: Callable[[], int] = time_ns,
    ) -> None:
        if not stage_phase_map:
            raise ValueError("stage_phase_map must not be empty")
        self._transport = transport
        self._stage_phase_map = dict(stage_phase_map)
        self._controller_id = controller_id
        self._monotonic_clock = monotonic_clock
        self._utc_clock = utc_clock
        self._last_stage_started_ns = monotonic_clock()
        for stage_id, phases in self._stage_phase_map.items():
            if not stage_id or not phases:
                raise ValueError("NTCIP stage mapping requires stage IDs and phases")
            phase_group_mask(phases)

    def read_feedback(self) -> ControllerFeedbackV1:
        now = self._monotonic_clock()
        green_phases = _phases_from_mask(
            self._transport.get_integer(NtcipObject.PHASE_STATUS_GREEN.oid_for_group(1))
        )
        yellow_phases = _phases_from_mask(
            self._transport.get_integer(NtcipObject.PHASE_STATUS_YELLOW.oid_for_group(1))
        )
        red_phases = _phases_from_mask(
            self._transport.get_integer(NtcipObject.PHASE_STATUS_RED.oid_for_group(1))
        )
        active_stage = next(
            (
                stage_id
                for stage_id, phases in self._stage_phase_map.items()
                if tuple(sorted(phases)) == tuple(sorted(green_phases))
            ),
            "UNKNOWN",
        )
        return ControllerFeedbackV1(
            controller_id=self._controller_id,
            ts_monotonic_ns=now,
            ts_utc_ns=self._utc_clock(),
            age_ms=0,
            confidence=1.0 if active_stage != "UNKNOWN" else 0.0,
            valid=active_stage != "UNKNOWN",
            active_stage_id=active_stage,
            stage_elapsed_ms=max(now - self._last_stage_started_ns, 0) // 1_000_000,
            green_movements=tuple(f"NTCIP_PHASE_{phase}" for phase in green_phases),
            yellow_movements=tuple(f"NTCIP_PHASE_{phase}" for phase in yellow_phases),
            red_movements=tuple(f"NTCIP_PHASE_{phase}" for phase in red_phases),
        )

    def propose_stage(self, command: ControllerCommandV1) -> None:
        if command.action == "RELEASE_CONTROL":
            self.release_control()
            return
        if command.target_stage_id is None:
            raise ValueError("NTCIP command requires target stage")
        try:
            phases = self._stage_phase_map[command.target_stage_id]
        except KeyError as exc:
            raise KeyError(f"unmapped NTCIP stage: {command.target_stage_id}") from exc
        mask = phase_group_mask(phases)
        self._transport.set_integer(
            NtcipObject.PHASE_CONTROL_VEHICLE_CALL.oid_for_group(1), mask
        )
        self._transport.set_integer(NtcipObject.PHASE_CONTROL_HOLD.oid_for_group(1), mask)
        self._last_stage_started_ns = command.ts_monotonic_ns

    def release_control(self) -> None:
        for control in (
            NtcipObject.PHASE_CONTROL_OMIT,
            NtcipObject.PHASE_CONTROL_HOLD,
            NtcipObject.PHASE_CONTROL_FORCE_OFF,
            NtcipObject.PHASE_CONTROL_VEHICLE_CALL,
            NtcipObject.PHASE_CONTROL_PED_CALL,
        ):
            self._transport.set_integer(control.oid_for_group(1), 0)
