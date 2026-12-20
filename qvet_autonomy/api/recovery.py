"""Offline snapshot of a drained Autonomy service. The caller owns writer exclusion."""

from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from hashlib import file_digest, sha256
from pathlib import Path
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


def snapshot(settings: ApiSettings, destination: Path) -> Snapshot:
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


def restore(source: Path, destination: Path, trusted_sha256: str) -> ApiSettings:
    """Rebuild in a new directory only. Supply a manifest pin held outside the backup."""
    source = source.resolve()
    raw = (source / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != trusted_sha256:
        raise ValueError("backup manifest pin mismatch")
    hashes = json.loads(raw)
    if not isinstance(hashes, dict) or not set(DATABASES) <= hashes.keys():
        raise ValueError("invalid snapshot inventory")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError("restore requires an unused path")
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
    destination.mkdir(mode=0o700)
    (destination / "chunks").mkdir()
    for name in hashes:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    if _check(destination) != hashes:
        raise ValueError("restored inventory mismatch")
    return settings_at(destination)
