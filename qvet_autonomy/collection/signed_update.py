"""Host reference for authenticated firmware and model release activation."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from qvet_autonomy.api.device_proof import Digest, Identifier, verify_signature
from qvet_autonomy.contracts._base import canonical_json, serialize_value

Profile = Literal["radar", "radar_lidar"]
Kind = Literal["firmware", "model"]
MAX_ARTIFACT_BYTES = 64 * 1024**2
_DOMAIN = b"qvet.edge_update/1\x00"


class UpdateManifest(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, populate_by_name=True
    )
    schema_id: Literal["qvet.edge_update/1"] = Field(alias="schema")
    key_id: Identifier
    profile: Profile
    kind: Kind
    release: Annotated[int, Field(ge=1, le=2**63 - 1)]
    artifact_bytes: Annotated[int, Field(ge=1, le=MAX_ARTIFACT_BYTES)]
    artifact_sha256: Digest

    def signing_bytes(self) -> bytes:
        return (
            _DOMAIN
            + canonical_json(serialize_value(self.model_dump(by_alias=True))).encode()
        )


class SignedUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    manifest: UpdateManifest
    signature: Annotated[str, Field(min_length=64, max_length=88)]

    def verify(
        self, artifact: bytes, profile: Profile, trusted: Mapping[str, str]
    ) -> None:
        key = trusted.get(self.manifest.key_id)
        if key is None or self.manifest.profile != profile:
            raise PermissionError(
                "untrusted release key or incompatible hardware profile"
            )
        verify_signature(key, self.signature, self.manifest.signing_bytes())
        if (
            len(artifact) != self.manifest.artifact_bytes
            or hashlib.sha256(artifact).hexdigest() != self.manifest.artifact_sha256
        ):
            raise ValueError("update artifact does not match its signed commitment")


class UpdateStore:
    def __init__(self, database: Path, profile: Profile) -> None:
        self._database = database
        self._profile = profile
        with closing(self._connect()) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS releases (
                    profile TEXT NOT NULL, kind TEXT NOT NULL, release INTEGER NOT NULL,
                    signed TEXT NOT NULL, artifact BLOB NOT NULL, PRIMARY KEY(profile, kind)
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self._database)
        db.execute("PRAGMA synchronous=FULL")
        return db

    def activate(
        self, signed: SignedUpdate, artifact: bytes, trusted: Mapping[str, str]
    ) -> int:
        signed.verify(artifact, self._profile, trusted)
        manifest = signed.manifest
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                """INSERT INTO releases(profile, kind, release, signed, artifact) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(profile, kind) DO UPDATE SET
                    release=excluded.release, signed=excluded.signed, artifact=excluded.artifact
                WHERE excluded.release > releases.release""",
                (
                    self._profile,
                    manifest.kind,
                    manifest.release,
                    signed.model_dump_json(by_alias=True),
                    artifact,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError(
                    "update does not advance the installed release counter"
                )
        return manifest.release

    def load(
        self, kind: Kind, trusted: Mapping[str, str]
    ) -> tuple[SignedUpdate, bytes] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                """SELECT release, signed, artifact FROM releases
                WHERE profile=? AND kind=? AND length(artifact) <= ? AND length(signed) <= 4096""",
                (self._profile, kind, MAX_ARTIFACT_BYTES),
            ).fetchone()
        if row is None:
            return None
        release, serialized, artifact = row
        signed = SignedUpdate.model_validate_json(serialized)
        if signed.manifest.release != release or signed.manifest.kind != kind:
            raise ValueError(
                "stored release metadata does not match the signed manifest"
            )
        signed.verify(artifact, self._profile, trusted)
        return signed, artifact
