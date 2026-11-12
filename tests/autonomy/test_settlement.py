from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.rewards.quoter import write_reward_quote

ROOT = Path(__file__).resolve().parents[2]
RECEIPT_SCHEMA = ROOT / "schemas" / "autonomy" / "qvet.settlement_receipt.v1.json"


class SettlementCliTests(unittest.TestCase):
    def test_mock_settlement_is_deterministic_and_schema_valid(self) -> None:
        quote = RewardQuoteV1(
            reward_quote_id="q" * 32,
            contribution_id="c" * 32,
            mission_id="mission-001",
            session_id="session-001",
            chunk_ids=("chunk-001",),
            currency="USDC",
            coverage_score=1.0,
            freshness_multiplier=1.0,
            quality_score=1.0,
            amount_atomic=2_500_000,
            pricing_version="reward/1.0.0",
            created_at_ns=1_800_000_000_000_000_000,
            expires_at_ns=1_800_003_600_000_000_000,
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            quote_path = root / "quote.json"
            first_path = root / "first.json"
            second_path = root / "second.json"
            write_reward_quote(quote, quote_path)

            first = self._settle(quote_path, first_path)
            second = self._settle(
                quote_path,
                second_path,
                "--keypair",
                "offline-settlement-authority.json",
                "--rpc",
                "mock://localnet",
            )

            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            first_payload = json.loads(first_path.read_text(encoding="utf-8"))
            second_payload = json.loads(second_path.read_text(encoding="utf-8"))
            self.assertEqual(first_payload, second_payload)
            self.assertEqual(first_payload["amount_atomic"], 2_500_000)
            self.assertIs(type(first_payload["amount_atomic"]), int)
            self.assertEqual(first_payload["confirmation_status"], "CONFIRMED")
            self.assertGreater(first_payload["slot"], 0)
            self.assertGreaterEqual(len(first_payload["transaction_signature"]), 80)
            schema = json.loads(RECEIPT_SCHEMA.read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(first_payload)
            rejected = self._settle(
                quote_path, root / "rejected.json", "--rpc", "https://example.invalid"
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse((root / "rejected.json").exists())

    def _settle(
        self, quote_path: Path, output_path: Path, *options: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "qvet_autonomy.cli",
                "settle-reward",
                "--quote",
                str(quote_path),
                "--campaign-id",
                "campaign-001",
                *options,
                "--mock",
                "--output",
                str(output_path),
                "--json",
            ],
            check=False,
            capture_output=True,
            text=True,
        )


if __name__ == "__main__":
    unittest.main()
