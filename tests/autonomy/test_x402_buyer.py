from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from solders.compute_budget import set_compute_unit_limit, set_compute_unit_price
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import MessageV0, to_bytes_versioned
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.transaction import VersionedTransaction

from qvet_autonomy.api.corridor_checkout import (
    MEMO,
    TOKEN,
    CheckoutInvalid,
    CheckoutPending,
    FeeSponsor,
    LocalCheckout,
    associated_token,
    encode_header,
    encode_receipt,
)
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.world.store import WorldGraphStore
from scripts.corridor_buyer import CorridorRequest, Listing
from tests.autonomy.test_corridor_checkout import LocalRpc
from tests.autonomy.test_corridor_releases import TILE
from tests.autonomy.test_enterprise_api import _settings
from tests.autonomy.test_world_store import _tile

ORIGIN = "http://127.0.0.1:8080"
ORDER = CorridorRequest("road", (43, 41, 46, 43), 100, 10, 10_000)


class BuyerTests(unittest.TestCase):
    def test_region_price_commitment_and_freshness(self) -> None:
        listing = Listing("road", 2, ORDER.bounds, 90, 10_000, "a" * 64)
        old = replace(listing, version=1, newest_in_bounds_ns=89)
        for rejected in (
            old,
            replace(listing, newest_in_bounds_ns=None),
            replace(listing, price_atomic=9999),
            replace(listing, price_atomic=10_001),
            replace(listing, bounds=(42, 41, 46, 43)),
            replace(listing, release_id="elsewhere"),
        ):
            self.assertIsNone(ORDER.select([rejected]))
        self.assertEqual(ORDER.select([listing, old, listing]), listing)
        with self.assertRaises(ValueError):
            ORDER.select([listing, replace(listing, artifact_sha256="b" * 64)])
        for invalid in (
            replace(listing, newest_in_bounds_ns=101),
            replace(listing, version=True),
        ):
            with self.assertRaises(ValueError):
                ORDER.select([invalid])

        def artifact(seen: str) -> bytes:
            return json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "geometry": {"type": "Point", "coordinates": [x, 42, 0]},
                            "properties": {"last_seen_ns": last, "confidence": 1},
                        }
                        for x, last in ((44, seen), (47, "100"))
                    ],
                }
            ).encode()

        data = artifact("90")
        pin = replace(listing, artifact_sha256=hashlib.sha256(data).hexdigest())
        manifest = {
            "schema": "qvet.corridor_release/1",
            "release_id": "road",
            "version": 2,
            "policy": "local_test",
            "source": "fixture",
            "price_atomic": 10_000,
            "crs": "OGC:CRS84h",
            "content": "static_radar_landmarks",
            "artifact_format": "application/geo+json",
            "feature_count": 2,
            "artifact_bytes": len(data),
            "artifact_sha256": pin.artifact_sha256,
        }
        self.assertEqual(ORDER.consume(pin, manifest, data, received_ns=100).fresh, 1)
        with self.assertRaisesRegex(ValueError, "no fresh"):
            ORDER.consume(pin, manifest, data, received_ns=101)
        with self.assertRaises(ValueError):
            ORDER.consume(pin, manifest, data, received_ns=99)
        with self.assertRaisesRegex(ValueError, "publisher summary"):
            ORDER.consume(
                replace(pin, newest_in_bounds_ns=91), manifest, data, received_ns=100
            )
        # The newest point is outside the order. A fresh envelope is insufficient.
        stale = artifact("89")
        other = replace(pin, artifact_sha256=hashlib.sha256(stale).hexdigest())
        substituted = {**manifest, "artifact_sha256": other.artifact_sha256}
        for supplied, details, body in (
            (pin, manifest, stale),
            (pin, substituted, stale),
            (pin, {**manifest, "price_atomic": 10_001}, data),
            (pin, {**manifest, "version": 1}, data),
        ):
            with self.assertRaises(ValueError):
                ORDER.consume(supplied, details, body, received_ns=100)
        with self.assertRaisesRegex(ValueError, "no fresh"):
            ORDER.consume(other, substituted, stale, received_ns=100)


class ExactSvmTests(unittest.TestCase):
    def setUp(self) -> None:
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        settings = _settings(Path(root.name))
        self.database = settings.enterprise_database_path
        self.rpc = LocalRpc()
        self.rpc.fee = 10_001
        self.buyer, self.sponsor = Keypair(), Keypair()
        self.mint, self.merchant = Pubkey.new_unique(), Pubkey.new_unique()
        self.checkout = LocalCheckout(
            self.rpc,
            self.rpc.genesis,
            self.mint,
            self.merchant,
            ORIGIN,
            FeeSponsor(self.sponsor, 10_001, 10_001, "exact-svm-v0"),
        )
        with (
            EnterpriseStore(self.database, settings.capture_root) as access,
            WorldGraphStore(settings.worldgraph_database_path) as world,
        ):
            for tenant in ("seller", "buyer", "other"):
                access.create_tenant(tenant, tenant)
            world.publish(_tile(session="s", chunk="c", tile_id=TILE))
            access.grant_tile("seller", TILE)
            manifest = publish_corridor(
                access,
                world,
                CorridorSpec(
                    "road",
                    2,
                    "seller",
                    "local_test",
                    "fixture",
                    "test",
                    ((TILE, 1),),
                    10_000,
                ),
                now_ns=100,
            )
        self.listing = Listing(
            "road", 2, ORDER.bounds, 90, 10_000, str(manifest["artifact_sha256"])
        )
        with CorridorStore(self.database) as store:
            offer = self.checkout.offer(
                store, "buyer", "road", 2, str(self.buyer.pubkey()), 1, sponsored=True
            )
        if offer is None:
            self.fail("missing test offer")
        self.offer = offer
        self.ident = self.approve(offer).split("/")[-2]
        self.recent = Hash.new_unique()

    def approve(self, challenge: object) -> str:
        return ORDER.approve(
            self.listing, challenge, origin=ORIGIN, payer=str(self.buyer.pubkey())
        )

    def payment(
        self,
        *,
        amount: int = 10_000,
        decimals: int = 6,
        memo: str | None = None,
        payer: Keypair | None = None,
        mint: Pubkey | None = None,
        merchant: Pubkey | None = None,
        units: int = 22_000,
        price: int = 1,
        extra_instruction: bool = False,
        cosign: bool = False,
        wrong_signature: bool = False,
        recent: Hash | None = None,
        writable_mint: bool = False,
    ) -> str:
        signer = payer or self.buyer
        key = signer.pubkey()
        asset = mint or self.mint
        recipient = merchant or self.merchant
        transfer = Instruction(
            TOKEN,
            b"\x0c" + amount.to_bytes(8, "little") + bytes([decimals]),
            [
                AccountMeta(associated_token(key, asset), False, True),
                AccountMeta(asset, False, writable_mint),
                AccountMeta(associated_token(recipient, asset), False, True),
                AccountMeta(key, True, False),
            ],
        )
        instructions = [
            set_compute_unit_limit(units),
            set_compute_unit_price(price),
            transfer,
            Instruction(MEMO, (memo or f"qvet:{self.ident}").encode(), []),
        ]
        if extra_instruction:
            instructions.append(transfer)
        msg = MessageV0.try_compile(
            self.sponsor.pubkey(), instructions, [], recent or self.recent
        )
        signed = to_bytes_versioned(msg)
        tx = VersionedTransaction.populate(
            msg,
            [
                self.sponsor.sign_message(signed) if cosign else Signature.default(),
                signer.sign_message(bytes(msg) if wrong_signature else signed),
            ],
        )
        terms = self.offer["accepts"]
        if not isinstance(terms, list):
            self.fail("missing terms")
        return encode_header(
            {
                "x402Version": 2,
                "resource": self.offer["resource"],
                "accepted": terms[0],
                "payload": {"transaction": base64.b64encode(bytes(tx)).decode()},
            }
        )

    def test_reject_before_sponsorship(self) -> None:
        with CorridorStore(self.database) as store:
            for bad in (
                self.payment(amount=1),
                self.payment(decimals=7),
                self.payment(memo="wrong"),
                self.payment(payer=Keypair()),
                self.payment(mint=Pubkey.new_unique()),
                self.payment(merchant=Pubkey.new_unique()),
                self.payment(units=30_001),
                self.payment(price=2),
                self.payment(extra_instruction=True),
                self.payment(cosign=True),
                self.payment(wrong_signature=True),
                self.payment(writable_mint=True),
            ):
                with self.assertRaises(CheckoutInvalid):
                    self.checkout.purchase(store, "buyer", self.ident, bad, 2)
            payment = self.payment()
            with self.assertRaisesRegex(CheckoutInvalid, "sponsor"):
                replace(
                    self.checkout, sponsor=FeeSponsor(self.sponsor, 10_001, 10_001)
                ).purchase(store, "buyer", self.ident, payment, 2)
            for field, value in (
                ("genesis", str(Hash.new_unique())),
                ("fee", 10_002),
                ("hash_valid", False),
                ("height", 51),
                ("simulation_error", "bad"),
            ):
                original = getattr(self.rpc, field)
                setattr(self.rpc, field, value)
                with self.assertRaises(CheckoutInvalid):
                    self.checkout.purchase(store, "buyer", self.ident, payment, 2)
                setattr(self.rpc, field, original)
            self.assertIsNone(
                self.checkout.purchase(store, "other", self.ident, payment, 2)
            )
            with self.assertRaises(CheckoutInvalid):
                self.checkout.purchase(store, "buyer", self.ident, payment, 121)
            self.assertEqual(self.rpc.sends, 0)
            self.assertEqual(
                store.connection.execute(
                    "SELECT count(*) FROM corridor_sponsored_attempts"
                ).fetchone()[0],
                0,
            )
            self.assertIsNone(store.read("buyer", "road", 2))

    def test_recovery_pins_wire_fee_and_entitlement(self) -> None:
        payment = self.payment()
        with CorridorStore(self.database) as store:
            with self.assertRaises(CheckoutPending):
                self.checkout.purchase(store, "buyer", self.ident, payment, 2)
            wire = self.rpc.wire
            self.assertTrue(wire)
            self.assertIsNone(store.read("buyer", "road", 2))
        with CorridorStore(self.database) as store:
            with self.assertRaises(CheckoutInvalid):
                self.checkout.purchase(
                    store,
                    "buyer",
                    self.ident,
                    self.payment(recent=Hash.new_unique()),
                    3,
                )
            self.rpc.wire = ""
            self.rpc.hash_valid = False
            with self.assertRaisesRegex(CheckoutPending, "expired"):
                self.checkout.purchase(store, "buyer", self.ident, payment, 3)
            self.rpc.wire, self.rpc.finalized = wire, True
            reader = replace(self.checkout, sponsor=None)
            self.rpc.fee = 10_000
            with self.assertRaisesRegex(CheckoutInvalid, "reservation"):
                reader.purchase(store, "buyer", self.ident, None, 131)
            self.rpc.fee, self.rpc.wrong_delta = 10_001, True
            with self.assertRaisesRegex(CheckoutInvalid, "deltas"):
                reader.purchase(store, "buyer", self.ident, None, 132)
            self.assertIsNone(store.read("buyer", "road", 2))
            self.rpc.wrong_delta = False
            self.assertEqual(reader.reconcile_batch(store, now=133)["finalized"], 1)
            self.assertIsNotNone(store.read("buyer", "road", 2))
            self.assertIsNone(store.read("other", "road", 2))
            first = reader.purchase(store, "buyer", self.ident, None, 134)
            second = reader.purchase(store, "buyer", self.ident, payment, 135)
            if first is None or second is None:
                self.fail("missing completed purchase")
            self.assertEqual(encode_receipt(*first), encode_receipt(*second))
            receipt = json.loads(base64.b64decode(encode_receipt(*second)))
            self.assertEqual(receipt["amount"], "10000")
            self.assertEqual(
                receipt["extensions"]["qvet"]["memo"], f"qvet:{self.ident}"
            )
            self.assertEqual(self.rpc.sends, 1)

    def test_buyer_rejects_substituted_offer(self) -> None:
        for field, value in (
            ("buyer", str(Keypair().pubkey())),
            ("version", 3),
            ("relayUntilHeight", True),
            ("profile", "legacy"),
            ("artifactSha256", "0" * 64),
        ):
            altered = json.loads(json.dumps(self.offer))
            altered["extensions"]["qvet"]["info"][field] = value
            with self.assertRaises(ValueError):
                self.approve(altered)
        altered = json.loads(json.dumps(self.offer))
        altered["resource"]["url"] = "http://127.0.0.1:1111/other"
        with self.assertRaises(ValueError):
            self.approve(altered)
        altered = json.loads(json.dumps(self.offer))
        altered["accepts"][0]["amount"] = "10001"
        with self.assertRaises(ValueError):
            self.approve(altered)
        for field, invalid in (("x402Version", 2.0), ("extensions", None)):
            with self.assertRaises(ValueError):
                self.approve({**self.offer, field: invalid})
        altered = json.loads(json.dumps(self.offer))
        altered["extensions"]["other"] = {"info": {}}
        with self.assertRaises(ValueError):
            self.approve(altered)
