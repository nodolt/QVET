from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass, replace
from pathlib import Path
from types import TracebackType
from typing import Self

from qvet_autonomy.api.export_policy import ExportPolicy, check_properties
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts import MAX_CORRIDOR_ARTIFACT_BYTES
from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.localization.geo import enu_to_wgs84
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.world.store import WorldGraphStore, _tile_extents, _tile_origin
from qvet_autonomy.world.tile_builder import RESEARCH_RADAR_SUPPORT


class CorridorIntegrityError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CorridorSpec:
    release_id: str
    version: int
    owner: str
    policy: str
    source: str
    rights_reference: str
    tiles: tuple[tuple[str, int], ...]
    price_atomic: int = 0


class CorridorStore:
    def __init__(self, database: Path) -> None:
        self.connection = sqlite3.connect(database, timeout=5)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS corridor_releases (
                release_id TEXT NOT NULL, version INTEGER NOT NULL,
                owner TEXT NOT NULL REFERENCES tenants(tenant_id),
                policy TEXT NOT NULL, price_atomic INTEGER NOT NULL,
                request_digest TEXT NOT NULL, artifact_sha256 TEXT NOT NULL,
                manifest_json TEXT NOT NULL, artifact BLOB NOT NULL,
                withdrawn INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(release_id, version)
            );
            CREATE TABLE IF NOT EXISTS corridor_purchases (
                purchase_id TEXT PRIMARY KEY,
                buyer TEXT NOT NULL REFERENCES tenants(tenant_id),
                release_id TEXT NOT NULL, version INTEGER NOT NULL,
                requirements_json TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                signature TEXT, finalized_slot INTEGER,
                FOREIGN KEY(release_id, version) REFERENCES corridor_releases(release_id, version),
                UNIQUE(buyer, release_id, version)
            );
            CREATE UNIQUE INDEX IF NOT EXISTS corridor_paid_signature
                ON corridor_purchases(signature) WHERE finalized_slot IS NOT NULL;
            CREATE TABLE IF NOT EXISTS corridor_sponsored_attempts (
                purchase_id TEXT PRIMARY KEY REFERENCES corridor_purchases(purchase_id),
                genesis TEXT NOT NULL, fee_payer TEXT NOT NULL,
                transaction_b64 TEXT NOT NULL CHECK (length(transaction_b64) <= 1644),
                last_valid_height INTEGER NOT NULL CHECK (last_valid_height > 0),
                reserved_fee INTEGER NOT NULL CHECK (reserved_fee BETWEEN 1 AND 100000)
            );
            CREATE INDEX IF NOT EXISTS corridor_sponsor_budget
                ON corridor_sponsored_attempts(genesis, fee_payer);
            CREATE TABLE IF NOT EXISTS corridor_purchase_checks (
                purchase_id TEXT PRIMARY KEY REFERENCES corridor_purchases(purchase_id),
                state TEXT NOT NULL CHECK (state IN ('PENDING', 'CONFIRMED', 'FINALIZED', 'REJECTED', 'REVIEW')),
                attempts INTEGER NOT NULL DEFAULT 0,
                next_check_at INTEGER NOT NULL DEFAULT 0,
                lease_token TEXT,
                lease_until INTEGER,
                confirmed_at INTEGER,
                verified_at INTEGER
            );
            """)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.connection.close()

    def read(
        self, buyer: str, release_id: str, version: int
    ) -> tuple[str, bytes, str] | None:
        row = self.connection.execute(
            """SELECT r.manifest_json, r.artifact, r.artifact_sha256, r.policy
               FROM corridor_releases AS r
               WHERE r.release_id = ? AND r.version = ?
               AND (r.owner = ? OR EXISTS (
                   SELECT 1 FROM corridor_purchases AS p WHERE p.release_id = r.release_id
                   AND p.version = r.version AND p.buyer = ? AND p.finalized_slot IS NOT NULL
               ))""",
            (release_id, version, buyer, buyer),
        ).fetchone()
        if row is None:
            return None
        if row["policy"] == "commercial":
            try:
                doc = json.loads(row["manifest_json"])
                ExportPolicy.model_validate(doc["export_policy"]).validate_use(
                    doc["rights_reference"], time.time_ns()
                )
            except (KeyError, TypeError, ValueError):
                return None
        artifact = bytes(row["artifact"])
        digest = str(row["artifact_sha256"])
        if hashlib.sha256(artifact).hexdigest() != digest:
            raise CorridorIntegrityError(
                "stored corridor artifact failed integrity verification"
            )
        return str(row["manifest_json"]), artifact, digest

    def withdraw(self, owner: str, release_id: str, version: int) -> None:
        with self.connection:
            changed = self.connection.execute(
                """UPDATE corridor_releases SET withdrawn = 1
                   WHERE release_id = ? AND version = ? AND owner = ?""",
                (release_id, version, owner),
            ).rowcount
            if changed != 1:
                raise ValueError("corridor release not found")


def publish_corridor(
    access: EnterpriseStore,
    world: WorldGraphStore,
    spec: CorridorSpec,
    *,
    now_ns: int,
    approval: ExportPolicy | None = None,
) -> dict[str, object]:
    if spec.policy == "commercial":
        if approval is None:
            raise ValueError("commercial release needs approved export settings")
        approval.validate_use(spec.rights_reference, now_ns)
    elif approval is not None:
        raise ValueError(
            "commercial settings cannot override private or fixture policy"
        )
    refs = sorted(spec.tiles)
    if (
        not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", spec.release_id)
        or type(spec.version) is not int
        or not 1 <= spec.version < 2**31
        or not 1 <= len(refs) <= 32
        or len({tile for tile, _ in refs}) != len(refs)
        or not 1 <= len(spec.rights_reference.strip()) <= 256
        or spec.policy not in ("private", "commercial", "local_test")
        or spec.source not in ("owned", "fixture", "research")
        or type(spec.price_atomic) is not int
        or not 0 <= spec.price_atomic <= 10**12
        or (spec.price_atomic == 0) != (spec.policy == "private")
        or (spec.policy == "commercial" and spec.source != "owned")
        or (spec.policy == "local_test" and spec.source != "fixture")
        or any(
            type(version) is not int or not 1 <= version < 2**31 for _, version in refs
        )
    ):
        raise ValueError("invalid corridor publication or rights policy")
    features: list[JsonValue] = []
    pins: list[JsonValue] = []
    bounds: list[JsonValue] = []
    starts, ends = [], []
    provenance: dict[str, JsonValue] = {}
    dimensions: set[int] = set()
    for tile_id, version in refs:
        if not access.has_tile_access(spec.owner, tile_id):
            raise ValueError("publisher does not have access to the pinned tile")
        tile = world.version(tile_id, version)
        lat, lon = _tile_origin(tile_id)
        if tile_id.count(":") != 4 or tile.coordinate_frame != "local_enu":
            raise ValueError(
                "corridor export requires a canonical altitude-zero ENU tile"
            )
        starts.append(tile.observation_from_ns)
        ends.append(tile.observation_to_ns)
        pins.append(
            {
                "tile_id": tile_id,
                "version": version,
                "pipeline_version": tile.pipeline_version,
                "tile_sha256": hashlib.sha256(tile.to_json().encode()).hexdigest(),
                "input_session_ids": list(tile.input_session_ids),
                "input_chunk_ids": list(tile.input_chunk_ids),
            }
        )
        static_features = tuple(
            feature
            for feature in tile.features
            if feature.coordinate_frame == "local_enu"
            and (
                feature.feature_type == "STATIC_RADAR_LANDMARK"
                or (
                    spec.policy == "private"
                    and spec.source == "research"
                    and feature.feature_type == RESEARCH_RADAR_SUPPORT
                )
            )
        )
        bounds.extend(
            [west, south, east, north]
            for south, north, west, east in _tile_extents(
                replace(tile, features=static_features), lat, lon
            )
        )
        for session in tile.input_session_ids:
            capture = access.get_capture_dataset(spec.owner, session)
            if capture is None or capture["tile_id"] != tile_id:
                if access.is_research_capture_tile(session, tile_id):
                    raise ValueError(
                        "recorded research requires publisher-owned capture lineage"
                    )
                if spec.source == "owned":
                    raise ValueError(
                        "owned releases require publisher-owned capture lineage"
                    )
                continue
            data = capture["data"]
            if not isinstance(data, dict):
                raise TypeError("capture dataset provenance is invalid")
            recorded = data.get("research_provenance")
            if recorded is not None and (
                spec.policy != "private" or spec.source != "research"
            ):
                raise ValueError(
                    "recorded research requires a private research release"
                )
            if spec.source == "owned" and not re.fullmatch(
                r"sha256:[0-9a-f]{64}", str(data.get("calibration_id", ""))
            ):
                raise ValueError("owned releases require recorded calibration evidence")
            attestation = access.capture_attestation(spec.owner, session)
            if spec.policy == "commercial" and (
                attestation is None or attestation[2] != "operational"
            ):
                raise ValueError(
                    "commercial releases require operational device evidence"
                )
            if attestation is not None:
                signed, device_key, source = attestation
                signed.verify(device_key)
                if (
                    data.get("capture_manifest_sha256") != signed.sha256
                    or data.get("capture_source") != source
                ):
                    raise ValueError(
                        "capture publication does not match its device evidence"
                    )
                provenance[session] = {
                    "data_sha256": str(capture["data_sha256"]),
                    "calibration_id": str(data["calibration_id"]),
                    "capture_manifest_sha256": signed.sha256,
                    "capture_source": source,
                }
            elif spec.source == "owned":
                provenance[session] = {
                    "data_sha256": str(capture["data_sha256"]),
                    "calibration_id": str(data["calibration_id"]),
                }
            if recorded is not None:
                if session not in provenance:
                    provenance[session] = {"data_sha256": str(capture["data_sha256"])}
                source_entry = provenance[session]
                if not isinstance(source_entry, dict):
                    raise TypeError("invalid corridor provenance entry")
                source_entry["research_provenance"] = normalize_json_value(recorded)
        for feature in static_features:
            for index, point in enumerate(feature.geometry_xyz_m):
                latitude, longitude, altitude = enu_to_wgs84(*point, lat, lon, 0.0)
                coordinates: list[JsonValue] = [round(longitude, 7), round(latitude, 7)]
                if feature.feature_type != RESEARCH_RADAR_SUPPORT:
                    coordinates.append(round(altitude, 3))
                dimensions.add(len(coordinates))
                features.append(
                    {
                        "type": "Feature",
                        "id": f"{tile_id}:{feature.feature_id}:{index}",
                        "geometry": {
                            "type": "Point",
                            "coordinates": coordinates,
                        },
                        "properties": {
                            "tile_id": tile_id,
                            "tile_version": version,
                            "confidence": feature.confidence,
                            "first_seen_ns": str(feature.first_seen_ns),
                            "last_seen_ns": str(feature.last_seen_ns),
                        },
                    }
                )
                if len(features) > 15000:
                    raise ValueError("corridor feature limit exceeded")
    if not features or not bounds:
        raise ValueError("corridor has no publishable landmark geometry")
    if len(dimensions) != 1:
        raise ValueError("planar research geometry requires a separate corridor")
    planar = dimensions == {2}
    artifact = canonical_json(
        {"type": "FeatureCollection", "features": features}
    ).encode()
    if len(artifact) > MAX_CORRIDOR_ARTIFACT_BYTES:
        raise ValueError("corridor artifact exceeds byte limit")
    digest = hashlib.sha256(artifact).hexdigest()
    manifest: dict[str, JsonValue] = {
        "schema": "qvet.corridor_release/1",
        "release_id": spec.release_id,
        "version": spec.version,
        "policy": spec.policy,
        "source": spec.source,
        "rights_reference": spec.rights_reference,
        "price_atomic": spec.price_atomic,
        "tiles": pins,
        "capture_provenance": provenance,
        "crs": "OGC:CRS84" if planar else "OGC:CRS84h",
        "envelopes_wgs84": bounds,
        "observation_from_ns": str(min(starts)),
        "observation_to_ns": str(max(ends)),
        "freshness_basis": "observation_to_ns",
        "artifact_format": "application/geo+json",
        "content": "repeat_planar_radar_returns"
        if planar
        else "static_radar_landmarks",
        "feature_count": len(features),
        "coverage_basis": "feature_envelopes_not_continuous_coverage",
        "sensor_modalities": ["radar"],
        "coordinate_precision": {
            "horizontal_decimal_degrees": 7,
            **({} if planar else {"vertical_decimal_metres": 3}),
        },
        "quality": {
            "confidence": "heuristic_scan_support" if planar else "pipeline_score",
            "positional_uncertainty": "not_estimated",
        },
        "intended_use": "localization_research" if planar else "landmark_discovery",
        "artifact_sha256": digest,
        "artifact_bytes": len(artifact),
    }
    if approval is not None:
        for item in features:
            if not isinstance(item, dict) or not isinstance(item["properties"], dict):
                raise TypeError("invalid feature")
            check_properties(dict(item["properties"]))
        manifest["export_policy"] = normalize_json_value(approval.model_dump())
    request_digest = hashlib.sha256(canonical_json(manifest).encode()).hexdigest()
    manifest["published_at_ns"] = str(now_ns)
    with CorridorStore(access.path) as store, store.connection:
        store.connection.execute("BEGIN IMMEDIATE")
        current = store.connection.execute(
            "SELECT owner, request_digest, manifest_json FROM corridor_releases WHERE release_id = ? AND version = ?",
            (spec.release_id, spec.version),
        ).fetchone()
        if current is not None:
            if (
                current["owner"] != spec.owner
                or current["request_digest"] != request_digest
            ):
                raise ValueError("corridor release version is immutable")
            decoded: dict[str, object] = json.loads(str(current["manifest_json"]))
            return decoded
        previous = store.connection.execute(
            "SELECT owner, version FROM corridor_releases WHERE release_id = ? ORDER BY version DESC LIMIT 1",
            (spec.release_id,),
        ).fetchone()
        if previous is not None and (
            previous["owner"] != spec.owner or int(previous["version"]) >= spec.version
        ):
            raise ValueError(
                "corridor release version must advance under the same owner"
            )
        store.connection.execute(
            """INSERT INTO corridor_releases
               (release_id, version, owner, policy, price_atomic, request_digest, artifact_sha256, manifest_json, artifact)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                spec.release_id,
                spec.version,
                spec.owner,
                spec.policy,
                spec.price_atomic,
                request_digest,
                digest,
                canonical_json(manifest),
                artifact,
            ),
        )
    return dict(manifest)
