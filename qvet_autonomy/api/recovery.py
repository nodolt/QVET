"""Offline snapshot of a drained Autonomy service. The caller owns writer exclusion."""

from __future__ import annotations

import json
import shutil
import sqlite3
import time
from contextlib import ExitStack, closing
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from qvet_autonomy.api.app import ApiSettings

DATABASES = ("enterprise.sqlite3", "workflow.sqlite3", "worldgraph.sqlite3")


class Snapshot(NamedTuple):
    sha256: str
    objects: int
    size_bytes: int


def settings_at(root: Path) -> ApiSettings:
    return ApiSettings(
        root / DATABASES[0], root / DATABASES[1], root / DATABASES[2], root / "chunks"
    )


def _hash(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _check(root: Path) -> dict[str, str]:
    """Validate SQLite structure, referenced payloads and embedded release bytes."""
    hashes = {}
    for name in DATABASES:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing database")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if (
                db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ValueError("invalid SQLite snapshot")
            if name == DATABASES[0]:
                for relative, expected in db.execute(
                    "SELECT payload_path,contract_sha256 FROM capture_chunks"
                ):
                    chunk = _chunk(root / "chunks", relative)
                    if not chunk.is_file() or _hash(chunk) != expected:
                        raise ValueError("capture object integrity mismatch")
                    hashes[chunk.relative_to(root).as_posix()] = expected
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='corridor_releases'"
                ).fetchone():
                    for raw, data, expected in db.execute(
                        "SELECT manifest_json,artifact,artifact_sha256 FROM corridor_releases"
                    ):
                        if (
                            sha256(data).hexdigest() != expected
                            or json.loads(raw)["artifact_sha256"] != expected
                        ):
                            raise ValueError("corridor artifact integrity mismatch")
        hashes[name] = _hash(path)
    return hashes


def _chunk(root: Path, relative: str) -> Path:
    path = root / relative
    if (
        not relative
        or Path(relative).is_absolute()
        or path.resolve() != path
        or not path.is_relative_to(root)
        or path == root
    ):
        raise ValueError("unexpected capture path")
    return path


def _copy(settings: ApiSettings, destination: Path) -> Snapshot:
    """Require stopped API, worker and reconciliation writers for the whole call."""
    destination = destination.resolve()
    destination.mkdir(mode=0o700)
    for source, name in zip(
        (
            settings.enterprise_database_path,
            settings.workflow_database_path,
            settings.worldgraph_database_path,
        ),
        DATABASES,
        strict=True,
    ):
        with (
            closing(
                sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
            ) as live,
            closing(sqlite3.connect(destination / name)) as copy,
        ):
            live.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")
    (destination / "chunks").mkdir()
    with closing(
        sqlite3.connect((destination / DATABASES[0]).as_uri() + "?mode=ro", uri=True)
    ) as db:
        for (relative,) in db.execute("SELECT payload_path FROM capture_chunks"):
            target = _chunk(destination / "chunks", relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_chunk(settings.capture_root.resolve(), relative), target)
    hashes = _check(destination)
    raw = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    (destination / "manifest.json").write_bytes(raw)
    return Snapshot(
        sha256(raw).hexdigest(),
        len(hashes),
        sum((destination / n).stat().st_size for n in hashes),
    )


def verify(source: Path, trusted_sha256: str) -> dict[str, str]:
    """Check the exact generation against the externally retained digest."""
    source = source.resolve()
    raw = (source / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != trusted_sha256:
        raise ValueError("backup manifest pin mismatch")
    hashes = json.loads(raw)
    if not isinstance(hashes, dict) or not set(DATABASES) <= hashes.keys():
        raise ValueError("invalid snapshot inventory")
    for name, expected in hashes.items():
        path = source / name
        if (
            path.resolve() != path
            or not path.is_relative_to(source)
            or (name not in DATABASES and not name.startswith("chunks/"))
            or not path.is_file()
            or _hash(path) != expected
        ):
            raise ValueError("backup component mismatch")
    actual = {
        p.relative_to(source).as_posix()
        for p in source.rglob("*")
        if p.is_file() or p.is_symlink()
    }
    if actual != set(hashes) | {"manifest.json"}:
        raise ValueError("unexpected snapshot component")
    return hashes


def snapshot(settings: ApiSettings, destination: Path) -> Snapshot:
    """Drain first. Fail on a busy store and exclude commits across the full copy."""
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("generation already exists")
    with ExitStack() as stack:
        for source in (
            settings.enterprise_database_path,
            settings.workflow_database_path,
            settings.worldgraph_database_path,
        ):
            guard = stack.enter_context(
                closing(
                    sqlite3.connect(
                        source.resolve().as_uri() + "?mode=rw", uri=True, timeout=0
                    )
                )
            )
            guard.execute("BEGIN IMMEDIATE")
        temp = stack.enter_context(TemporaryDirectory(dir=destination.parent))
        pending = Path(temp) / "generation"
        result = _copy(settings, pending)
        verify(pending, result.sha256)
        pending.rename(destination)
        return result


def authority(path: Path, *, restrictions: bool = False) -> str:
    """Pin the latest access decisions separately. Divergence requires reconciliation."""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        rows = []
        for table, columns in (
            (
                "api_keys",
                "key_id,tenant_id,role,scopes_json,revoked_at_ns,hex(secret_hash)",
            ),
            ("device_signing_keys", "*"),
            ("device_api_keys", "*"),
            ("tile_entitlements", "*"),
            ("corridor_releases", "release_id,version,withdrawn"),
        ):
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                condition = (
                    " WHERE withdrawn!=0"
                    if restrictions and table == "corridor_releases"
                    else ""
                )
                if (
                    condition
                    and not db.execute(
                        "SELECT 1 FROM corridor_releases WHERE withdrawn!=0"
                    ).fetchone()
                ):
                    continue
                rows.append(
                    (
                        table,
                        sorted(
                            map(
                                repr,
                                db.execute(f"SELECT {columns} FROM {table}{condition}"),
                            )
                        ),
                    )
                )
        return sha256(json.dumps(rows).encode()).hexdigest()


def restore(
    source: Path,
    destination: Path,
    trusted_sha256: str,
    *,
    current_authority: str | None = None,
    checkpoint: tuple[str, int, str] | None = None,
    deleted_sessions: frozenset[str] = frozenset(),
    serving_until_ns: int | None = None,
) -> ApiSettings:
    """Stage and verify before promotion. Supply current external controls for service use."""
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("restore requires an unused path")
    hashes = verify(source, trusted_sha256)
    with TemporaryDirectory(dir=destination.parent) as folder:
        temp = Path(folder).resolve() / "restore"
        temp.mkdir(mode=0o700)
        (temp / "chunks").mkdir()
        for name in hashes:
            target = temp / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
        if _check(temp) != hashes:
            raise ValueError("restored inventory mismatch")
        dbpath = temp / DATABASES[0]
        with closing(
            sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)
        ) as auth_db:
            if (
                current_authority is None
                and auth_db.execute("SELECT 1 FROM api_keys LIMIT 1").fetchone()
            ):
                raise ValueError("current external authority required")
        if current_authority is not None and authority(dbpath) != current_authority:
            raise ValueError("stale authority, quarantine restore")
        with closing(sqlite3.connect(dbpath.as_uri() + "?mode=ro", uri=True)) as db:
            if checkpoint is not None:
                release, version, expected = checkpoint
                if db.execute(
                    "SELECT artifact_sha256 FROM corridor_releases WHERE release_id=? AND version=?",
                    (release, version),
                ).fetchone() != (expected,):
                    raise ValueError("stale buyer checkpoint")
            if any(
                db.execute(
                    "SELECT 1 FROM capture_sessions WHERE session_id=?", (s,)
                ).fetchone()
                for s in deleted_sessions
            ):
                raise ValueError("deletion conflict, quarantine restore")
        if serving_until_ns is not None:
            with closing(sqlite3.connect(dbpath)) as local, local:
                local.execute(
                    "CREATE TABLE IF NOT EXISTS recovery_lease(id INTEGER PRIMARY KEY CHECK(id=1),deadline INTEGER NOT NULL)"
                )
                local.execute(
                    "INSERT OR REPLACE INTO recovery_lease VALUES(1,?)",
                    (serving_until_ns,),
                )
            if time.time_ns() >= serving_until_ns:
                raise ValueError("authority expired before promotion")
        temp.rename(destination)
    return settings_at(destination)
