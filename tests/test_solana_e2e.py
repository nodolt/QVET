from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from qvet_demo.telemetry.solana_attestation import (
    CorridorMerkleLeaf,
    CorridorMerkleTree,
)
from qvet_demo.telemetry.solana_client import (
    MockSolanaLedger,
    SolanaProtocolClient,
)


class SolanaEndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        fixture_path = Path(__file__).parent / "fixtures" / "commitment-vectors.json"
        vectors = json.loads(fixture_path.read_text(encoding="utf-8"))
        self.artifact = {
            "programId": "7tpuVFvxNC5axdj2SQMF1jXoFbJxS2bAXpoMau3h2usF",
            "intersectionId": "QVET-NODE-001",
            "epochIndex": 104,
            "decisionRuleCode": 1,
            "statePayload": vectors["state"]["payload"],
            "stateRoot": vectors["state"]["sha256"],
            "actionPayload": vectors["action"]["payload"],
            "actionDigest": vectors["action"]["sha256"],
            "telemetryPayload": vectors["telemetry"]["payload"],
            "telemetryDigest": vectors["telemetry"]["sha256"],
        }

    def test_mock_registration_commitment_and_onchain_verification_flow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact_path = root / "epoch.json"
            artifact_path.write_text(json.dumps(self.artifact), encoding="utf-8")
            ledger = MockSolanaLedger(root / "mock-ledger.json")
            client = SolanaProtocolClient(
                rpc_url="mock://localnet",
                mock_ledger=ledger,
            )

            registration = client.register_node(
                intersection_id="QVET-NODE-001",
                keypair_path=None,
                stake_amount=2_000_000,
            )
            commitment = client.commit_epoch(
                artifact_path=artifact_path,
                keypair_path=None,
                node_pubkey=registration.node_pubkey,
            )
            verification = client.verify_onchain(
                node_pubkey=registration.node_pubkey,
                epoch_index=104,
                artifact_path=artifact_path,
            )

            self.assertEqual(registration.status, "confirmed")
            self.assertEqual(commitment.status, "confirmed")
            self.assertGreater(registration.slot, 0)
            self.assertGreater(commitment.slot, registration.slot)
            self.assertGreaterEqual(len(registration.signature), 87)
            self.assertTrue(verification.verified)
            self.assertEqual(verification.mismatches, ())
            self.assertEqual(verification.onchain_slot, commitment.slot)

    def test_onchain_verification_rejects_a_tampered_local_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact_path = root / "epoch.json"
            artifact_path.write_text(json.dumps(self.artifact), encoding="utf-8")
            client = SolanaProtocolClient(
                rpc_url="mock://localnet",
                mock_ledger=MockSolanaLedger(root / "mock-ledger.json"),
            )
            registration = client.register_node(
                intersection_id="QVET-NODE-001",
                keypair_path=None,
                stake_amount=2_000_000,
            )
            client.commit_epoch(
                artifact_path=artifact_path,
                keypair_path=None,
                node_pubkey=registration.node_pubkey,
            )

            tampered = dict(self.artifact)
            tampered["stateRoot"] = "00" * 32
            artifact_path.write_text(json.dumps(tampered), encoding="utf-8")
            verification = client.verify_onchain(
                node_pubkey=registration.node_pubkey,
                epoch_index=104,
                artifact_path=artifact_path,
            )

            self.assertFalse(verification.verified)
            self.assertIn("stateRoot", verification.mismatches)

    def test_dry_run_builds_a_transaction_without_mutating_the_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            ledger_path = Path(directory) / "mock-ledger.json"
            client = SolanaProtocolClient(
                rpc_url="mock://localnet",
                mock_ledger=MockSolanaLedger(ledger_path),
                dry_run=True,
            )

            receipt = client.register_node(
                intersection_id="QVET-NODE-DRY-RUN",
                keypair_path=None,
                stake_amount=2_000_000,
            )

            self.assertEqual(receipt.status, "simulated")
            self.assertFalse(ledger_path.exists())

    def test_verification_requires_the_requested_artifact_epoch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifact_path = root / "epoch.json"
            artifact_path.write_text(json.dumps(self.artifact), encoding="utf-8")
            client = SolanaProtocolClient(
                rpc_url="mock://localnet",
                mock_ledger=MockSolanaLedger(root / "mock-ledger.json"),
            )

            with self.assertRaisesRegex(ValueError, "artifact epochIndex 104"):
                client.verify_onchain(
                    node_pubkey="2JppRdq3ZWxHad6aNHg22ic3EypsX5Sjyi7KjRXUfY64",
                    epoch_index=105,
                    artifact_path=artifact_path,
                )

    def test_mock_corridor_commit_records_one_root_for_sixteen_nodes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tree = CorridorMerkleTree(
                tuple(
                    CorridorMerkleLeaf(f"NODE-{index:02d}", f"{index:02x}" * 32)
                    for index in range(1, 17)
                )
            )
            artifact_path = root / "corridor.json"
            artifact_path.write_text(
                json.dumps(
                    tree.artifact(corridor_id="QVET-CORRIDOR-01", epoch_index=8)
                ),
                encoding="utf-8",
            )
            ledger = MockSolanaLedger(root / "mock-ledger.json")
            client = SolanaProtocolClient(
                rpc_url="mock://localnet",
                mock_ledger=ledger,
            )

            receipt = client.commit_corridor(
                artifact_path=artifact_path, expected_node_count=16
            )
            records = ledger.read()["corridorCommitments"]

            self.assertEqual(receipt.status, "confirmed")
            self.assertIsInstance(records, dict)
            self.assertEqual(len(records), 1)
            record = next(iter(records.values()))
            self.assertIsInstance(record, dict)
            self.assertEqual(record["corridorRoot"], tree.root)


if __name__ == "__main__":
    unittest.main()
