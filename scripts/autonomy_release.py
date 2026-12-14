"""Build or verify a portable QVET Autonomy evidence package."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import cast

DATA_FILES = frozenset(
    {
        "README.txt",
        "verify-release.py",
        "capture.mcap",
        "demo-bundle.json",
        "demo-proof.json",
        "qvet_marketplace.json",
        "corridor.geojson",
        "corridor-manifest.json",
        "local-validator-evidence.json",
    }
)
MANIFEST = "release-manifest.json"
MAX_UNPACKED_BYTES = 32 * 1024 * 1024
QUICK_START = """QVET Autonomy evidence bundle

Run with the Python standard library:
    python verify-release.py verify QVET-Autonomy-1.6.0-candidate.zip

Verify the archive SHA-256 against the accompanying checksum from the same trusted source.
Open corridor.geojson in a GIS viewer to inspect the synthetic landmark sample.
demo-proof.json binds the canonical browser replay to its capture and quote.
local-validator-evidence.json records an isolated local validator escrow and purchase run
rather than a public-chain transfer. The sample corridor comes from that run. This archive
bundles replay datasets, proof manifests, and IDL interfaces; the source repository includes
the full replay and validator harness.
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()


def _object(raw: object) -> dict[str, object]:
    if not isinstance(raw, dict) or not all(isinstance(key, str) for key in raw):
        raise ValueError("Invalid release document")
    return cast(dict[str, object], raw)


def verify(path: Path) -> dict[str, object]:
    if path.stat().st_size > MAX_UNPACKED_BYTES + 1024 * 1024:
        raise ValueError("Unexpected release archive inventory or size")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        expected = DATA_FILES | {MANIFEST}
        if (
            len(entries) != len(expected)
            or {entry.filename for entry in entries} != expected
            or sum(entry.file_size for entry in entries) > MAX_UNPACKED_BYTES
            or any(
                stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
                for entry in entries
            )
        ):
            raise ValueError("Unexpected release archive inventory or size")
        data = {name: archive.read(name) for name in expected}
    manifest = _object(json.loads(data[MANIFEST]))
    assets = _object(manifest.get("assets"))
    if manifest.get("schema") != "qvet.autonomy_release/1" or set(assets) != DATA_FILES:
        raise ValueError("Invalid release manifest")
    for name in DATA_FILES:
        if assets[name] != {"bytes": len(data[name]), "sha256": _sha(data[name])}:
            raise ValueError(f"Checksum or length mismatch: {name}")

    bundle = _object(json.loads(data["demo-bundle.json"]))
    proof = _object(json.loads(data["demo-proof.json"]))
    corridor = _object(json.loads(data["corridor-manifest.json"]))
    evidence = _object(json.loads(data["local-validator-evidence.json"]))
    idl = _object(json.loads(data["qvet_marketplace.json"]))
    reward = _object(bundle["mission_and_reward"])
    quote = _object(reward["reward_quote"])
    session = _object(bundle["session_metadata"])
    bundle_digest = bundle["bundle_payload_sha256"]
    if not isinstance(bundle_digest, str) or not re.fullmatch(
        r"[0-9a-f]{64}", bundle_digest
    ):
        raise ValueError("Invalid browser payload digest")
    digest_field = b'"bundle_payload_sha256":"' + bundle_digest.encode() + b'",'
    raw_bundle = data["demo-bundle.json"].strip()
    if raw_bundle.count(digest_field) != 1:
        raise ValueError("Unexpected canonical browser bundle encoding")
    amounts = _object(proof["amounts"])
    split = tuple(
        amounts[name]
        for name in (
            "gross_reward_atomic",
            "contributor_payout_atomic",
            "treasury_fee_atomic",
        )
    )
    gross, payout, fee = split
    if not (
        isinstance(gross, int) and isinstance(payout, int) and isinstance(fee, int)
    ):
        raise TypeError("Invalid proof amount types")
    if (
        proof.get("mode") != "deterministic_browser_fixture"
        or proof.get("capture_sha256") != _sha(data["capture.mcap"])
        or proof.get("capture_sha256") != session.get("mcap_sha256")
        or bundle_digest != _sha(raw_bundle.replace(digest_field, b"", 1))
        or bundle_digest != proof.get("bundle_payload_sha256")
        or proof.get("quote_id") != quote.get("reward_quote_id")
        or proof.get("quote_expires_at_ns") != str(quote.get("expires_at_ns"))
        or proof.get("observation_chunk_ids") != quote.get("chunk_ids")
        or gross != quote.get("amount_atomic")
        or gross <= 0
        or min(payout, fee) < 0
        or gross != payout + fee
        or amounts != reward.get("fee_breakdown")
        or idl.get("address") != proof.get("program")
        or idl.get("address") != evidence.get("program")
        or corridor.get("policy") != "local_test"
        or corridor.get("source") != "fixture"
        or corridor.get("artifact_sha256") != _sha(data["corridor.geojson"])
        or corridor.get("artifact_sha256") != evidence.get("corridor_artifact_sha256")
        or evidence.get("execution_mode") != "local-validator"
        or evidence.get("reconciliation_status") != "FINALIZED"
        or evidence.get("duplicate_claim") != "rejected"
    ):
        raise ValueError(
            "Capture, quote, release, or archived local evidence does not match"
        )
    return {
        "status": "verified",
        "version": manifest["version"],
        "quote_id": proof["quote_id"],
        "corridor_sha256": corridor["artifact_sha256"],
        "evidence": "archived_local_validator",
    }


def _git(*args: str) -> bytes:
    return subprocess.run(
        ("git", "--no-optional-locks", *args),
        check=True,
        stdout=subprocess.PIPE,
        timeout=30,
    ).stdout


def _source_fingerprint() -> str:
    paths = (
        _git(
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "qvet_autonomy",
            "schemas",
            "solana/programs/qvet_marketplace",
            "solana/programs/qvet_device_registry",
            "solana/idl/qvet_marketplace.json",
            "solana/idl/qvet_device_registry.json",
            "solana/Cargo.lock",
            "lib/solana/marketplace",
            "scripts/solana",
            "scripts/autonomy_release.py",
            "scripts/corridor_consumer.py",
            "scripts/corridor_review.py",
            "scripts/reflector_benchmark.py",
            "scripts/reflector_study.py",
            "scripts/replay_target_change_recorded.py",
            "package.json",
            "requirements-autonomy-research.txt",
            "scripts/verify_autonomy_demo.py",
            "scripts/verify_capture_value.py",
            "requirements-autonomy.txt",
            "requirements-autonomy-rust.txt",
            "pnpm-lock.yaml",
            "public/autonomy/demo-bundle.json",
        )
        .decode()
        .split("\0")
    )
    root = Path.cwd().resolve()
    digest = hashlib.sha256()
    for name in sorted(set(paths) - {""}):
        path = Path(name)
        if not path.resolve().is_relative_to(root) or path.is_symlink():
            raise ValueError("Unexpected source path in release inputs")
        digest.update(
            name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest()
        )
    return digest.hexdigest()


def build(path: Path, evidence_dir: Path, version: str, *, candidate: bool) -> None:
    from qvet_autonomy.contracts._base import canonical_json
    from qvet_autonomy.demo.bundle import build_demo_bundle
    from qvet_autonomy.replay.fixture import generate_deterministic_fixture
    from scripts.verify_autonomy_demo import proof_manifest

    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Version must have major.minor.patch form")
    dirty = bool(_git("status", "--porcelain=v1", "--untracked-files=all"))
    if dirty and not candidate:
        raise ValueError("Working tree is dirty; commit changes or pass --candidate")
    sums = path.with_name(path.name + ".sha256")
    if path.exists() or sums.exists():
        raise FileExistsError("Release archive or checksum already exists")
    source = {
        "head": _git("rev-parse", "HEAD").decode().strip(),
        "dirty": dirty,
        "inputs_sha256": _source_fingerprint(),
    }
    data = {
        name: (evidence_dir / name).read_bytes()
        for name in (
            "corridor.geojson",
            "corridor-manifest.json",
            "local-validator-evidence.json",
        )
    }
    data["README.txt"] = QUICK_START.replace(
        "QVET-Autonomy-1.6.0-candidate.zip", path.name
    ).encode()
    data["verify-release.py"] = Path(__file__).read_bytes()
    data["qvet_marketplace.json"] = Path(
        "solana/idl/qvet_marketplace.json"
    ).read_bytes()
    data["demo-bundle.json"] = Path("public/autonomy/demo-bundle.json").read_bytes()
    with tempfile.TemporaryDirectory(prefix="qvet-release-fixture-") as directory:
        capture = Path(directory) / "capture.mcap"
        generate_deterministic_fixture(capture)
        data["capture.mcap"] = capture.read_bytes()
        generated = build_demo_bundle(capture)
        if canonical_json(generated).encode() != data["demo-bundle.json"].strip():
            raise ValueError("Checked-in bundle differs from the release replay")
        data["demo-proof.json"] = _canonical(proof_manifest(generated)) + b"\n"
    if _source_fingerprint() != source["inputs_sha256"]:
        raise ValueError("Release inputs changed during packaging")
    data[MANIFEST] = (
        _canonical(
            {
                "schema": "qvet.autonomy_release/1",
                "version": version,
                "profile": "local_candidate" if candidate else "source_pinned",
                "source": source,
                "assets": {
                    name: {"bytes": len(content), "sha256": _sha(content)}
                    for name, content in data.items()
                },
            }
        )
        + b"\n"
    )
    with tempfile.TemporaryDirectory(prefix="qvet-release-archive-") as directory:
        scratch = Path(directory) / "package.zip"
        with zipfile.ZipFile(scratch, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in sorted(data.items()):
                entry = zipfile.ZipInfo(name)
                entry.external_attr = 0o644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, content)
        verified = verify(scratch)
        archive_bytes = scratch.read_bytes()
        with path.open("xb") as output:
            output.write(archive_bytes)
    archive_digest = _sha(archive_bytes)
    with sums.open("x", encoding="ascii", newline="\n") as checksum:
        checksum.write(f"{archive_digest}  {path.name}\n")
    print(
        json.dumps(
            {
                **verified,
                "archive_sha256": archive_digest,
                "archive_bytes": len(archive_bytes),
                "source": source,
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    reader = modes.add_parser("verify")
    reader.add_argument("archive", type=Path)
    writer = modes.add_parser("build")
    writer.add_argument("archive", type=Path)
    writer.add_argument("--version", required=True)
    writer.add_argument("--evidence-dir", required=True, type=Path)
    writer.add_argument("--candidate", action="store_true")
    args = parser.parse_args()
    if args.command == "verify":
        print(json.dumps(verify(args.archive), sort_keys=True))
    else:
        build(args.archive, args.evidence_dir, args.version, candidate=args.candidate)


if __name__ == "__main__":
    main()
