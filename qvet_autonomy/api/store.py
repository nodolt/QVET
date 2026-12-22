"""Tenant access and durable capture-ingestion persistence."""

from __future__ import annotations

import base64
import hashlib
import hmac
import itertools
import json
import os
import re
import secrets
import sqlite3
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Self

from qvet_autonomy.api import protection_queue
from qvet_autonomy.api.device_proof import (
    SignedCapture,
    chunk_commitment,
    enrollment_message,
    verify_signature,
)
from qvet_autonomy.collection.health import HEALTH_MAX_AGE_NS, HealthReport
from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.contracts.world_tile import WorldTileV1
from qvet_autonomy.world.store import WorldGraphStore, WorldTilePublishResult

ENTERPRISE_SCHEMA_VERSION = 1
MAX_CHUNK_BYTES = 4 * 1024 * 1024
SQLITE_MAX_INTEGER = (1 << 63) - 1
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ROLES = frozenset(("CUSTOMER", "CONTRIBUTOR", "SETTLEMENT_OPERATOR"))
_SCOPES = frozenset(
    (
        "world:read",
        "campaigns:read",
        "campaigns:write",
        "captures:read",
        "captures:write",
        "settlements:reconcile",
    )
)
_ROLE_SCOPES = {
    "CUSTOMER": frozenset(("world:read", "campaigns:read", "campaigns:write")),
    "CONTRIBUTOR": frozenset(("captures:read", "captures:write")),
    "SETTLEMENT_OPERATOR": frozenset(("campaigns:read", "settlements:reconcile")),
}


@dataclass(frozen=True, slots=True)
class Principal:
    key_id: str
    tenant_id: str
    role: str
    scopes: frozenset[str]
    device_id: str | None = None
    device_epoch: int | None = None


@dataclass(frozen=True, slots=True)
class IssuedApiKey:
    key_id: str
    token: str


@dataclass(frozen=True, slots=True)
class CaptureSession:
    session_id: str
    tenant_id: str
    device_id: str
    status: str
    expected_chunk_count: int
    received_chunk_count: int
    sensor_config_hash: str
    firmware_version: str
    created_at_ns: int
    completed_at_ns: int | None
    processed_at_ns: int | None
    published_tile_id: str | None
    published_tile_version: int | None


@dataclass(frozen=True, slots=True)
class ChunkStoreResult:
    session: CaptureSession
    replayed: bool


@dataclass(frozen=True, slots=True)
class CapturePublishResult:
    session: CaptureSession
    tile: WorldTileV1
    replayed: bool


@dataclass(frozen=True, slots=True)
class CaptureLease:
    session: CaptureSession
    token: str
    attempt: int


MAX_CAPTURE_ATTEMPTS = 3


class EnterpriseStore:
    def __init__(self, database_path: str | Path, capture_root: str | Path) -> None:
        self.path = Path(database_path)
        self.capture_root = Path(capture_root)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.capture_root.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, timeout=5.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 5000")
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

    def create_tenant(self, tenant_id: str, display_name: str) -> None:
        _require_identifier(tenant_id, "tenant_id")
        if not display_name.strip() or len(display_name) > 200:
            raise ValueError("display_name must contain 1 to 200 characters")
        existing = self._connection.execute(
            "SELECT display_name FROM tenants WHERE tenant_id = ?", (tenant_id,)
        ).fetchone()
        if existing is not None:
            if str(existing["display_name"]) != display_name:
                raise ValueError("tenant identifier is already assigned")
            return
        with self._connection:
            self._connection.execute(
                "INSERT INTO tenants (tenant_id, display_name, created_at_ns) VALUES (?, ?, ?)",
                (tenant_id, display_name, time.time_ns()),
            )

    def issue_api_key(
        self,
        *,
        tenant_id: str,
        role: str,
        scopes: tuple[str, ...],
        label: str,
        device_id: str | None = None,
    ) -> IssuedApiKey:
        _require_identifier(tenant_id, "tenant_id")
        if role not in _ROLES:
            raise ValueError("API key role is not supported")
        normalized_scopes = tuple(sorted(set(scopes)))
        if not normalized_scopes or any(
            scope not in _SCOPES for scope in normalized_scopes
        ):
            raise ValueError("API key scopes are invalid")
        if not set(normalized_scopes).issubset(_ROLE_SCOPES[role]):
            raise ValueError("API key scopes exceed the selected role")
        if not label.strip() or len(label) > 100:
            raise ValueError("API key label must contain 1 to 100 characters")
        self._require_tenant(tenant_id)
        key_id = secrets.token_hex(12)
        secret = secrets.token_urlsafe(32)
        salt = secrets.token_bytes(16)
        secret_hash = hashlib.sha256(salt + secret.encode()).digest()
        with self._connection:
            epoch = None
            if device_id is not None:
                if role != "CONTRIBUTOR":
                    raise ValueError("device credentials require the contributor role")
                self._connection.execute("BEGIN IMMEDIATE")
                key = self._active_device_key(tenant_id, device_id)
                if key is None:
                    raise ValueError("device has no active enrolled key")
                epoch = int(key["epoch"])
            self._connection.execute(
                """INSERT INTO api_keys (
                    key_id, tenant_id, label, role, scopes_json, salt,
                    secret_hash, created_at_ns
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    key_id,
                    tenant_id,
                    label,
                    role,
                    json.dumps(normalized_scopes),
                    salt,
                    secret_hash,
                    time.time_ns(),
                ),
            )
            if device_id is not None:
                self._connection.execute(
                    "INSERT INTO device_api_keys VALUES (?, ?, ?)",
                    (key_id, device_id, epoch),
                )
        return IssuedApiKey(key_id=key_id, token=f"qvet_{key_id}.{secret}")

    def authenticate(self, token: str) -> Principal:
        key_id, secret = _parse_token(token)
        row = self._connection.execute(
            """SELECT a.*, d.device_id, d.epoch FROM api_keys AS a
               LEFT JOIN device_api_keys AS d USING (key_id)
               WHERE a.key_id = ? AND a.revoked_at_ns IS NULL""",
            (key_id,),
        ).fetchone()
        if row is None:
            raise PermissionError("invalid API credential")
        actual = hashlib.sha256(bytes(row["salt"]) + secret.encode()).digest()
        if not hmac.compare_digest(actual, bytes(row["secret_hash"])):
            raise PermissionError("invalid API credential")
        device = row["device_id"]
        if device is not None:
            active = self._active_device_key(str(row["tenant_id"]), str(device))
            if active is None or active["epoch"] != row["epoch"]:
                raise PermissionError("inactive device credential")
        scopes = json.loads(str(row["scopes_json"]))
        if not isinstance(scopes, list) or not all(
            isinstance(item, str) for item in scopes
        ):
            raise RuntimeError("stored API key scopes are invalid")
        return Principal(
            key_id=key_id,
            tenant_id=str(row["tenant_id"]),
            role=str(row["role"]),
            scopes=frozenset(scopes),
            device_id=None if device is None else str(device),
            device_epoch=None if device is None else int(row["epoch"]),
        )

    def grant_tile(self, tenant_id: str, tile_id: str) -> None:
        self._require_tenant(tenant_id)
        _require_identifier(tile_id, "tile_id")
        with self._connection:
            self._connection.execute(
                "INSERT OR IGNORE INTO tile_entitlements (tenant_id, tile_id) VALUES (?, ?)",
                (tenant_id, tile_id),
            )

    def has_tile_access(self, tenant_id: str, tile_id: str) -> bool:
        return (
            self._connection.execute(
                "SELECT 1 FROM tile_entitlements WHERE tenant_id = ? AND tile_id = ?",
                (tenant_id, tile_id),
            ).fetchone()
            is not None
        )

    def entitled_tile_ids(self, tenant_id: str) -> frozenset[str]:
        return frozenset(
            str(row["tile_id"])
            for row in self._connection.execute(
                "SELECT tile_id FROM tile_entitlements WHERE tenant_id = ?",
                (tenant_id,),
            )
        )

    def assign_campaign(self, tenant_id: str, campaign_id: str) -> None:
        self._require_tenant(tenant_id)
        _require_identifier(campaign_id, "campaign_id")
        with self._connection:
            self._connection.execute(
                "INSERT OR IGNORE INTO campaign_ownership (tenant_id, campaign_id) VALUES (?, ?)",
                (tenant_id, campaign_id),
            )
            if self.campaign_owner(campaign_id) != tenant_id:
                raise ValueError("Campaign is not available to this tenant")

    def owns_campaign(self, tenant_id: str, campaign_id: str) -> bool:
        return self.campaign_owner(campaign_id) == tenant_id

    def campaign_owner(self, campaign_id: str) -> str | None:
        row = self._connection.execute(
            "SELECT tenant_id FROM campaign_ownership WHERE campaign_id = ?",
            (campaign_id,),
        ).fetchone()
        return None if row is None else str(row["tenant_id"])

    def register_device(self, tenant_id: str, device_id: str) -> None:
        self._require_tenant(tenant_id)
        _require_identifier(device_id, "device_id")
        existing = self._connection.execute(
            "SELECT tenant_id FROM devices WHERE device_id = ?", (device_id,)
        ).fetchone()
        if existing is not None:
            if str(existing["tenant_id"]) != tenant_id:
                raise ValueError("device identifier is assigned to another tenant")
            return
        with self._connection:
            self._connection.execute(
                "INSERT INTO devices (device_id, tenant_id, registered_at_ns) VALUES (?, ?, ?)",
                (device_id, tenant_id, time.time_ns()),
            )

    def _active_device_key(self, tenant_id: str, device_id: str) -> sqlite3.Row | None:
        result: sqlite3.Row | None = self._connection.execute(
            """SELECT k.* FROM device_signing_keys AS k JOIN devices USING (device_id)
               WHERE tenant_id = ? AND device_id = ? AND revoked_at_ns IS NULL""",
            (tenant_id, device_id),
        ).fetchone()
        return result

    def enroll_device_key(
        self,
        tenant_id: str,
        device_id: str,
        epoch: int,
        public_key: str,
        proof: str,
        *,
        source: str = "fixture",
    ) -> None:
        if type(epoch) is not int or not 1 <= epoch <= 4_294_967_295:
            raise ValueError("invalid device key epoch")
        if source not in ("fixture", "operational"):
            raise ValueError("unknown device evidence source")
        verify_signature(
            public_key,
            proof,
            enrollment_message(tenant_id, device_id, epoch, public_key),
        )
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            owner = self._connection.execute(
                "SELECT 1 FROM devices WHERE device_id = ? AND tenant_id = ?",
                (device_id, tenant_id),
            ).fetchone()
            if owner is None:
                raise PermissionError("device is not registered to the tenant")
            last = self._connection.execute(
                "SELECT epoch, source FROM device_signing_keys WHERE device_id = ? ORDER BY epoch DESC LIMIT 1",
                (device_id,),
            ).fetchone()
            if epoch != (int(last["epoch"]) if last is not None else 0) + 1:
                raise ValueError("device key epoch must be the next unused epoch")
            if last is not None and last["source"] != source:
                raise ValueError(
                    "device evidence source cannot change across key epochs"
                )
            timestamp = time.time_ns()
            self._connection.execute(
                "UPDATE device_signing_keys SET revoked_at_ns = ? WHERE device_id = ? AND revoked_at_ns IS NULL",
                (timestamp, device_id),
            )
            try:
                self._connection.execute(
                    "INSERT INTO device_signing_keys VALUES (?, ?, ?, ?, NULL, ?)",
                    (device_id, epoch, public_key, timestamp, source),
                )
            except sqlite3.IntegrityError as error:
                raise ValueError("device public key is already enrolled") from error

    def revoke_device_key(self, tenant_id: str, device_id: str, epoch: int) -> None:
        with self._connection:
            changed = self._connection.execute(
                """UPDATE device_signing_keys SET revoked_at_ns = ?
                   WHERE device_id = ? AND epoch = ? AND revoked_at_ns IS NULL
                     AND EXISTS (SELECT 1 FROM devices WHERE device_id = ? AND tenant_id = ?)""",
                (time.time_ns(), device_id, epoch, device_id, tenant_id),
            ).rowcount
            if changed != 1:
                raise ValueError("active device epoch not found")

    def capture_attestation(
        self, tenant_id: str, session_id: str
    ) -> tuple[SignedCapture, str, str] | None:
        row = self._connection.execute(
            """SELECT a.envelope_json, k.public_key, k.source FROM capture_attestations AS a
               JOIN capture_sessions AS s USING (session_id)
               JOIN device_signing_keys AS k ON k.device_id = s.device_id AND k.epoch = a.epoch
               WHERE s.tenant_id = ? AND s.session_id = ?""",
            (tenant_id, session_id),
        ).fetchone()
        if row is None:
            return None
        return (
            SignedCapture.model_validate_json(row["envelope_json"]),
            str(row["public_key"]),
            str(row["source"]),
        )

    def device_evidence_epoch_active(
        self, tenant_id: str, device_id: str, epoch: int
    ) -> bool:
        active = self._active_device_key(tenant_id, device_id)
        return active is not None and active["epoch"] == epoch

    def _authorize_capture_write(
        self,
        tenant_id: str,
        device_id: str,
        session_id: str,
        identity: Principal | None,
    ) -> sqlite3.Row | None:
        enrolled = self._connection.execute(
            "SELECT 1 FROM device_signing_keys WHERE device_id = ? LIMIT 1",
            (device_id,),
        ).fetchone()
        if enrolled is None and (identity is None or identity.device_id is None):
            return None
        active = self._active_device_key(tenant_id, device_id)
        if (
            active is None
            or identity is None
            or identity.tenant_id != tenant_id
            or identity.device_id != device_id
            or identity.device_epoch != active["epoch"]
        ):
            raise PermissionError("capture requires an active device credential")
        existing = self._connection.execute(
            "SELECT epoch FROM capture_attestations WHERE session_id = ?", (session_id,)
        ).fetchone()
        if existing is not None and existing["epoch"] != active["epoch"]:
            raise PermissionError("capture belongs to another device key epoch")
        return active

    def start_capture_session(
        self,
        *,
        tenant_id: str,
        device_id: str,
        session_id: str,
        expected_chunk_count: int,
        sensor_config_hash: str,
        firmware_version: str,
        created_at_ns: int,
        identity: Principal | None = None,
        signed_manifest: SignedCapture | None = None,
        pending_limit: int = 0,
    ) -> CaptureSession:
        for value, name in (
            (tenant_id, "tenant_id"),
            (device_id, "device_id"),
            (session_id, "session_id"),
            (sensor_config_hash, "sensor_config_hash"),
        ):
            _require_identifier(value, name)
        if (
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", firmware_version)
            is None
        ):
            raise ValueError(
                "firmware_version contains unsupported characters or length"
            )
        if (
            type(expected_chunk_count) is not int
            or not 1 <= expected_chunk_count <= 100_000
        ):
            raise ValueError("expected_chunk_count must be within [1, 100000]")
        _require_sqlite_integer(created_at_ns, "created_at_ns")
        device = self._connection.execute(
            "SELECT tenant_id FROM devices WHERE device_id = ?", (device_id,)
        ).fetchone()
        if device is None or str(device["tenant_id"]) != tenant_id:
            raise PermissionError("device is not registered to the tenant")
        supplied = (
            tenant_id,
            device_id,
            expected_chunk_count,
            sensor_config_hash,
            firmware_version,
            created_at_ns,
        )
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            active = self._authorize_capture_write(
                tenant_id, device_id, session_id, identity
            )
            if (active is None) != (signed_manifest is None):
                raise PermissionError(
                    "signed capture requires an enrolled device credential"
                )
            existing = self._connection.execute(
                "SELECT * FROM capture_sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing is not None:
                session = self._capture_session(existing)
                expected = (
                    session.tenant_id,
                    session.device_id,
                    session.expected_chunk_count,
                    session.sensor_config_hash,
                    session.firmware_version,
                    session.created_at_ns,
                )
                previous = self.capture_attestation(tenant_id, session_id)
                if (
                    expected != supplied
                    or (previous[0] if previous else None) != signed_manifest
                ):
                    raise ValueError(
                        "capture session identifier has conflicting metadata"
                    )
                return session
            if (
                signed_manifest
                and pending_limit
                and self._connection.execute(
                    """
                SELECT 1 FROM (SELECT session_id FROM capture_protection WHERE state='pending'
                    UNION ALL SELECT session_id FROM capture_sessions WHERE status='OPEN')
                LIMIT 1 OFFSET ?""",
                    (pending_limit - 1,),
                ).fetchone()
            ):
                raise BufferError("protection backlog full")
            self._connection.execute(
                """INSERT INTO capture_sessions (
                    session_id, tenant_id, device_id, status, expected_chunk_count,
                    sensor_config_hash, firmware_version, created_at_ns
                ) VALUES (?, ?, ?, 'OPEN', ?, ?, ?, ?)""",
                (
                    session_id,
                    tenant_id,
                    device_id,
                    expected_chunk_count,
                    sensor_config_hash,
                    firmware_version,
                    created_at_ns,
                ),
            )
            if signed_manifest is not None and active is not None:
                manifest = signed_manifest.manifest
                if (
                    (
                        manifest.tenant_id,
                        manifest.device_id,
                        manifest.session_id,
                        manifest.key_epoch,
                    )
                    != (tenant_id, device_id, session_id, active["epoch"])
                    or manifest.sensor_config_hash != sensor_config_hash
                    or manifest.firmware_version != firmware_version
                    or len(manifest.chunks) != expected_chunk_count
                ):
                    raise ValueError("signed manifest does not match capture metadata")
                if int(manifest.observation_to_ns) > time.time_ns() + int(
                    manifest.clock_uncertainty_ns
                ):
                    raise ValueError("signed observations are in the future")
                signed_manifest.verify(str(active["public_key"]))
                prior = self._connection.execute(
                    """SELECT MAX(a.observed_to_ns) AS time_ns,
                              MAX(CASE WHEN a.boot_id = ? THEN a.sequence_end END) AS seq
                       FROM capture_attestations AS a JOIN capture_sessions AS s USING (session_id)
                       WHERE s.device_id = ?""",
                    (manifest.boot_id, device_id),
                ).fetchone()
                if (
                    prior["time_ns"] is not None
                    and int(manifest.observation_from_ns) <= int(prior["time_ns"])
                ) or (
                    prior["seq"] is not None
                    and int(manifest.sequence_start) <= int(prior["seq"])
                ):
                    raise ValueError(
                        "signed capture reuses an earlier time or boot sequence"
                    )
                self._connection.execute(
                    "INSERT INTO capture_attestations VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        session_id,
                        manifest.key_epoch,
                        manifest.boot_id,
                        int(manifest.sequence_end),
                        int(manifest.observation_to_ns),
                        signed_manifest.model_dump_json(by_alias=True),
                    ),
                )
        return self.capture_session(tenant_id, session_id)

    def capture_session(self, tenant_id: str, session_id: str) -> CaptureSession:
        row = self._connection.execute(
            """SELECT capture_sessions.*, COUNT(capture_chunks.chunk_id) AS received_chunk_count
               FROM capture_sessions
               LEFT JOIN capture_chunks USING (session_id)
               WHERE capture_sessions.tenant_id = ? AND session_id = ?
               GROUP BY capture_sessions.session_id""",
            (tenant_id, session_id),
        ).fetchone()
        if row is None:
            raise ValueError("capture session does not exist")
        return self._capture_session(row)

    def store_chunk(
        self,
        tenant_id: str,
        chunk: ObservationChunkV1,
        *,
        identity: Principal | None = None,
    ) -> ChunkStoreResult:
        _require_identifier(tenant_id, "tenant_id")
        _require_identifier(chunk.session_id, "session_id")
        _require_identifier(chunk.chunk_id, "chunk_id")
        for value, name in (
            (chunk.sequence_start, "sequence_start"),
            (chunk.sequence_end, "sequence_end"),
            (chunk.capture_start_ns, "capture_start_ns"),
            (chunk.capture_end_ns, "capture_end_ns"),
        ):
            _require_sqlite_integer(value, name)
        try:
            payload = base64.b64decode(chunk.payload_base64, validate=True)
        except ValueError as error:
            raise ValueError("chunk payload is not valid base64") from error
        if len(payload) > MAX_CHUNK_BYTES:
            raise ValueError("chunk payload exceeds the configured size limit")
        if len(payload) != chunk.compressed_size_bytes:
            raise ValueError("chunk payload size does not match its contract")
        if not hmac.compare_digest(
            hashlib.sha256(payload).hexdigest(), chunk.checksum_sha256
        ):
            raise ValueError("chunk payload checksum does not match its contract")
        contract_json = chunk.to_json()
        contract_digest = hashlib.sha256(contract_json.encode()).hexdigest()
        session = self.capture_session(tenant_id, chunk.session_id)
        self._authorize_capture_write(
            tenant_id, session.device_id, chunk.session_id, identity
        )
        attestation = self.capture_attestation(tenant_id, chunk.session_id)
        if (
            attestation is None
            and identity is not None
            and identity.device_id is not None
        ):
            raise PermissionError("device credential requires a signed capture")
        if attestation is not None and not any(
            entry.chunk_id == chunk.chunk_id and entry.sha256 == chunk_commitment(chunk)
            for entry in attestation[0].manifest.chunks
        ):
            raise ValueError("chunk does not match the signed manifest")
        if (
            chunk.sensor_config_hash != session.sensor_config_hash
            or chunk.firmware_version != session.firmware_version
        ):
            raise ValueError("chunk device metadata does not match the capture session")
        existing = self._connection.execute(
            "SELECT contract_sha256 FROM capture_chunks WHERE session_id = ? AND chunk_id = ?",
            (chunk.session_id, chunk.chunk_id),
        ).fetchone()
        if existing is not None:
            if hmac.compare_digest(str(existing["contract_sha256"]), contract_digest):
                return ChunkStoreResult(session=session, replayed=True)
            raise ValueError(
                "chunk identifier was already stored with a different payload"
            )
        if session.status != "OPEN":
            raise ValueError("capture session no longer accepts chunks")
        if session.received_chunk_count >= session.expected_chunk_count:
            raise ValueError("capture session already contains its expected chunks")
        overlap = self._connection.execute(
            """SELECT 1 FROM capture_chunks
               WHERE session_id = ? AND sequence_end >= ? AND sequence_start <= ?""",
            (chunk.session_id, chunk.sequence_start, chunk.sequence_end),
        ).fetchone()
        if overlap is not None:
            raise ValueError("chunk sequence range overlaps an accepted chunk")
        target = self._chunk_path(tenant_id, chunk.session_id, chunk.chunk_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{secrets.token_hex(8)}.tmp")
        temporary.write_text(contract_json, encoding="utf-8")
        try:
            with self._connection:
                self._connection.execute("BEGIN IMMEDIATE")
                current = self.capture_session(tenant_id, chunk.session_id)
                self._authorize_capture_write(
                    tenant_id, current.device_id, chunk.session_id, identity
                )
                if current.status != "OPEN":
                    raise ValueError("capture session no longer accepts chunks")
                if (
                    self._connection.execute(
                        "SELECT 1 FROM capture_chunks WHERE session_id = ? AND chunk_id = ?",
                        (chunk.session_id, chunk.chunk_id),
                    ).fetchone()
                    is None
                ):
                    if current.received_chunk_count >= current.expected_chunk_count:
                        raise ValueError(
                            "capture session already contains its expected chunks"
                        )
                    if (
                        self._connection.execute(
                            """SELECT 1 FROM capture_chunks
                           WHERE session_id = ? AND sequence_end >= ? AND sequence_start <= ?""",
                            (
                                chunk.session_id,
                                chunk.sequence_start,
                                chunk.sequence_end,
                            ),
                        ).fetchone()
                        is not None
                    ):
                        raise ValueError(
                            "chunk sequence range overlaps an accepted chunk"
                        )
                cursor = self._connection.execute(
                    """INSERT OR IGNORE INTO capture_chunks (
                        session_id, chunk_id, sequence_start, sequence_end,
                        capture_start_ns, capture_end_ns, checksum_sha256,
                        contract_sha256, size_bytes, payload_path, received_at_ns
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        chunk.session_id,
                        chunk.chunk_id,
                        chunk.sequence_start,
                        chunk.sequence_end,
                        chunk.capture_start_ns,
                        chunk.capture_end_ns,
                        chunk.checksum_sha256,
                        contract_digest,
                        len(payload),
                        str(target.relative_to(self.capture_root)),
                        time.time_ns(),
                    ),
                )
                if cursor.rowcount == 0:
                    winner = self._connection.execute(
                        "SELECT contract_sha256 FROM capture_chunks WHERE session_id = ? AND chunk_id = ?",
                        (chunk.session_id, chunk.chunk_id),
                    ).fetchone()
                    if winner is None or not hmac.compare_digest(
                        str(winner["contract_sha256"]), contract_digest
                    ):
                        raise ValueError(
                            "chunk identifier was already stored with a different payload"
                        )
                    replayed_after_race = True
                else:
                    os.replace(temporary, target)
                    replayed_after_race = False
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        temporary.unlink(missing_ok=True)
        return ChunkStoreResult(
            session=self.capture_session(tenant_id, chunk.session_id),
            replayed=replayed_after_race,
        )

    def complete_capture_session(
        self,
        tenant_id: str,
        session_id: str,
        completed_at_ns: int,
        *,
        identity: Principal | None = None,
        pending_limit: int = 0,
    ) -> CaptureSession:
        _require_sqlite_integer(completed_at_ns, "completed_at_ns")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            session = self.capture_session(tenant_id, session_id)
            active = self._authorize_capture_write(
                tenant_id, session.device_id, session_id, identity
            )
            attestation = self.capture_attestation(tenant_id, session_id)
            if active is not None and attestation is None:
                raise PermissionError("device credential requires a signed capture")
            if session.status != "OPEN":
                if (
                    attestation is not None
                    and completed_at_ns != session.completed_at_ns
                ):
                    raise ValueError(
                        "signed completion conflicts with the accepted time"
                    )
                return session
            if (
                attestation
                and pending_limit
                and self._connection.execute(
                    "SELECT 1 FROM capture_protection WHERE state='pending' LIMIT 1 OFFSET ?",
                    (pending_limit - 1,),
                ).fetchone()
            ):
                raise BufferError("protection backlog full")
            if session.received_chunk_count != session.expected_chunk_count:
                raise ValueError("capture session is incomplete")
            rows = self._connection.execute(
                """SELECT chunk_id, sequence_start, sequence_end, capture_start_ns, capture_end_ns
                   FROM capture_chunks WHERE session_id = ? ORDER BY sequence_start""",
                (session_id,),
            ).fetchall()
            if any(
                int(right["sequence_start"]) != int(left["sequence_end"]) + 1
                for left, right in itertools.pairwise(rows)
            ):
                raise ValueError("capture session chunk sequences are not contiguous")
            if attestation is not None:
                manifest = attestation[0].manifest
                if (
                    [row["chunk_id"] for row in rows]
                    != [item.chunk_id for item in manifest.chunks]
                    or rows[0]["sequence_start"] != int(manifest.sequence_start)
                    or rows[-1]["sequence_end"] != int(manifest.sequence_end)
                    or min(row["capture_start_ns"] for row in rows)
                    != int(manifest.observation_from_ns)
                    or max(row["capture_end_ns"] for row in rows)
                    != int(manifest.observation_to_ns)
                    or completed_at_ns != int(manifest.observation_to_ns)
                ):
                    raise ValueError("capture ranges do not match the signed manifest")
            self._connection.execute(
                """UPDATE capture_sessions SET status = 'READY', completed_at_ns = ?
                   WHERE session_id = ? AND tenant_id = ? AND status = 'OPEN' """,
                (completed_at_ns, session_id, tenant_id),
            )
            if attestation is not None:
                self._connection.execute(
                    "INSERT INTO capture_protection(session_id,manifest,accepted_ns) VALUES(?,?,?)",
                    (session_id, attestation[0].sha256, time.time_ns()),
                )
        return self.capture_session(tenant_id, session_id)

    def serving_allowed(self) -> bool:
        if not self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name='recovery_lease'"
        ).fetchone():
            return True
        return bool(
            self._connection.execute(
                "SELECT 1 FROM recovery_lease WHERE id=1 AND deadline>?",
                (time.time_ns(),),
            ).fetchone()
        )

    def protection_status(self, tenant: str, session: str) -> str:
        row = self._connection.execute(
            """SELECT p.state FROM capture_protection p JOIN capture_sessions s USING(session_id)
               WHERE s.tenant_id=? AND s.session_id=?""",
            (tenant, session),
        ).fetchone()
        return str(row[0]) if row else "unknown"

    def protection_receipt(self, session: str, manifest: str) -> dict[str, object]:
        """Fresh challenge. A stored observation alone never returns durable success."""
        db = self._connection
        start = time.time_ns()
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT manifest,state FROM capture_protection WHERE session_id=?""",
                (session,),
            ).fetchone()
            if not row:
                return {"state": "unknown"}
            if row[0] != manifest:
                return {"state": "conflict"}
            health = db.execute("SELECT beat,reason FROM protection_health").fetchone()
            if not health or health[1] or not 0 <= start - health[0] < 10_000_000_000:
                return {"state": "unavailable"}
            if row[1] != "verified":
                issue = db.execute(
                    "SELECT reason FROM protection_retry WHERE session_id=?", (session,)
                ).fetchone()
                return {
                    "state": "conflict" if issue and issue[0] == "review" else "pending"
                }
            db.execute(
                """INSERT INTO protection_checks(session_id,requested) VALUES(?,?)
                ON CONFLICT(session_id) DO UPDATE SET requested=excluded.requested,checked=NULL,receipt=NULL""",
                (session, start),
            )
        end = time.monotonic() + 2
        while time.monotonic() < end:
            time.sleep(0.05)
            reply = db.execute(
                "SELECT checked,receipt,expires FROM protection_checks WHERE session_id=? AND requested>=?",
                (session, start),
            ).fetchone()
            if (
                reply
                and reply[0]
                and start <= reply[0] <= time.time_ns() < reply[2]
                and reply[1]
            ):
                return {
                    "state": "verified",
                    "manifest": manifest,
                    "receipt": reply[1],
                    "checked_ns": str(reply[0]),
                    "expires_ns": str(reply[2]),
                }
        return {"state": "unavailable"}

    last_claim_begin_ns: int = 0

    def claim_capture(self, *, now_ns: int, lease_ns: int) -> CaptureLease | None:
        if now_ns < 0 or lease_ns <= 0:
            raise ValueError("capture lease requires a positive duration")
        with self._connection:
            started = time.monotonic_ns()
            self._connection.execute("BEGIN IMMEDIATE")
            self.last_claim_begin_ns = time.monotonic_ns() - started
            self._connection.execute(
                """UPDATE capture_sessions SET status = 'FAILED'
                   WHERE status = 'PROCESSING' AND session_id IN (
                       SELECT session_id FROM capture_processing
                       WHERE attempts >= ? AND available_at_ns <= ?
                   )""",
                (MAX_CAPTURE_ATTEMPTS, now_ns),
            )
            self._connection.execute(
                """UPDATE capture_processing SET error_code = 'LEASE_EXHAUSTED', token = NULL
                   WHERE token IS NOT NULL AND available_at_ns <= ? AND session_id IN (
                       SELECT session_id FROM capture_sessions WHERE status = 'FAILED'
                   )""",
                (now_ns,),
            )
            row = self._connection.execute(
                """SELECT s.session_id, s.tenant_id, COALESCE(p.attempts, 0) AS attempts
                   FROM capture_sessions AS s LEFT JOIN capture_processing AS p USING (session_id)
                   WHERE s.status IN ('READY', 'PROCESSING')
                     AND COALESCE(p.available_at_ns, 0) <= ?
                   ORDER BY s.completed_at_ns, s.session_id LIMIT 1""",
                (now_ns,),
            ).fetchone()
            if row is None:
                return None
            session_id, tenant_id = str(row["session_id"]), str(row["tenant_id"])
            token = secrets.token_hex(16)
            attempt = int(row["attempts"]) + 1
            self._connection.execute(
                """INSERT INTO capture_processing (session_id, attempts, token, available_at_ns)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(session_id) DO UPDATE SET attempts = excluded.attempts,
                       token = excluded.token, available_at_ns = excluded.available_at_ns""",
                (session_id, attempt, token, now_ns + lease_ns),
            )
            self._connection.execute(
                "UPDATE capture_sessions SET status = 'PROCESSING' WHERE session_id = ?",
                (session_id,),
            )
            return CaptureLease(
                self.capture_session(tenant_id, session_id), token, attempt
            )

    def _owns_capture_lease(self, lease: CaptureLease, now_ns: int) -> bool:
        return (
            self._connection.execute(
                """SELECT 1 FROM capture_processing JOIN capture_sessions USING (session_id)
               WHERE session_id = ? AND token = ? AND available_at_ns > ?
                 AND status = 'PROCESSING'""",
                (lease.session.session_id, lease.token, now_ns),
            ).fetchone()
            is not None
        )

    def fail_capture(
        self, lease: CaptureLease, error_code: str, *, now_ns: int, retry: bool
    ) -> bool:
        session_id = lease.session.session_id
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            if not self._owns_capture_lease(lease, now_ns):
                return False
            retry = retry and lease.attempt < MAX_CAPTURE_ATTEMPTS
            self._connection.execute(
                "UPDATE capture_sessions SET status = ? WHERE session_id = ?",
                ("READY" if retry else "FAILED", session_id),
            )
            self._connection.execute(
                """UPDATE capture_processing SET token = NULL, error_code = ?, available_at_ns = ?
                   WHERE session_id = ?""",
                (
                    error_code,
                    now_ns + (2**lease.attempt * 1_000_000_000 if retry else 0),
                    session_id,
                ),
            )
            return True

    def iter_capture_chunks(
        self, session: CaptureSession
    ) -> Iterator[ObservationChunkV1]:
        root = self.capture_root.resolve()
        for row in self._connection.execute(
            """SELECT * FROM capture_chunks WHERE session_id = ? ORDER BY sequence_start""",
            (session.session_id,),
        ):
            path = (root / str(row["payload_path"])).resolve()
            if not path.is_relative_to(root):
                raise ValueError("chunk payload path escapes the capture root")
            with path.open("rb") as stream:
                raw = stream.read(2 * MAX_CHUNK_BYTES + 1)
            if len(raw) > 2 * MAX_CHUNK_BYTES or not hmac.compare_digest(
                hashlib.sha256(raw).hexdigest(), str(row["contract_sha256"])
            ):
                raise ValueError("stored chunk contract failed integrity verification")
            chunk = ObservationChunkV1.from_json(raw.decode("utf-8"))
            if (
                chunk.session_id != session.session_id
                or chunk.chunk_id != row["chunk_id"]
                or chunk.sequence_start != row["sequence_start"]
                or chunk.sequence_end != row["sequence_end"]
                or chunk.sensor_config_hash != session.sensor_config_hash
                or chunk.firmware_version != session.firmware_version
            ):
                raise ValueError("stored chunk contract does not match its manifest")
            yield chunk

    def capture_processing_error(self, tenant_id: str, session_id: str) -> str | None:
        row = self._connection.execute(
            """SELECT error_code FROM capture_processing JOIN capture_sessions USING (session_id)
               WHERE tenant_id = ? AND session_id = ? AND status = 'FAILED'""",
            (tenant_id, session_id),
        ).fetchone()
        return None if row is None or row[0] is None else str(row[0])

    def get_capture_dataset(
        self, tenant_id: str, session_id: str
    ) -> dict[str, object] | None:
        row = self._capture_dataset_row(tenant_id, session_id)
        if row is None:
            return None
        data = str(row["dataset_json"])
        return {
            "schema": "qvet.capture_dataset/1",
            "schema_version": 1,
            "tile_id": str(row["published_tile_id"]),
            "tile_version": int(row["published_tile_version"]),
            "data_sha256": hashlib.sha256(data.encode("utf-8")).hexdigest(),
            "data": json.loads(data),
        }

    def is_research_capture_tile(self, session_id: str, tile_id: str) -> bool:
        row = self._connection.execute(
            """SELECT 1 FROM capture_processing JOIN capture_sessions USING (session_id)
               WHERE session_id = ? AND published_tile_id = ? AND status = 'PUBLISHED'
                 AND json_type(dataset_json, '$.research_provenance') = 'object'""",
            (session_id, tile_id),
        ).fetchone()
        return row is not None

    def get_capture_dataset_bytes(
        self, tenant_id: str, session_id: str
    ) -> bytes | None:
        row = self._capture_dataset_row(tenant_id, session_id)
        return None if row is None else str(row["dataset_json"]).encode("utf-8")

    def _capture_dataset_row(
        self, tenant_id: str, session_id: str
    ) -> sqlite3.Row | None:
        row: sqlite3.Row | None = self._connection.execute(
            """SELECT dataset_json, published_tile_id, published_tile_version
               FROM capture_processing JOIN capture_sessions USING (session_id)
               WHERE tenant_id = ? AND session_id = ? AND status = 'PUBLISHED'
                 AND dataset_json IS NOT NULL""",
            (tenant_id, session_id),
        ).fetchone()
        return row

    def latest_device_health(
        self, tenant_id: str, device_id: str, *, now_ns: int
    ) -> dict[str, object] | None:
        row = self._connection.execute(
            """SELECT h.report_json, h.observed_at_ns, s.session_id, k.revoked_at_ns
               FROM capture_sessions AS s JOIN capture_health AS h USING (session_id)
               JOIN capture_attestations AS a USING (session_id)
               JOIN device_signing_keys AS k ON k.device_id = s.device_id AND k.epoch = a.epoch
               WHERE s.tenant_id = ? AND s.device_id = ? AND s.status = 'PUBLISHED'
               ORDER BY h.observed_at_ns DESC, s.created_at_ns DESC, s.session_id LIMIT 1""",
            (tenant_id, device_id),
        ).fetchone()
        if row is None:
            return None
        payload: object = json.loads(str(row["report_json"]))
        if not isinstance(payload, dict):
            raise TypeError("invalid stored health report")
        age = now_ns - int(row["observed_at_ns"])
        fresh = 0 <= age < HEALTH_MAX_AGE_NS
        key_active = row["revoked_at_ns"] is None
        return {
            **payload,
            "session_id": str(row["session_id"]),
            "device_id": device_id,
            "freshness": "CURRENT" if fresh else "STALE",
            "key_status": "ACTIVE" if key_active else "REVOKED",
            "advice": payload["advice"] if fresh and key_active else "HOLD",
        }

    def publish_capture_tile(
        self,
        *,
        tenant_id: str,
        session_id: str,
        tile: WorldTileV1,
        world_store: WorldGraphStore,
        processed_at_ns: int,
        lease: CaptureLease | None = None,
        dataset_json: str | None = None,
        health: HealthReport | None = None,
    ) -> CapturePublishResult:
        if type(processed_at_ns) is not int or processed_at_ns < 0:
            raise ValueError("processed_at_ns must be a non-negative integer")
        if (lease is None) != (dataset_json is None):
            raise ValueError("worker publication requires a lease and a dataset")
        if health is not None and lease is None:
            raise ValueError("health publication requires the capture worker lease")
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            if lease is not None and (
                lease.session.session_id != session_id
                or lease.session.tenant_id != tenant_id
                or not self._owns_capture_lease(lease, processed_at_ns)
            ):
                raise CaptureLeaseLost("capture lease is no longer active")
            result = self._publish_capture_tile(
                tenant_id,
                session_id,
                tile,
                world_store,
                processed_at_ns,
                "READY" if lease is None else "PROCESSING",
            )
            if dataset_json is not None:
                self._connection.execute(
                    """UPDATE capture_processing SET token = NULL, dataset_json = ?, error_code = NULL
                       WHERE session_id = ?""",
                    (dataset_json, session_id),
                )
            if health is not None:
                self._connection.execute(
                    """INSERT INTO capture_health(session_id, observed_at_ns, report_json)
                       VALUES (?, ?, ?)""",
                    (session_id, health.observed_at_ns, canonical_json(health.data)),
                )
            return result

    def _publish_capture_tile(
        self,
        tenant_id: str,
        session_id: str,
        tile: WorldTileV1,
        world_store: WorldGraphStore,
        processed_at_ns: int,
        expected_status: str,
    ) -> CapturePublishResult:
        session = self.capture_session(tenant_id, session_id)
        if session.status == "PUBLISHED":
            if session.published_tile_id != tile.tile_id:
                raise ValueError("capture session is already bound to another tile")
            try:
                if session.published_tile_version is None:
                    raise ValueError("published capture has no tile version")
                published = world_store.version(
                    tile.tile_id, session.published_tile_version
                )
            except ValueError as error:
                raise RuntimeError(
                    "published capture has no WorldGraph tile"
                ) from error
            return CapturePublishResult(session=session, tile=published, replayed=True)
        if session.status != expected_status:
            raise ValueError("capture session must be complete before publication")
        chunk_ids = tuple(
            str(row["chunk_id"])
            for row in self._connection.execute(
                "SELECT chunk_id FROM capture_chunks WHERE session_id = ? ORDER BY sequence_start",
                (session_id,),
            )
        )
        if tile.input_session_ids != (session_id,):
            raise ValueError(
                "WorldGraph tile session lineage does not match the capture"
            )
        if set(tile.input_chunk_ids) != set(chunk_ids) or len(
            tile.input_chunk_ids
        ) != len(chunk_ids):
            raise ValueError("WorldGraph tile chunk lineage does not match the capture")
        publication: WorldTilePublishResult = world_store.publish(tile)
        published = (
            world_store.first_session_version(tile.tile_id, session_id)
            if publication.replayed
            else publication.tile
        )
        self._connection.execute(
            """UPDATE capture_sessions
               SET status = 'PUBLISHED', processed_at_ns = ?,
                   published_tile_id = ?, published_tile_version = ?
               WHERE session_id = ? AND tenant_id = ?""",
            (
                processed_at_ns,
                published.tile_id,
                published.version,
                session_id,
                tenant_id,
            ),
        )
        self._connection.execute(
            "INSERT OR IGNORE INTO tile_entitlements (tenant_id, tile_id) VALUES (?, ?)",
            (tenant_id, published.tile_id),
        )
        return CapturePublishResult(
            session=self.capture_session(tenant_id, session_id),
            tile=published,
            replayed=publication.replayed,
        )

    def _chunk_path(self, tenant_id: str, session_id: str, chunk_id: str) -> Path:
        for value, name in (
            (tenant_id, "tenant_id"),
            (session_id, "session_id"),
            (chunk_id, "chunk_id"),
        ):
            _require_identifier(value, name)
        return (
            self.capture_root
            / _path_segment(tenant_id)
            / _path_segment(session_id)
            / f"{_path_segment(chunk_id)}.json"
        )

    def _capture_session(self, row: sqlite3.Row) -> CaptureSession:
        keys = frozenset(row.keys())
        received = (
            int(row["received_chunk_count"])
            if "received_chunk_count" in keys
            else int(
                self._connection.execute(
                    "SELECT COUNT(*) FROM capture_chunks WHERE session_id = ?",
                    (str(row["session_id"]),),
                ).fetchone()[0]
            )
        )
        return CaptureSession(
            session_id=str(row["session_id"]),
            tenant_id=str(row["tenant_id"]),
            device_id=str(row["device_id"]),
            status=str(row["status"]),
            expected_chunk_count=int(row["expected_chunk_count"]),
            received_chunk_count=received,
            sensor_config_hash=str(row["sensor_config_hash"]),
            firmware_version=str(row["firmware_version"]),
            created_at_ns=int(row["created_at_ns"]),
            completed_at_ns=None
            if row["completed_at_ns"] is None
            else int(row["completed_at_ns"]),
            processed_at_ns=None
            if row["processed_at_ns"] is None
            else int(row["processed_at_ns"]),
            published_tile_id=None
            if row["published_tile_id"] is None
            else str(row["published_tile_id"]),
            published_tile_version=None
            if row["published_tile_version"] is None
            else int(row["published_tile_version"]),
        )

    def _require_tenant(self, tenant_id: str) -> None:
        if (
            self._connection.execute(
                "SELECT 1 FROM tenants WHERE tenant_id = ?", (tenant_id,)
            ).fetchone()
            is None
        ):
            raise ValueError("tenant does not exist")

    def _initialize_schema(self) -> None:
        with self._connection:
            self._connection.executescript(
                protection_queue.SCHEMA
                + """
                CREATE TABLE IF NOT EXISTS enterprise_metadata (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    schema_version INTEGER NOT NULL
                );
                INSERT OR IGNORE INTO enterprise_metadata (singleton, schema_version)
                VALUES (1, 1);

                CREATE TABLE IF NOT EXISTS tenants (
                    tenant_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    created_at_ns INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS api_keys (
                    key_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
                    label TEXT NOT NULL,
                    role TEXT NOT NULL,
                    scopes_json TEXT NOT NULL,
                    salt BLOB NOT NULL,
                    secret_hash BLOB NOT NULL,
                    created_at_ns INTEGER NOT NULL,
                    revoked_at_ns INTEGER
                );
                CREATE TABLE IF NOT EXISTS tile_entitlements (
                    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
                    tile_id TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, tile_id)
                );
                CREATE TABLE IF NOT EXISTS campaign_ownership (
                    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
                    campaign_id TEXT NOT NULL UNIQUE,
                    PRIMARY KEY (tenant_id, campaign_id)
                );
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
                    registered_at_ns INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS capture_sessions (
                    session_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
                    device_id TEXT NOT NULL REFERENCES devices(device_id),
                    status TEXT NOT NULL,
                    expected_chunk_count INTEGER NOT NULL,
                    sensor_config_hash TEXT NOT NULL,
                    firmware_version TEXT NOT NULL,
                    created_at_ns INTEGER NOT NULL,
                    completed_at_ns INTEGER,
                    processed_at_ns INTEGER,
                    published_tile_id TEXT,
                    published_tile_version INTEGER
                );
                CREATE TABLE IF NOT EXISTS protection_checks(
                  session_id TEXT PRIMARY KEY REFERENCES capture_sessions(session_id),
                  requested INTEGER NOT NULL, checked INTEGER, receipt TEXT, expires INTEGER);
                CREATE TABLE IF NOT EXISTS capture_protection (
                    session_id TEXT PRIMARY KEY REFERENCES capture_sessions(session_id),
                    manifest TEXT NOT NULL, accepted_ns INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending',
                    generation TEXT, verified_ns INTEGER
                );
                CREATE INDEX IF NOT EXISTS protection_queue
                    ON capture_protection(state,accepted_ns);
                CREATE TABLE IF NOT EXISTS device_signing_keys (
                    device_id TEXT NOT NULL REFERENCES devices(device_id),
                    epoch INTEGER NOT NULL,
                    public_key TEXT NOT NULL UNIQUE,
                    enrolled_at_ns INTEGER NOT NULL,
                    revoked_at_ns INTEGER,
                    source TEXT NOT NULL CHECK (source IN ('fixture', 'operational')),
                    PRIMARY KEY (device_id, epoch)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS active_device_signing_key
                ON device_signing_keys(device_id) WHERE revoked_at_ns IS NULL;
                CREATE TABLE IF NOT EXISTS device_api_keys (
                    key_id TEXT PRIMARY KEY REFERENCES api_keys(key_id),
                    device_id TEXT NOT NULL,
                    epoch INTEGER NOT NULL,
                    FOREIGN KEY (device_id, epoch) REFERENCES device_signing_keys(device_id, epoch)
                );
                CREATE TABLE IF NOT EXISTS capture_attestations (
                    session_id TEXT PRIMARY KEY REFERENCES capture_sessions(session_id),
                    epoch INTEGER NOT NULL,
                    boot_id TEXT NOT NULL,
                    sequence_end INTEGER NOT NULL,
                    observed_to_ns INTEGER NOT NULL,
                    envelope_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS captures_by_device ON capture_sessions(device_id);
                CREATE TABLE IF NOT EXISTS capture_chunks (
                    session_id TEXT NOT NULL REFERENCES capture_sessions(session_id),
                    chunk_id TEXT NOT NULL,
                    sequence_start INTEGER NOT NULL,
                    sequence_end INTEGER NOT NULL,
                    capture_start_ns INTEGER NOT NULL,
                    capture_end_ns INTEGER NOT NULL,
                    checksum_sha256 TEXT NOT NULL,
                    contract_sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    payload_path TEXT NOT NULL,
                    received_at_ns INTEGER NOT NULL,
                    PRIMARY KEY (session_id, chunk_id)
                );
                CREATE INDEX IF NOT EXISTS capture_sessions_tenant_status
                ON capture_sessions (tenant_id, status, created_at_ns);
                CREATE INDEX IF NOT EXISTS capture_sessions_processing_order
                ON capture_sessions (status, completed_at_ns, session_id);
                CREATE TABLE IF NOT EXISTS capture_processing (
                    session_id TEXT PRIMARY KEY REFERENCES capture_sessions(session_id),
                    attempts INTEGER NOT NULL,
                    token TEXT,
                    available_at_ns INTEGER NOT NULL,
                    error_code TEXT,
                    dataset_json TEXT
                );
                CREATE TABLE IF NOT EXISTS capture_health (
                    session_id TEXT PRIMARY KEY REFERENCES capture_sessions(session_id),
                    observed_at_ns INTEGER NOT NULL,
                    report_json TEXT NOT NULL
                );
                """
            )
            row = self._connection.execute(
                "SELECT schema_version FROM enterprise_metadata WHERE singleton = 1"
            ).fetchone()
            if row is None or int(row["schema_version"]) != ENTERPRISE_SCHEMA_VERSION:
                raise RuntimeError("unsupported enterprise database version")


def _require_identifier(value: str, name: str) -> None:
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise ValueError(f"{name} contains unsupported characters or length")


def _require_sqlite_integer(value: int, name: str) -> None:
    if type(value) is not int or not 0 <= value <= SQLITE_MAX_INTEGER:
        raise ValueError(f"{name} must be a non-negative signed 64-bit integer")


class CaptureLeaseLost(ValueError):
    """The processing worker no longer owns the capture."""


def _path_segment(value: str) -> str:
    if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value) and not re.fullmatch(
        r"con|prn|aux|nul|(?:com|lpt)[0-9]", value
    ):
        return value
    return "~" + hashlib.sha256(value.encode("ascii")).hexdigest()


def _parse_token(token: str) -> tuple[str, str]:
    if not token.startswith("qvet_") or "." not in token:
        raise PermissionError("invalid API credential")
    key_id, secret = token[5:].split(".", 1)
    if re.fullmatch(r"[0-9a-f]{24}", key_id) is None or len(secret) < 32:
        raise PermissionError("invalid API credential")
    return key_id, secret
