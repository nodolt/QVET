"""Country-neutral controller backend contract."""

from __future__ import annotations

from abc import ABC, abstractmethod

from qvet_demo.contracts.control_proposal import ControllerCommandV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1


class ControllerBackend(ABC):
    @abstractmethod
    def read_feedback(self) -> ControllerFeedbackV1:
        """Read observed cabinet state, never inferred requested state."""

    @abstractmethod
    def propose_stage(self, command: ControllerCommandV1) -> None:
        """Apply a command already validated by the deterministic safety layer."""

    @abstractmethod
    def release_control(self) -> None:
        """Release all remote calls and return authority to cabinet logic."""
