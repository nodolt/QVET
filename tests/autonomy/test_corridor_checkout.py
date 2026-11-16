from __future__ import annotations

import base64
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import Transaction

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.corridor_checkout import LocalCheckout, associated_token
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.world.store import WorldGraphStore
from tests.autonomy.test_corridor_releases import TILE
from tests.autonomy.test_enterprise_api import _auth, _settings
from tests.autonomy.test_world_store import _tile

TOKEN = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
MEMO = Pubkey.from_string("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr")


class LocalRpc:
    def __init__(self) -> None:
        self.genesis = str(Hash.new_unique())
        self.wire = ""
        self.finalized = False
        self.sends = 0
        self.lock = threading.Lock()
        self.block_time = int(time.time())
        self.timeout_after_send = True
        self.wrong_delta = False

    def request(self, method: str, params: Sequence[object]) -> object:
        if method == "getGenesisHash":
            return self.genesis
        if method == "getSignatureStatuses":
            return {
                "value": [
                    {
                        "slot": 90,
                        "confirmationStatus": "finalized"
                        if self.finalized
                        else "confirmed",
                        "err": None,
                    }
                    if self.wire
                    else None
                ]
            }
        if method == "sendTransaction":
            self.sends += 1
            self.wire = str(params[0])
            if self.timeout_after_send:
                raise TimeoutError("connection dropped after submission")
            return str(
                Transaction.from_bytes(base64.b64decode(self.wire)).signatures[0]
            )
        if method == "getTransaction":
            message = Transaction.from_bytes(base64.b64decode(self.wire)).message
            transfer = next(
                ins
                for ins in message.instructions
                if message.account_keys[ins.program_id_index] == TOKEN
            )
            source, mint, destination, payer = transfer.accounts

            def balance(
                index: int, amount: int, owner: str | None
            ) -> dict[str, object]:
                return {
                    "accountIndex": index,
                    "mint": str(message.account_keys[mint]),
                    "owner": owner,
                    "programId": str(TOKEN),
                    "uiTokenAmount": {"amount": str(amount), "decimals": 6},
                }

            return {
                "slot": 90,
                "blockTime": self.block_time,
                "meta": {
                    "err": None,
                    "preTokenBalances": [
                        balance(source, 10000, str(message.account_keys[payer])),
                        balance(destination, 0, None),
                    ],
                    "postTokenBalances": [
                        balance(source, 0, str(message.account_keys[payer])),
                        balance(destination, 9999 if self.wrong_delta else 10000, None),
                    ],
                },
                "transaction": [self.wire, "base64"],
            }
        raise AssertionError(method)


def payment(
    challenge: dict[str, object],
    payer: Keypair,
    mint: Pubkey,
    merchant: Pubkey,
    **faults: object,
) -> str:
    requirement = challenge["accepts"][0]
    data = b"\x0c" + int(faults.get("amount", 10000)).to_bytes(8, "little") + b"\x06"
    transfer = Instruction(
        TOKEN,
        data,
        [
            AccountMeta(associated_token(payer.pubkey(), mint), False, True),
            AccountMeta(mint, False, False),
            AccountMeta(associated_token(merchant, mint), False, True),
            AccountMeta(payer.pubkey(), True, False),
        ],
    )
    memo = Instruction(
        MEMO, str(faults.get("memo", requirement["extra"]["memo"])).encode(), []
    )
    transaction = Transaction.new_signed_with_payer(
        [transfer, memo], payer.pubkey(), [payer], Hash.new_unique()
    )
    return base64.b64encode(
        json.dumps(
            {
                "x402Version": 2,
                "accepted": requirement,
                "resource": challenge["resource"],
                "payload": {
                    "transaction": base64.b64encode(bytes(transaction)).decode()
                },
            }
        ).encode()
    ).decode()


class CorridorCheckoutTests(unittest.TestCase):
    def test_restart_finality_and_identical_redelivery(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            rpc, payer, merchant, mint = (
                LocalRpc(),
                Keypair(),
                Pubkey.new_unique(),
                Pubkey.new_unique(),
            )
            checkout = LocalCheckout(
                rpc, rpc.genesis, mint, merchant, "http://127.0.0.1:8080"
            )
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                WorldGraphStore(settings.worldgraph_database_path) as world,
            ):
                for tenant in ("seller", "buyer", "outsider"):
                    access.create_tenant(tenant, tenant)
                buyer = _auth(
                    access.issue_api_key(
                        tenant_id="buyer",
                        role="CUSTOMER",
                        scopes=("world:read",),
                        label="buyer",
                    ).token
                )
                outsider = _auth(
                    access.issue_api_key(
                        tenant_id="outsider",
                        role="CUSTOMER",
                        scopes=("world:read",),
                        label="outsider",
                    ).token
                )
                world.publish(_tile(session="s1", chunk="c1", tile_id=TILE))
                access.grant_tile("seller", TILE)
                release = publish_corridor(
                    access,
                    world,
                    CorridorSpec(
                        "test-corridor",
                        1,
                        "seller",
                        "local_test",
                        "fixture",
                        "local-fixture-rights",
                        ((TILE, 1),),
                        10000,
                    ),
                    now_ns=500,
                )
            path = "/api/autonomy/v1/corridors/test-corridor/1"
            with TestClient(create_app(settings, checkout=checkout)) as client:
                offer = client.post(
                    path + "/purchase",
                    headers=buyer,
                    json={"payer": str(payer.pubkey())},
                )
                self.assertEqual(offer.status_code, 402, offer.text)
                challenge = json.loads(
                    base64.b64decode(offer.headers["PAYMENT-REQUIRED"])
                )
                artifact = challenge["resource"]["url"].removeprefix(
                    "http://127.0.0.1:8080"
                )
                for invalid in (
                    base64.b64encode(b"[" * 2000 + b"]" * 2000).decode(),
                    payment(challenge, payer, mint, merchant, amount=9999),
                    payment(challenge, payer, mint, merchant, memo="unrelated"),
                    payment(challenge, payer, Pubkey.new_unique(), merchant),
                    payment(challenge, payer, mint, Pubkey.new_unique()),
                ):
                    rejected = client.get(
                        artifact, headers={**buyer, "PAYMENT-SIGNATURE": invalid}
                    )
                    self.assertEqual(rejected.status_code, 422, rejected.text)
                self.assertEqual(rpc.sends, 0)
                signed = payment(challenge, payer, mint, merchant)
                with CorridorStore(settings.enterprise_database_path) as store:
                    expired = checkout.offer(
                        store,
                        "buyer",
                        "test-corridor",
                        1,
                        str(payer.pubkey()),
                        int(time.time()) + 121,
                    )
                self.assertIsNotNone(expired)
                self.assertNotEqual(expired, challenge)
                self.assertEqual(
                    client.get(
                        artifact, headers={**buyer, "PAYMENT-SIGNATURE": signed}
                    ).status_code,
                    404,
                )
                offer = client.post(
                    path + "/purchase",
                    headers=buyer,
                    json={"payer": str(payer.pubkey())},
                )
                challenge = json.loads(
                    base64.b64decode(offer.headers["PAYMENT-REQUIRED"])
                )
                artifact = challenge["resource"]["url"].removeprefix(
                    "http://127.0.0.1:8080"
                )
                signed = payment(challenge, payer, mint, merchant)
                for section, field, value in (
                    ("accepted", "network", "solana:unrelated"),
                    ("resource", "url", "http://127.0.0.1:8080/another-release"),
                ):
                    modified = json.loads(base64.b64decode(signed))
                    modified[section][field] = value
                    invalid = base64.b64encode(json.dumps(modified).encode()).decode()
                    self.assertEqual(
                        client.get(
                            artifact, headers={**buyer, "PAYMENT-SIGNATURE": invalid}
                        ).status_code,
                        422,
                    )
                pending = client.get(
                    artifact, headers={**buyer, "PAYMENT-SIGNATURE": signed}
                )
                self.assertEqual(pending.status_code, 202, pending.text)
                self.assertEqual(
                    client.get(path + "/artifact", headers=buyer).status_code, 404
                )
            with CorridorStore(settings.enterprise_database_path) as store:
                self.assertEqual(
                    checkout.reconcile_batch(store, now=rpc.block_time)["pending"], 1
                )
                self.assertEqual(
                    checkout.reconcile_batch(store, now=rpc.block_time)["pending"], 0
                )
                check = store.connection.execute(
                    "SELECT state, confirmed_at FROM corridor_purchase_checks"
                ).fetchone()
                self.assertEqual(tuple(check), ("CONFIRMED", rpc.block_time))
                store.withdraw("seller", "test-corridor", 1)
                with store.connection:
                    saved = bytes(
                        store.connection.execute(
                            "SELECT artifact FROM corridor_releases"
                        ).fetchone()[0]
                    )
                    store.connection.execute(
                        "UPDATE corridor_releases SET artifact = ?", (b"broken",)
                    )
            rpc.block_time += 121
            with TestClient(create_app(settings, checkout=checkout)) as client:
                self.assertEqual(
                    client.get(artifact, headers=outsider).status_code, 404
                )
                rpc.finalized = True
                rpc.wrong_delta = True
                self.assertEqual(client.get(artifact, headers=buyer).status_code, 422)
                rpc.wrong_delta = False
                with ThreadPoolExecutor(max_workers=2) as pool:

                    def reconcile(_: int) -> int:
                        with CorridorStore(settings.enterprise_database_path) as store:
                            return checkout.reconcile_batch(store, now=rpc.block_time)[
                                "finalized"
                            ]

                    self.assertEqual(sum(pool.map(reconcile, range(2))), 1)
                self.assertEqual(rpc.sends, 1)
                self.assertEqual(client.get(artifact, headers=buyer).status_code, 503)
                with (
                    CorridorStore(settings.enterprise_database_path) as store,
                    store.connection,
                ):
                    store.connection.execute(
                        "UPDATE corridor_releases SET artifact = ?", (saved,)
                    )
                with ThreadPoolExecutor(max_workers=2) as pool:
                    one, two = list(
                        pool.map(
                            lambda _: client.get(artifact, headers=buyer), range(2)
                        )
                    )
                self.assertEqual(
                    (one.status_code, two.status_code), (200, 200), one.text
                )
                self.assertEqual(one.content, two.content)
                self.assertEqual(one.headers["ETag"], f'"{release["artifact_sha256"]}"')
                receipt = json.loads(base64.b64decode(one.headers["PAYMENT-RESPONSE"]))
                self.assertEqual(receipt["payer"], str(payer.pubkey()))
                self.assertEqual(
                    client.get(path + "/artifact", headers=buyer).content, one.content
                )
                self.assertEqual(
                    client.get(path + "/artifact", headers=outsider).status_code, 404
                )
                self.assertEqual(rpc.sends, 1)
            backup = Path(directory) / "enterprise-backup.sqlite3"
            with CorridorStore(settings.enterprise_database_path) as source:
                destination = sqlite3.connect(backup)
                try:
                    source.connection.backup(destination)
                finally:
                    destination.close()
            with CorridorStore(backup) as restored:
                dataset = restored.read("buyer", "test-corridor", 1)
                self.assertIsNotNone(dataset)
                self.assertEqual(dataset[1] if dataset else None, saved)
                self.assertIsNone(restored.read("outsider", "test-corridor", 1))
