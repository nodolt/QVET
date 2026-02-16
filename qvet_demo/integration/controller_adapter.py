"""Traffic-controller adapter over the NTCIP safety gateway."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_demo.integration.ntcip.gateway import GatewayState, NtcipControllerGateway


@dataclass(frozen=True, slots=True)
class SignalCommand:
    intersection_id: str
    concurrent_phases: tuple[int, int]
    approach_speed_mps: float | None = None


class ControllerAdapter:
    def __init__(self, gateway: NtcipControllerGateway) -> None:
        self._gateway = gateway

    def heartbeat(self, *, now: float | None = None) -> None:
        self._gateway.heartbeat(now=now)

    def apply_phase(self, command: SignalCommand, *, now: float | None = None) -> bool:
        return self._gateway.request_phase_pair(
            command.concurrent_phases,
            now=now,
            approach_speed_mps=command.approach_speed_mps,
        )

    def tick(self, *, now: float | None = None) -> GatewayState:
        return self._gateway.tick(now=now)

    def release(self, *, now: float | None = None) -> None:
        self._gateway.release_to_local_control(now=now)
