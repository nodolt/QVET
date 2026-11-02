"""MCAP behavior extraction and privacy-safe spatial aggregation."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.behavior_event import EVENT_TYPES, BehaviorEventV1
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.channel_registry import load_schema_document
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader

from .classifiers import ClassifiedBehavior, classify_behavior
from .kinematics import KinematicSample, compute_kinematics

ALGORITHM_VERSION = "behavior-rules/1.0.0"
PROFILE_CELL_SIZE_M = 10.0


@dataclass(frozen=True, slots=True)
class SpatialBehaviorProfile:
    profile_id: str
    event_type: str
    grid_cell_enu: tuple[int, int]
    position_enu_m: tuple[float, float, float]
    event_count: int
    mean_confidence: float
    mean_metrics: dict[str, float]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "profile_id": self.profile_id,
            "event_type": self.event_type,
            "grid_cell_enu": [self.grid_cell_enu[0], self.grid_cell_enu[1]],
            "position_enu_m": list(self.position_enu_m),
            "event_count": self.event_count,
            "mean_confidence": self.mean_confidence,
            "mean_metrics": dict(self.mean_metrics),
        }


@dataclass(frozen=True, slots=True)
class BehaviorExtractionResult:
    events: tuple[BehaviorEventV1, ...]
    profiles: tuple[SpatialBehaviorProfile, ...]

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema": "qvet.behavior_extraction/1",
            "schema_version": 1,
            "events": [event.to_dict() for event in self.events],
            "profiles": [profile.to_dict() for profile in self.profiles],
        }


def extract_behavior(input_path: str | Path) -> BehaviorExtractionResult:
    events = tuple(SessionReader(input_path).iter_events())
    return extract_behavior_from_events(events)


def extract_behavior_from_events(
    events: tuple[SessionEvent, ...],
    *,
    chunk_ids: tuple[str, ...] | None = None,
) -> BehaviorExtractionResult:
    """Extract behavior from an already validated replay event sequence."""

    if not events:
        raise ValueError("behavior extraction requires a non-empty session")
    config = _single_topic_event(events, "/qvet/device_config")
    session_id = _required_string(config, "session_id")
    if chunk_ids is None:
        chunks = events_to_observation_chunks(
            events,
            session_id=session_id,
            sensor_config_hash=_required_string(config, "sensor_config_hash"),
            firmware_version=_required_string(config, "firmware_version"),
        )
        chunk_ids = tuple(chunk.chunk_id for chunk in chunks)
    poses = tuple(
        MobilePoseV1.from_dict(event.payload)
        for event in events
        if event.topic == "/qvet/gnss"
    )
    samples = compute_kinematics(poses)
    classified = classify_behavior(samples)
    behavior_events = tuple(
        _to_contract(event, samples, session_id, chunk_ids) for event in classified
    )
    profiles = aggregate_spatial_profiles(behavior_events)
    return BehaviorExtractionResult(behavior_events, profiles)


def extract_behavior_events(
    input_path: str | Path,
) -> tuple[BehaviorEventV1, ...]:
    return extract_behavior(input_path).events


def aggregate_spatial_profiles(
    events: tuple[BehaviorEventV1, ...],
    *,
    cell_size_m: float = PROFILE_CELL_SIZE_M,
) -> tuple[SpatialBehaviorProfile, ...]:
    if not math.isfinite(cell_size_m) or cell_size_m <= 0.0:
        raise ValueError("cell_size_m must be positive and finite")
    groups: dict[tuple[str, int, int], list[BehaviorEventV1]] = {}
    for event in events:
        east_cell = math.floor(event.position_enu_m[0] / cell_size_m)
        north_cell = math.floor(event.position_enu_m[1] / cell_size_m)
        groups.setdefault((event.event_type, east_cell, north_cell), []).append(event)
    profiles: list[SpatialBehaviorProfile] = []
    for key in sorted(groups):
        event_type, east_cell, north_cell = key
        group = groups[key]
        metric_names = sorted({name for event in group for name in event.metrics})
        mean_metrics = {
            name: _clean_float(
                sum(event.metrics[name] for event in group if name in event.metrics)
                / sum(name in event.metrics for event in group)
            )
            for name in metric_names
        }
        identity = f"{event_type}:{east_cell}:{north_cell}:{cell_size_m:.3f}"
        profiles.append(
            SpatialBehaviorProfile(
                profile_id=hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16],
                event_type=event_type,
                grid_cell_enu=(east_cell, north_cell),
                position_enu_m=tuple(
                    _clean_float(
                        sum(event.position_enu_m[index] for event in group) / len(group)
                    )
                    for index in range(3)
                ),
                event_count=len(group),
                mean_confidence=_clean_float(
                    sum(event.confidence for event in group) / len(group)
                ),
                mean_metrics=mean_metrics,
            )
        )
    return tuple(profiles)


def behavior_event_counts(
    events: tuple[BehaviorEventV1, ...],
) -> dict[str, int]:
    return {
        event_type: sum(event.event_type == event_type for event in events)
        for event_type in sorted(EVENT_TYPES)
    }


def write_behavior_extraction(
    result: BehaviorExtractionResult, output_path: str | Path
) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(canonical_json(result.to_dict()) + "\n", encoding="utf-8")
    return output


def _to_contract(
    classified: ClassifiedBehavior,
    samples: tuple[KinematicSample, ...],
    session_id: str,
    chunk_ids: tuple[str, ...],
) -> BehaviorEventV1:
    window = samples[classified.start_index : classified.end_index + 1]
    start_time_ns = window[0].time_ns
    event_id = hashlib.sha256(
        f"{session_id}{classified.event_type}{start_time_ns}".encode()
    ).hexdigest()[:16]
    contract = BehaviorEventV1(
        event_id=event_id,
        event_type=classified.event_type,
        start_time_ns=start_time_ns,
        end_time_ns=window[-1].time_ns,
        position_enu_m=tuple(
            _clean_float(
                sum(sample.position_enu_m[index] for sample in window) / len(window)
            )
            for index in range(3)
        ),
        confidence=_clean_float(classified.confidence),
        metrics={
            name: _clean_float(value) for name, value in classified.metrics.items()
        },
        session_id=session_id,
        chunk_ids=chunk_ids,
        algorithm_version=ALGORITHM_VERSION,
    )
    errors = sorted(
        Draft202012Validator(
            load_schema_document("qvet.behavior_event.v1.json")
        ).iter_errors(contract.to_dict()),
        key=lambda error: tuple(str(part) for part in error.path),
    )
    if errors:
        location = ".".join(str(part) for part in errors[0].path)
        raise ValueError(
            f"BehaviorEventV1 schema validation failed at {location or '<root>'}: "
            f"{errors[0].message}"
        )
    return contract


def _single_topic_event(events: tuple[SessionEvent, ...], topic: str) -> SessionEvent:
    matches = tuple(event for event in events if event.topic == topic)
    if len(matches) != 1:
        raise ValueError(f"session must contain exactly one {topic} message")
    return matches[0]


def _required_string(event: SessionEvent, key: str) -> str:
    value = event.payload.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{key} must be a non-empty string")
    return value


def _clean_float(value: float) -> float:
    rounded = round(value, 6)
    return 0.0 if abs(rounded) < 1e-6 else rounded
