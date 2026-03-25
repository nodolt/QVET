from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from qvet_demo.telemetry.solana_attestation import (
    audit_commitment_artifact,
    canonical_json,
    compute_sha256_hex,
)


class SolanaAttestationTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture_path = Path(__file__).parent / "fixtures" / "commitment-vectors.json"
        self.vectors: dict[str, dict[str, Any]] = json.loads(
            fixture_path.read_text(encoding="utf-8")
        )

    def test_python_serialization_matches_typescript_vectors(self) -> None:
        for vector in self.vectors.values():
            encoded = canonical_json(vector["payload"])
            self.assertEqual(encoded, vector["canonical"])
            self.assertEqual(compute_sha256_hex(encoded), vector["sha256"])

    def test_audit_detects_tampered_payload(self) -> None:
        state = self.vectors["state"]
        artifact = {
            "statePayload": state["payload"],
            "stateRoot": state["sha256"],
            "actionPayload": self.vectors["action"]["payload"],
            "actionDigest": self.vectors["action"]["sha256"],
            "telemetryPayload": self.vectors["telemetry"]["payload"],
            "telemetryDigest": self.vectors["telemetry"]["sha256"],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "epoch.json"
            path.write_text(json.dumps(artifact), encoding="utf-8")
            self.assertTrue(audit_commitment_artifact(path).verified)

            artifact["statePayload"]["activePhaseIndex"] = 7
            path.write_text(json.dumps(artifact), encoding="utf-8")
            result = audit_commitment_artifact(path)
            self.assertFalse(result.verified)
            self.assertIn("stateRoot", result.mismatches)


if __name__ == "__main__":
    unittest.main()
