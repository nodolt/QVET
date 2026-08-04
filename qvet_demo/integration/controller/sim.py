"""In-memory and SUMO implementations of the controller backend."""

from __future__ import annotations

from collections.abc import Callable

from qvet_demo.contracts.control_proposal import ControllerCommandV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1

from .base import ControllerBackend


class InMemoryControllerBackend(ControllerBackend):
    def __init__(self, *, initial_feedback: ControllerFeedbackV1) -> None:
        self._feedback = initial_feedback
        self.commands: list[ControllerCommandV1] = []
        self.control_released = False

    def read_feedback(self) -> ControllerFeedbackV1:
        return self._feedback

    def set_feedback(self, feedback: ControllerFeedbackV1) -> None:
        self._feedback = feedback

    def propose_stage(self, command: ControllerCommandV1) -> None:
        self.commands.append(command)
        self.control_released = command.action == "RELEASE_CONTROL"

    def release_control(self) -> None:
        self.control_released = True


class SumoControllerBackend(ControllerBackend):
    def __init__(
        self,
        *,
        read_feedback_fn: Callable[[], ControllerFeedbackV1],
        set_stage_fn: Callable[[str, int], None],
        release_fn: Callable[[], None],
    ) -> None:
        self._read_feedback = read_feedback_fn
        self._set_stage = set_stage_fn
        self._release = release_fn

    def read_feedback(self) -> ControllerFeedbackV1:
        return self._read_feedback()

    def propose_stage(self, command: ControllerCommandV1) -> None:
        if command.action == "RELEASE_CONTROL":
            self.release_control()
            return
        if command.target_stage_id is None:
            raise ValueError("SUMO command requires target stage")
        self._set_stage(command.target_stage_id, command.desired_hold_ms)

    def release_control(self) -> None:
        self._release()
