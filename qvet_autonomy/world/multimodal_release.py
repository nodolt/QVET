"""Digest-pinned research releases isolated from WorldGraph commercial inventory."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

SCHEMA = "qvet.worldgraph.multimodal_research/1"
PAYLOADS = ("sources.json", "frames.parquet", "points.parquet", "tracks.parquet")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_manifest(directory: Path, metadata: dict[str, object]) -> str:
    manifest = {
        **metadata,
        "schema": SCHEMA,
        "evidence_class": "public_recorded_research",
        "status": "shadow",
        "reward_eligible": False,
        "artifacts": {name: sha256_file(directory / name) for name in PAYLOADS},
    }
    raw = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    with (directory / "release.json").open("xb") as stream:
        stream.write(raw)
    return hashlib.sha256(raw).hexdigest()


def verify_release(directory: Path, expected_sha256: str) -> dict[str, object]:
    with (directory / "release.json").open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("research release manifest hash mismatch")
    value: object = json.loads(raw)
    if (
        not isinstance(value, dict)
        or value.get("schema") != SCHEMA
        or value.get("status") != "shadow"
        or value.get("reward_eligible") is not False
        or value.get("evidence_class") != "public_recorded_research"
    ):
        raise ValueError("unsupported research release")
    manifest: dict[str, object] = value
    hashes = manifest.get("artifacts")
    if not isinstance(hashes, dict) or set(hashes) != set(PAYLOADS):
        raise ValueError("invalid research artifact inventory")
    for name in PAYLOADS:
        path = directory / name
        digest = hashes[name]
        if (
            not isinstance(digest, str)
            or not _SHA256.fullmatch(digest)
            or path.is_symlink()
            or sha256_file(path) != digest
        ):
            raise ValueError(f"research artifact failed integrity check: {name}")
    return manifest
