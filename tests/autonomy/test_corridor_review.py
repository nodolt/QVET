"""Guard the stricter reviewer package against incomplete and mixed exports."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from qvet_autonomy.contracts._base import JsonValue
from scripts import autonomy_release, corridor_review
from scripts.verify_capture_value import verify_protected_sale, verify_sponsored_sale


class CorridorReviewTests(unittest.TestCase):
    def test_protected_sale_matches_one_release(self) -> None:
        from solders.signature import Signature

        receipt: dict[str, JsonValue] = {
            "admission": {},
            "corridor_purchase_signature": str(Signature.new_unique()),
            "transaction_signature": str(Signature.new_unique()),
            "corridor_purchase_atomic": "10000",
            "corridor_purchase_finalized_slot": "123",
            "corridor_artifact_sha256": "a" * 64,
        }
        manifest: dict[str, JsonValue] = {
            "policy": "local_test",
            "version": 1,
            "price_atomic": 10000,
            "artifact_sha256": "a" * 64,
        }
        self.assertEqual(verify_protected_sale(receipt, manifest), 10000)
        for field, value in (
            ("version", True),
            ("price_atomic", 10001),
            ("artifact_sha256", "b" * 64),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_protected_sale(receipt, {**manifest, field: value})
        with self.assertRaises(ValueError):
            verify_protected_sale(
                {
                    **receipt,
                    "corridor_purchase_signature": receipt["transaction_signature"],
                },
                manifest,
            )

    def test_sponsored_receipt_requires_consistent_retry_and_price(self) -> None:
        receipt: dict[str, JsonValue] = {
            "sponsored_checkout_buyer_before_atomic": "15",
            "sponsored_checkout_buyer_after_atomic": "3",
            "sponsored_checkout_merchant_before_atomic": "1",
            "sponsored_checkout_merchant_after_atomic": "13",
            "sponsored_checkout_sponsor_before_lamports": "31",
            "sponsored_checkout_sponsor_after_lamports": "20",
            "refresh_corridor_sponsor_fee_lamports": "11",
            "sponsored_checkout_recovery_signature": "original",
            "refresh_corridor_sale_signature": "original",
            "refresh_corridor_artifact_sha256": "a" * 64,
        }
        manifest: dict[str, JsonValue] = {
            "price_atomic": 12,
            "policy": "local_test",
            "artifact_sha256": "a" * 64,
        }
        self.assertEqual(verify_sponsored_sale(receipt, manifest), 12)
        for field in receipt:
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_sponsored_sale({**receipt, field: "99"}, manifest)
        for price in (13, True, "12"):
            with self.subTest(price=price), self.assertRaises(ValueError):
                verify_sponsored_sale(receipt, {**manifest, "price_atomic": price})

    def test_partial_verifier_success_is_insufficient(self) -> None:
        complete: dict[str, JsonValue] = {
            "settlement": "archived_local_receipt_linked",
            "dataset": "commitment_only",
            "refresh_dataset": "commitment_only",
            "corridor_artifact_sha256": "a" * 64,
            "refresh_corridor_artifact_sha256": "b" * 64,
            "fresh_landmarks_before": 0,
            "fresh_landmarks_after": 3,
            "stale_landmarks_before": 4,
            "stale_landmarks_after": 1,
        }
        corridor_review._require_complete(complete)
        for key in complete:
            with self.subTest(key=key), self.assertRaises(ValueError):
                partial = complete.copy()
                del partial[key]
                corridor_review._require_complete(partial)
        for key, value in (
            ("dataset", "bytes_verified"),
            ("settlement", "not_supplied"),
            ("fresh_landmarks_before", False),
            ("refresh_corridor_artifact_sha256", "invalid"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                corridor_review._require_complete({**complete, key: value})

    def test_stage_requires_refresh_and_identical_shared_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "candidate.zip"
            sha = "a" * 40
            with ZipFile(archive, "w") as bundle:
                bundle.writestr(
                    autonomy_release.MANIFEST,
                    json.dumps({"source": {"head": sha}, "profile": "local_candidate"}),
                )
                for name in corridor_review.SHARED:
                    bundle.writestr(name, b"{}")
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            (root / "candidate.zip.sha256").write_bytes(
                f"{digest}  candidate.zip\n".encode()
            )
            missing = "corridor-refresh.geojson"
            for name in (*corridor_review.EXPORTS, "private.db"):
                if name != missing:
                    (root / name).write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, missing):
                corridor_review.stage(root / "incomplete", archive, root, sha)

            (root / missing).write_bytes(b"{}")
            # Isolate cross-package checks from the portable verifier's own tests.
            with patch.object(autonomy_release, "verify"):
                for name in corridor_review.SHARED:
                    with self.subTest(name=name):
                        (root / name).write_bytes(b"{}\n")
                        destination = root / ("mixed-" + name)
                        with self.assertRaisesRegex(ValueError, "differ for " + name):
                            corridor_review.stage(destination, archive, root, sha)
                        self.assertFalse(
                            (destination / "evidence" / "private.db").exists()
                        )
                        self.assertFalse(
                            (destination / corridor_review.REPORT).exists()
                        )
                        (root / name).write_bytes(b"{}")
