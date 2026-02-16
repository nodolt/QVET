"""NTCIP 1202 v03B phase status and control object identifiers."""

from __future__ import annotations

from enum import Enum


class NtcipObject(str, Enum):
    PHASE_STATUS_RED = "1.3.6.1.4.1.1206.4.2.1.1.4.1.2"
    PHASE_STATUS_YELLOW = "1.3.6.1.4.1.1206.4.2.1.1.4.1.3"
    PHASE_STATUS_GREEN = "1.3.6.1.4.1.1206.4.2.1.1.4.1.4"
    PHASE_STATUS_DONT_WALK = "1.3.6.1.4.1.1206.4.2.1.1.4.1.5"
    PHASE_STATUS_PED_CLEAR = "1.3.6.1.4.1.1206.4.2.1.1.4.1.6"
    PHASE_STATUS_WALK = "1.3.6.1.4.1.1206.4.2.1.1.4.1.7"
    PHASE_CONTROL_OMIT = "1.3.6.1.4.1.1206.4.2.1.1.5.1.2"
    PHASE_CONTROL_PED_OMIT = "1.3.6.1.4.1.1206.4.2.1.1.5.1.3"
    PHASE_CONTROL_HOLD = "1.3.6.1.4.1.1206.4.2.1.1.5.1.4"
    PHASE_CONTROL_FORCE_OFF = "1.3.6.1.4.1.1206.4.2.1.1.5.1.5"
    PHASE_CONTROL_VEHICLE_CALL = "1.3.6.1.4.1.1206.4.2.1.1.5.1.6"
    PHASE_CONTROL_PED_CALL = "1.3.6.1.4.1.1206.4.2.1.1.5.1.7"

    def oid_for_group(self, group: int) -> str:
        if not 1 <= group <= 255:
            raise ValueError("phase group must be within [1, 255]")
        return f"{self.value}.{group}"


def phase_group_mask(phases: tuple[int, ...], *, group: int = 1) -> int:
    if not 1 <= group <= 255:
        raise ValueError("group must be within [1, 255]")
    first_phase = (group - 1) * 8 + 1
    last_phase = group * 8
    mask = 0
    for phase in phases:
        if not first_phase <= phase <= last_phase:
            raise ValueError(f"phase {phase} is not in group {group}")
        mask |= 1 << (phase - first_phase)
    return mask
