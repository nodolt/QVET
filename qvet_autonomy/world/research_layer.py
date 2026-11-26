"""Immutable, out-of-band WorldGraph research derivatives. No catalog writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue, serialize_value

SCHEMA = "qvet.worldgraph.perception_research/1"
_LAYER = "perception-layer.json"
_LIMIT = 8 * 1024**2
_HEX = re.compile(r"[a-f0-9]{64}")


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("research evidence exceeds size limit")
    return data


def write_layer(
    directory: Path, report: Mapping[str, object], *, source_sha256: str
) -> str:
    if _HEX.fullmatch(source_sha256) is None:
        raise ValueError("invalid input manifest digest")
    envelope = {
        **report,
        "schema": SCHEMA,
        "status": "shadow",
        "evidence_class": "public_recorded_research",
        "input_manifest_sha256": source_sha256,
    }
    data = json.dumps(
        serialize_value(envelope),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    if len(data) > _LIMIT:
        raise ValueError("research layer exceeds size limit")
    digest = hashlib.sha256(data).hexdigest()
    with (directory / _LAYER).open("xb") as stream:
        stream.write(data)
    with (directory / "perception-layer.sha256").open("x", encoding="ascii") as stream:
        stream.write(digest + "\n")
    return digest


def read_layer(
    directory: Path, *, expected_sha256: str | None = None
) -> dict[str, JsonValue]:
    reported_digest = (
        _read(directory / "perception-layer.sha256", 80).decode("ascii").strip()
    )
    data = _read(directory / _LAYER, _LIMIT)
    if hashlib.sha256(data).hexdigest() != reported_digest or (
        expected_sha256 is not None and reported_digest != expected_sha256
    ):
        raise ValueError("research layer digest does not match")

    def reject_constant(token: str) -> None:
        raise ValueError(f"non-finite research evidence: {token}")

    value = serialize_value(json.loads(data, parse_constant=reject_constant))
    if not isinstance(value, dict):
        raise TypeError("research derivative must be a JSON object")
    source_digest = value.get("input_manifest_sha256")
    if (
        value.get("schema") != SCHEMA
        or value.get("status") != "shadow"
        or value.get("evidence_class") != "public_recorded_research"
        or not isinstance(source_digest, str)
        or _HEX.fullmatch(source_digest) is None
        or not isinstance(value.get("registration"), list)
        or not isinstance(value.get("tracks"), list)
    ):
        raise ValueError("unsupported research derivative contract")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    report = read_layer(args.directory, expected_sha256=args.expected_sha256)
    if args.sample:
        tracks, registration = report["tracks"], report["registration"]
        assert isinstance(tracks, list) and isinstance(registration, list)
        report["track_points"] = len(tracks)
        report["registration_pairs"] = len(registration)
        report["tracks"] = tracks[:2]
        report["registration"] = registration[:1]
    print(json.dumps(report, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
