"""Typed OCIT stage adapter boundary for market-specific transport bindings."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from qvet_demo.contracts.control_proposal import ControllerCommandV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1

from .base import ControllerBackend


class OcitBackend(ControllerBackend):
    def __init__(
        self,
        *,
        read_feedback_fn: Callable[[], ControllerFeedbackV1],
        request_stage_fn: Callable[[int, int], None],
        release_fn: Callable[[], None],
        stage_program_map: Mapping[str, int],
    ) -> None:
        self._read_feedback = read_feedback_fn
        self._request_stage = request_stage_fn
        self._release = release_fn
        self._stage_program_map = dict(stage_program_map)

    def read_feedback(self) -> ControllerFeedbackV1:
        return self._read_feedback()

    def propose_stage(self, command: ControllerCommandV1) -> None:
        if command.action == "RELEASE_CONTROL":
            self.release_control()
            return
        if command.target_stage_id is None:
            raise ValueError("OCIT command requires target stage")
        try:
            stage_program = self._stage_program_map[command.target_stage_id]
        except KeyError as exc:
            raise KeyError(f"unmapped OCIT stage: {command.target_stage_id}") from exc
        self._request_stage(stage_program, command.desired_hold_ms)

    def release_control(self) -> None:
        self._release()
