"""Deterministic customer campaign and mapping mission management."""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts._base import deterministic_id
from qvet_autonomy.contracts._validation import (
    require_identifier,
    require_positive_atomic,
)
from qvet_autonomy.replay.channel_registry import (
    load_schema_document,
    normalize_json_value,
)

MISSION_SCHEMA_FILENAME = "qvet.mission.v1.json"
USDC_DECIMALS = 6
USDC_ATOMIC_UNITS = 10**USDC_DECIMALS


def generate_mapping_mission(
    *,
    campaign_id: str,
    target_cells: tuple[str, ...],
    valid_from_ns: int,
    valid_until_ns: int,
    minimum_quality: float,
    budget_atomic: int,
    max_bounty_atomic: int,
    created_at_ns: int,
    status: str = "OPEN",
) -> MappingMissionV1:
    normalized_cells = tuple(sorted(target_cells))
    mission_id = deterministic_id(
        "qvet.mapping_mission/1",
        {
            "budget_atomic": budget_atomic,
            "campaign_id": campaign_id,
            "created_at_ns": created_at_ns,
            "max_bounty_atomic": max_bounty_atomic,
            "minimum_quality": minimum_quality,
            "status": status,
            "target_h3_cells": list(normalized_cells),
            "valid_from_ns": valid_from_ns,
            "valid_until_ns": valid_until_ns,
        },
    )
    mission = MappingMissionV1(
        mission_id=mission_id,
        campaign_id=campaign_id,
        target_h3_cells=normalized_cells,
        valid_from_ns=valid_from_ns,
        valid_until_ns=valid_until_ns,
        minimum_quality=minimum_quality,
        currency="USDC",
        budget_atomic=budget_atomic,
        max_bounty_atomic=max_bounty_atomic,
        status=status,
        created_at_ns=created_at_ns,
    )
    _validate_mission_schema(mission)
    return mission


def is_mission_expired(mission: MappingMissionV1, current_time_ns: int) -> bool:
    if current_time_ns < 0:
        raise ValueError("current_time_ns must be non-negative")
    return current_time_ns >= mission.valid_until_ns


def write_mapping_mission(
    mission: MappingMissionV1, output_path: str | Path
) -> Path:
    _validate_mission_schema(mission)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(mission.to_json() + "\n", encoding="utf-8")
    return output


def load_mapping_mission(input_path: str | Path) -> MappingMissionV1:
    path = Path(input_path)
    if not path.is_file():
        raise ValueError(f"mapping mission does not exist: {path}")
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    payload = normalize_json_value(raw)
    if not isinstance(payload, dict):
        raise ValueError("mapping mission must contain a JSON object")
    errors = _mission_validator().iter_errors(payload)
    first_error = next(iter(sorted(errors, key=_validation_error_path)), None)
    if first_error is not None:
        location = ".".join(str(part) for part in first_error.path)
        raise ValueError(
            f"MappingMissionV1 schema validation failed at {location or '<root>'}: "
            f"{first_error.message}"
        )
    return MappingMissionV1.from_dict(payload)


class MappingCampaignManager:
    def __init__(self, *, campaign_id: str, total_budget_atomic: int) -> None:
        require_identifier(campaign_id, "campaign_id")
        self._campaign_id = campaign_id
        self._total_budget_atomic = require_positive_atomic(
            total_budget_atomic, "total_budget_atomic"
        )
        self._missions: list[MappingMissionV1] = []

    @property
    def missions(self) -> tuple[MappingMissionV1, ...]:
        return tuple(self._missions)

    @property
    def remaining_budget_atomic(self) -> int:
        allocated = sum(mission.budget_atomic for mission in self._missions)
        return self._total_budget_atomic - allocated

    def dispatch(
        self,
        *,
        target_cells: tuple[str, ...],
        valid_from_ns: int,
        valid_until_ns: int,
        minimum_quality: float,
        budget_atomic: int,
        max_bounty_atomic: int,
        created_at_ns: int,
    ) -> MappingMissionV1:
        normalized_budget = require_positive_atomic(budget_atomic, "budget_atomic")
        if normalized_budget > self.remaining_budget_atomic:
            raise ValueError("mission exceeds remaining campaign budget")
        mission = generate_mapping_mission(
            campaign_id=self._campaign_id,
            target_cells=target_cells,
            valid_from_ns=valid_from_ns,
            valid_until_ns=valid_until_ns,
            minimum_quality=minimum_quality,
            budget_atomic=normalized_budget,
            max_bounty_atomic=max_bounty_atomic,
            created_at_ns=created_at_ns,
        )
        if any(existing.mission_id == mission.mission_id for existing in self._missions):
            raise ValueError("campaign mission already exists")
        self._missions.append(mission)
        return mission


def _validate_mission_schema(mission: MappingMissionV1) -> None:
    errors = sorted(
        _mission_validator().iter_errors(mission.to_dict()),
        key=_validation_error_path,
    )
    if errors:
        location = ".".join(str(part) for part in errors[0].path)
        raise ValueError(
            f"MappingMissionV1 schema validation failed at {location or '<root>'}: "
            f"{errors[0].message}"
        )


def _mission_validator() -> Draft202012Validator:
    return Draft202012Validator(load_schema_document(MISSION_SCHEMA_FILENAME))


def _validation_error_path(error: ValidationError) -> tuple[str, ...]:
    return tuple(str(part) for part in error.path)
