from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.maintenance_context import (
    REGISTRY,
    SCHEMA,
    ContextError,
    canonical,
    load_context,
)

ROOT = Path(__file__).resolve().parents[2]


def cli(*arguments: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-B", "-m", "scripts.autonomy_context", *arguments],
        cwd=ROOT,
        capture_output=True,
        timeout=50,
        check=False,
    )


class MaintenanceContextTests(unittest.TestCase):
    def test_task_packet_uses_same_contract_bytes_as_named_resource(self) -> None:
        named = cli("--read-resource", "qvet://subsystems/settlement/contract")
        self.assertEqual(named.returncode, 0, named.stderr.decode())
        task = cli("--subsystem", "settlement")
        self.assertEqual(task.returncode, 0, task.stderr.decode())
        self.assertEqual(named.stdout, task.stdout)
        document = json.loads(task.stdout)
        self.assertEqual(document["id"], "settlement")
        self.assertIn("settlement-recovery", document["profiles"])
        checksum = document.pop("sha256")
        self.assertEqual(
            checksum, hashlib.sha256(canonical(document).encode()).hexdigest()
        )

    def test_only_exact_resource_ids_are_readable(self) -> None:
        for identifier in (
            "file:///AGENTS.md",
            "qvet://subsystems/settlement/%63ontract",
            "qvet://subsystems/settlement/../contract",
            "qvet://subsystems/settlement/contract?file=.env",
        ):
            with self.subTest(identifier=identifier):
                result = cli("--read-resource", identifier)
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"Unknown context resource", result.stderr)
                self.assertEqual(result.stdout, b"")

    def test_profiles_reject_unreviewed_commands(self) -> None:
        result = cli("--verify-profile", "python -m unrelated")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"Unknown verification profile", result.stderr)

    def test_isolated_checkout_detects_contract_and_source_drift(self) -> None:
        original = load_context(ROOT)
        paths = {REGISTRY, SCHEMA}
        contracts = [uri for uri in original.resources if uri.endswith("/contract")]
        for uri in contracts:
            paths.update(json.loads(original.read(uri))["references_sha256"])
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory)
            for name in paths:
                destination = copy / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, destination)
            self.assertEqual(load_context(copy).resources, original.resources)
            test = copy / "tests/autonomy/test_corridor_change.py"
            raw_test = test.read_bytes()
            test.write_bytes(raw_test + b"\n")
            updated = load_context(copy)
            uri = "qvet://subsystems/sensor-replay/contract"
            self.assertNotEqual(original.read(uri), updated.read(uri))
            self.assertEqual(
                original.read("qvet://subsystems/settlement/contract"),
                updated.read("qvet://subsystems/settlement/contract"),
            )
            test.write_bytes(
                raw_test.replace(
                    b"test_revisit_with_stale_and_occluded_evidence_does_not_replace_prior",
                    b"test_renamed_in_copy",
                    1,
                )
            )
            with self.assertRaisesRegex(ContextError, "Missing maintenance test"):
                load_context(copy)
            test.write_bytes(raw_test)
            registry = copy / REGISTRY
            payload = json.loads(registry.read_bytes())
            deep = next(
                row for row in payload["subsystems"] if row["id"] == "sensor-replay"
            )
            deep["invariants"][0]["profile"] = "unknown-profile"
            registry.write_text(canonical(payload), encoding="utf-8")
            with self.assertRaisesRegex(ContextError, "Unresolved maintenance profile"):
                load_context(copy)
            deep["invariants"][0]["profile"] = "sensor-evidence"
            deep["schemas"].append("schemas/autonomy/missing.json")
            registry.write_text(canonical(payload), encoding="utf-8")
            with self.assertRaisesRegex(
                ContextError, "Unreadable maintenance reference"
            ):
                load_context(copy)
            shutil.copyfile(ROOT / REGISTRY, registry)
            payload = json.loads(registry.read_bytes())
            traffic = next(
                row for row in payload["subsystems"] if row["id"] == "traffic"
            )
            self.assertEqual(traffic["docs"], ["docs/legacy/TRAFFIC.md"])
            traffic["docs"] = ["docs/marketing/BRAND_AND_CONTENT.md"]
            registry.write_text(canonical(payload), encoding="utf-8")
            with self.assertRaisesRegex(ContextError, "Invalid documentation"):
                load_context(copy)
            shutil.copyfile(ROOT / REGISTRY, registry)
            fixture = copy / "tests/fixtures/radar_packets_raw.bin"
            fixture.write_bytes(fixture.read_bytes() + b"\x00")
            with self.assertRaisesRegex(
                ContextError, "Maintenance fixture digest mismatch"
            ):
                load_context(copy)
            shutil.copyfile(ROOT / "tests/fixtures/radar_packets_raw.bin", fixture)
            schema_path = copy / SCHEMA
            schema = json.loads(schema_path.read_bytes())
            schema["$ref"] = "https://example.invalid/unavailable.schema.json"
            schema_path.write_text(canonical(schema), encoding="utf-8")
            with self.assertRaisesRegex(
                ContextError, "Unresolved offline maintenance schema reference"
            ):
                load_context(copy)
