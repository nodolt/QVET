"""Versioned SQLite persistence and spatial lookup for WorldGraph tiles."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1

WORLDGRAPH_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class WorldTilePublishResult:
    tile: WorldTileV1
    replayed: bool


class WorldGraphStore:
    """Publish immutable tile versions and query the latest geographic coverage."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, timeout=5.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._initialize_schema()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del exc_type, exc_value, traceback
        self.close()

    def close(self) -> None:
        self._connection.close()

    def publish(
        self,
        candidate: WorldTileV1,
        *,
        expected_parent_version: int | None = None,
    ) -> WorldTilePublishResult:
        latitude, longitude = _tile_origin(candidate.tile_id)
        _validate_tile_lineage(candidate)
        input_digest = hashlib.sha256(candidate.to_json().encode("utf-8")).hexdigest()
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            current_row = self._connection.execute(
                """
                SELECT versions.* FROM world_tile_latest AS latest
                JOIN world_tile_versions AS versions
                  ON versions.tile_row_id = latest.tile_row_id
                WHERE latest.tile_id = ?
                """,
                (candidate.tile_id,),
            ).fetchone()
            current = None if current_row is None else _tile_from_row(current_row)
            if current is None:
                if expected_parent_version is not None:
                    raise ValueError("expected parent version does not exist")
                published = _initial_version(candidate)
            else:
                overlap = self._lineage_overlap(candidate)
                if overlap:
                    if self._lineage_is_fully_known(candidate, input_digest):
                        self._connection.commit()
                        return WorldTilePublishResult(tile=current, replayed=True)
                    raise ValueError(
                        "tile input lineage partially duplicates prior data"
                    )
                if (
                    expected_parent_version is not None
                    and expected_parent_version != current.version
                ):
                    raise ValueError("expected parent version is stale")
                if candidate.observation_to_ns <= current.observation_to_ns:
                    raise ValueError(
                        "new tile observations must advance the tile window"
                    )
                published = _merge_tiles(current, candidate)

            cursor = self._connection.execute(
                """
                INSERT INTO world_tile_versions (
                    tile_id, version, parent_version, produced_at_ns,
                    origin_latitude, origin_longitude, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    published.tile_id,
                    published.version,
                    published.parent_version,
                    published.produced_at_ns,
                    latitude,
                    longitude,
                    published.to_json(),
                ),
            )
            row_id = cursor.lastrowid
            if row_id is None:
                raise RuntimeError("SQLite did not return a WorldGraph row identifier")
            if current_row is not None:
                self._connection.execute(
                    "DELETE FROM world_tile_spatial_index WHERE tile_row_id = ?",
                    (int(current_row["tile_row_id"]),),
                )
            self._connection.execute(
                """
                INSERT INTO world_tile_latest (tile_id, tile_row_id)
                VALUES (?, ?)
                ON CONFLICT(tile_id) DO UPDATE SET tile_row_id = excluded.tile_row_id
                """,
                (published.tile_id, row_id),
            )
            self._connection.execute(
                """
                INSERT INTO world_tile_spatial_index (
                    tile_row_id, min_latitude, max_latitude,
                    min_longitude, max_longitude
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (row_id, latitude, latitude, longitude, longitude),
            )
            self._connection.executemany(
                """
                INSERT INTO world_tile_sessions (tile_id, session_id, input_digest)
                VALUES (?, ?, ?)
                """,
                (
                    (published.tile_id, item, input_digest)
                    for item in candidate.input_session_ids
                ),
            )
            self._connection.executemany(
                """
                INSERT INTO world_tile_chunks (tile_id, chunk_id, input_digest)
                VALUES (?, ?, ?)
                """,
                (
                    (published.tile_id, item, input_digest)
                    for item in candidate.input_chunk_ids
                ),
            )
            self._connection.commit()
            return WorldTilePublishResult(tile=published, replayed=False)
        except BaseException:
            self._connection.rollback()
            raise

    def latest(self, tile_id: str) -> WorldTileV1:
        row = self._connection.execute(
            """
            SELECT versions.* FROM world_tile_latest AS latest
            JOIN world_tile_versions AS versions
              ON versions.tile_row_id = latest.tile_row_id
            WHERE latest.tile_id = ?
            """,
            (tile_id,),
        ).fetchone()
        if row is None:
            raise ValueError("WorldGraph tile does not exist")
        return _tile_from_row(row)

    def history(self, tile_id: str) -> tuple[WorldTileV1, ...]:
        return tuple(
            _tile_from_row(row)
            for row in self._connection.execute(
                """
                SELECT * FROM world_tile_versions
                WHERE tile_id = ? ORDER BY version
                """,
                (tile_id,),
            )
        )

    def version(self, tile_id: str, version: int) -> WorldTileV1:
        row = self._connection.execute(
            "SELECT * FROM world_tile_versions WHERE tile_id = ? AND version = ?",
            (tile_id, version),
        ).fetchone()
        if row is None:
            raise ValueError("WorldGraph tile version does not exist")
        return _tile_from_row(row)

    def first_session_version(self, tile_id: str, session_id: str) -> WorldTileV1:
        row = self._connection.execute(
            """SELECT versions.* FROM world_tile_versions AS versions
               WHERE tile_id = ? AND EXISTS (
                   SELECT 1 FROM json_each(versions.payload_json, '$.input_session_ids')
                   WHERE json_each.value = ?
               ) ORDER BY version LIMIT 1""",
            (tile_id, session_id),
        ).fetchone()
        if row is None:
            raise ValueError("WorldGraph tile does not contain the session")
        return _tile_from_row(row)

    def query_geographic_coverage(
        self,
        *,
        min_latitude: float,
        max_latitude: float,
        min_longitude: float,
        max_longitude: float,
    ) -> tuple[WorldTileV1, ...]:
        if not -90.0 <= min_latitude <= max_latitude <= 90.0:
            raise ValueError("latitude bounds are invalid")
        if not -180.0 <= min_longitude <= max_longitude <= 180.0:
            raise ValueError("longitude bounds are invalid")
        return tuple(
            _tile_from_row(row)
            for row in self._connection.execute(
                """
                SELECT versions.* FROM world_tile_spatial_index AS spatial
                JOIN world_tile_versions AS versions
                  ON versions.tile_row_id = spatial.tile_row_id
                WHERE spatial.max_latitude >= ?
                  AND spatial.min_latitude <= ?
                  AND spatial.max_longitude >= ?
                  AND spatial.min_longitude <= ?
                ORDER BY versions.tile_id
                """,
                (
                    min_latitude,
                    max_latitude,
                    min_longitude,
                    max_longitude,
                ),
            )
        )

    def _lineage_overlap(self, candidate: WorldTileV1) -> bool:
        session_placeholders = ",".join("?" for _ in candidate.input_session_ids)
        chunk_placeholders = ",".join("?" for _ in candidate.input_chunk_ids)
        session = self._connection.execute(
            f"""
            SELECT 1 FROM world_tile_sessions
            WHERE tile_id = ? AND session_id IN ({session_placeholders}) LIMIT 1
            """,
            (candidate.tile_id, *candidate.input_session_ids),
        ).fetchone()
        chunk = self._connection.execute(
            f"""
            SELECT 1 FROM world_tile_chunks
            WHERE tile_id = ? AND chunk_id IN ({chunk_placeholders}) LIMIT 1
            """,
            (candidate.tile_id, *candidate.input_chunk_ids),
        ).fetchone()
        return session is not None or chunk is not None

    def _lineage_is_fully_known(
        self, candidate: WorldTileV1, input_digest: str
    ) -> bool:
        sessions = {
            str(row["session_id"]): str(row["input_digest"])
            for row in self._connection.execute(
                """
                SELECT session_id, input_digest FROM world_tile_sessions
                WHERE tile_id = ?
                """,
                (candidate.tile_id,),
            )
        }
        chunks = {
            str(row["chunk_id"]): str(row["input_digest"])
            for row in self._connection.execute(
                """
                SELECT chunk_id, input_digest FROM world_tile_chunks
                WHERE tile_id = ?
                """,
                (candidate.tile_id,),
            )
        }
        return all(
            sessions.get(item) == input_digest for item in candidate.input_session_ids
        ) and all(
            chunks.get(item) == input_digest for item in candidate.input_chunk_ids
        )

    def _initialize_schema(self) -> None:
        with self._connection:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS worldgraph_metadata (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    schema_version INTEGER NOT NULL
                );
                INSERT OR IGNORE INTO worldgraph_metadata (singleton, schema_version)
                VALUES (1, 1);

                CREATE TABLE IF NOT EXISTS world_tile_versions (
                    tile_row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tile_id TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK (version > 0),
                    parent_version INTEGER,
                    produced_at_ns INTEGER NOT NULL CHECK (produced_at_ns >= 0),
                    origin_latitude REAL NOT NULL,
                    origin_longitude REAL NOT NULL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(tile_id, version)
                );
                CREATE TABLE IF NOT EXISTS world_tile_latest (
                    tile_id TEXT PRIMARY KEY,
                    tile_row_id INTEGER NOT NULL UNIQUE
                        REFERENCES world_tile_versions(tile_row_id)
                );
                CREATE TABLE IF NOT EXISTS world_tile_sessions (
                    tile_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    input_digest TEXT NOT NULL,
                    PRIMARY KEY(tile_id, session_id)
                );
                CREATE TABLE IF NOT EXISTS world_tile_chunks (
                    tile_id TEXT NOT NULL,
                    chunk_id TEXT NOT NULL,
                    input_digest TEXT NOT NULL,
                    PRIMARY KEY(tile_id, chunk_id)
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS world_tile_spatial_index
                USING rtree(
                    tile_row_id,
                    min_latitude, max_latitude,
                    min_longitude, max_longitude
                );
                """
            )
            row = self._connection.execute(
                "SELECT schema_version FROM worldgraph_metadata WHERE singleton = 1"
            ).fetchone()
            if row is None or int(row["schema_version"]) != WORLDGRAPH_SCHEMA_VERSION:
                raise RuntimeError("unsupported WorldGraph database version")


def _initial_version(candidate: WorldTileV1) -> WorldTileV1:
    return WorldTileV1(
        tile_id=candidate.tile_id,
        version=1,
        parent_version=None,
        produced_at_ns=candidate.produced_at_ns,
        observation_from_ns=candidate.observation_from_ns,
        observation_to_ns=candidate.observation_to_ns,
        coordinate_frame=candidate.coordinate_frame,
        features=candidate.features,
        freshness_score=candidate.freshness_score,
        latest_useful_observation_ns=candidate.latest_useful_observation_ns,
        confidence=candidate.confidence,
        source_count=len(candidate.input_session_ids),
        pipeline_version=candidate.pipeline_version,
        input_session_ids=tuple(sorted(candidate.input_session_ids)),
        input_chunk_ids=tuple(sorted(candidate.input_chunk_ids)),
    )


def _merge_tiles(current: WorldTileV1, candidate: WorldTileV1) -> WorldTileV1:
    if current.coordinate_frame != candidate.coordinate_frame:
        raise ValueError("tile coordinate frame cannot change between versions")
    current_features = {feature.feature_id: feature for feature in current.features}
    candidate_features = {feature.feature_id: feature for feature in candidate.features}
    merged_features = []
    for feature_id in sorted(current_features.keys() | candidate_features.keys()):
        existing = current_features.get(feature_id)
        incoming = candidate_features.get(feature_id)
        if existing is None and incoming is not None:
            merged_features.append(incoming)
        elif incoming is None and existing is not None:
            merged_features.append(existing)
        elif existing is not None and incoming is not None:
            merged_features.append(_merge_feature(existing, incoming))
    sessions = tuple(
        sorted(set(current.input_session_ids) | set(candidate.input_session_ids))
    )
    chunks = tuple(
        sorted(set(current.input_chunk_ids) | set(candidate.input_chunk_ids))
    )
    return WorldTileV1(
        tile_id=current.tile_id,
        version=current.version + 1,
        parent_version=current.version,
        produced_at_ns=max(current.produced_at_ns, candidate.produced_at_ns),
        observation_from_ns=min(
            current.observation_from_ns, candidate.observation_from_ns
        ),
        observation_to_ns=max(current.observation_to_ns, candidate.observation_to_ns),
        coordinate_frame=current.coordinate_frame,
        features=tuple(merged_features),
        freshness_score=candidate.freshness_score,
        latest_useful_observation_ns=_maximum_optional_timestamp(
            current.latest_useful_observation_ns,
            candidate.latest_useful_observation_ns,
        ),
        confidence=_weighted_average(
            current.confidence,
            current.source_count,
            candidate.confidence,
            candidate.source_count,
        ),
        source_count=len(sessions),
        pipeline_version=candidate.pipeline_version,
        input_session_ids=sessions,
        input_chunk_ids=chunks,
    )


def _merge_feature(
    existing: WorldFeatureV1, incoming: WorldFeatureV1
) -> WorldFeatureV1:
    if (
        existing.feature_type != incoming.feature_type
        or existing.coordinate_frame != incoming.coordinate_frame
    ):
        raise ValueError("stable feature identity conflicts with feature semantics")
    total_observations = existing.observation_count + incoming.observation_count
    return WorldFeatureV1(
        feature_id=existing.feature_id,
        feature_type=existing.feature_type,
        coordinate_frame=existing.coordinate_frame,
        geometry_xyz_m=incoming.geometry_xyz_m,
        first_seen_ns=min(existing.first_seen_ns, incoming.first_seen_ns),
        last_seen_ns=max(existing.last_seen_ns, incoming.last_seen_ns),
        observation_count=total_observations,
        confidence=_weighted_average(
            existing.confidence,
            existing.observation_count,
            incoming.confidence,
            incoming.observation_count,
        ),
        status=incoming.status,
        source_session_ids=tuple(
            sorted(set(existing.source_session_ids) | set(incoming.source_session_ids))
        ),
        source_chunk_ids=tuple(
            sorted(set(existing.source_chunk_ids) | set(incoming.source_chunk_ids))
        ),
    )


def _weighted_average(
    left: float, left_weight: int, right: float, right_weight: int
) -> float:
    total = left_weight + right_weight
    if total <= 0:
        return 0.0
    return (left * left_weight + right * right_weight) / total


def _maximum_optional_timestamp(left: int | None, right: int | None) -> int | None:
    values = tuple(value for value in (left, right) if value is not None)
    return max(values) if values else None


def _validate_tile_lineage(tile: WorldTileV1) -> None:
    if len(set(tile.input_session_ids)) != len(tile.input_session_ids):
        raise ValueError("tile session lineage must be unique")
    if len(set(tile.input_chunk_ids)) != len(tile.input_chunk_ids):
        raise ValueError("tile chunk lineage must be unique")
    feature_ids = tuple(feature.feature_id for feature in tile.features)
    if len(set(feature_ids)) != len(feature_ids):
        raise ValueError("tile feature identifiers must be unique")


def _tile_origin(tile_id: str) -> tuple[float, float]:
    parts = tile_id.split(":")
    if (
        len(parts) not in (4, 5)
        or parts[:2] != ["tile", "enu"]
        or (len(parts) == 5 and re.fullmatch(r"[a-f0-9]{64}", parts[4]) is None)
    ):
        raise ValueError(
            "persistent WorldGraph tiles require tile:enu:lat:lon[:namespace] IDs"
        )
    try:
        latitude = float(parts[2])
        longitude = float(parts[3])
    except ValueError as error:
        raise ValueError("WorldGraph tile origin must be numeric") from error
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        raise ValueError("WorldGraph tile origin is outside WGS84 bounds")
    return latitude, longitude


def _tile_from_row(row: sqlite3.Row) -> WorldTileV1:
    payload: object = json.loads(str(row["payload_json"]))
    if not isinstance(payload, dict) or not all(
        isinstance(key, str) for key in payload
    ):
        raise RuntimeError("stored WorldGraph tile is not a JSON object")
    return WorldTileV1.from_dict(payload)
