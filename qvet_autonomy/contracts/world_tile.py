"""Versioned WorldGraph physical features and spatial tiles."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import require_confidence, require_identifier, require_non_negative

Point3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class WorldFeatureV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.world_feature/1"
    feature_id: str
    feature_type: str
    coordinate_frame: str
    geometry_xyz_m: tuple[Point3, ...]
    first_seen_ns: int
    last_seen_ns: int
    observation_count: int
    confidence: float
    status: str
    source_session_ids: tuple[str, ...]
    source_chunk_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for value, name in (
            (self.feature_id, "feature_id"),
            (self.feature_type, "feature_type"),
            (self.coordinate_frame, "coordinate_frame"),
            (self.status, "status"),
        ):
            require_identifier(value, name)
        if not self.geometry_xyz_m:
            raise ValueError("world feature geometry must not be empty")
        require_non_negative(self.first_seen_ns, "first_seen_ns")
        require_non_negative(self.last_seen_ns, "last_seen_ns")
        require_non_negative(self.observation_count, "observation_count")
        if self.last_seen_ns < self.first_seen_ns or self.observation_count == 0:
            raise ValueError(
                "world feature observation history must be ordered and non-empty"
            )
        require_confidence(self.confidence)
        if not self.source_session_ids or not self.source_chunk_ids:
            raise ValueError("world features require session and chunk lineage")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> WorldFeatureV1:
        cls.check_header(payload)
        raw_geometry = payload["geometry_xyz_m"]
        if not isinstance(raw_geometry, list):
            raise TypeError("geometry_xyz_m must be an array")
        geometry: list[Point3] = []
        for point in raw_geometry:
            if not isinstance(point, list) or len(point) != 3:
                raise TypeError("world feature points must contain three values")
            geometry.append((float(point[0]), float(point[1]), float(point[2])))
        return cls(
            feature_id=str(payload["feature_id"]),
            feature_type=str(payload["feature_type"]),
            coordinate_frame=str(payload["coordinate_frame"]),
            geometry_xyz_m=tuple(geometry),
            first_seen_ns=int(payload["first_seen_ns"]),
            last_seen_ns=int(payload["last_seen_ns"]),
            observation_count=int(payload["observation_count"]),
            confidence=float(payload["confidence"]),
            status=str(payload["status"]),
            source_session_ids=tuple(str(item) for item in payload["source_session_ids"]),
            source_chunk_ids=tuple(str(item) for item in payload["source_chunk_ids"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class WorldTileV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.world_tile/1"
    tile_id: str
    version: int
    parent_version: int | None
    produced_at_ns: int
    observation_from_ns: int
    observation_to_ns: int
    coordinate_frame: str
    features: tuple[WorldFeatureV1, ...]
    freshness_score: float
    latest_useful_observation_ns: int | None
    confidence: float
    source_count: int
    pipeline_version: str
    input_session_ids: tuple[str, ...]
    input_chunk_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for value, name in (
            (self.tile_id, "tile_id"),
            (self.coordinate_frame, "coordinate_frame"),
            (self.pipeline_version, "pipeline_version"),
        ):
            require_identifier(value, name)
        for value, name in (
            (self.version, "version"),
            (self.produced_at_ns, "produced_at_ns"),
            (self.observation_from_ns, "observation_from_ns"),
            (self.observation_to_ns, "observation_to_ns"),
            (self.source_count, "source_count"),
        ):
            require_non_negative(value, name)
        if self.version == 0 or self.observation_to_ns < self.observation_from_ns:
            raise ValueError("tile version and observation window must be valid")
        if self.parent_version is not None and self.parent_version >= self.version:
            raise ValueError("parent_version must precede version")
        require_confidence(self.freshness_score, "freshness_score")
        require_confidence(self.confidence)
        if self.latest_useful_observation_ns is None and self.freshness_score != 0.0:
            raise ValueError("missing latest observation requires 0.0 freshness")
        if not self.input_session_ids or not self.input_chunk_ids:
            raise ValueError("world tile requires input lineage")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> WorldTileV1:
        cls.check_header(payload)
        raw_features = payload["features"]
        if not isinstance(raw_features, list):
            raise TypeError("features must be an array")
        if not all(isinstance(item, Mapping) for item in raw_features):
            raise TypeError("every world tile feature must be an object")
        latest = payload.get("latest_useful_observation_ns")
        parent = payload.get("parent_version")
        return cls(
            tile_id=str(payload["tile_id"]),
            version=int(payload["version"]),
            parent_version=None if parent is None else int(parent),
            produced_at_ns=int(payload["produced_at_ns"]),
            observation_from_ns=int(payload["observation_from_ns"]),
            observation_to_ns=int(payload["observation_to_ns"]),
            coordinate_frame=str(payload["coordinate_frame"]),
            features=tuple(
                WorldFeatureV1.from_dict(item) for item in raw_features
            ),
            freshness_score=float(payload["freshness_score"]),
            latest_useful_observation_ns=None if latest is None else int(latest),
            confidence=float(payload["confidence"]),
            source_count=int(payload["source_count"]),
            pipeline_version=str(payload["pipeline_version"]),
            input_session_ids=tuple(str(item) for item in payload["input_session_ids"]),
            input_chunk_ids=tuple(str(item) for item in payload["input_chunk_ids"]),
        )
