"""Portable, versioned synthetic evidence. The reader never calls the writer."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import VersionedTransaction

from qvet_autonomy.api.corridor_checkout import (
    CheckoutPending,
    LocalCheckout,
    encode_receipt,
)
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.device_proof import SignedCapture, chunk_commitment
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.workflow.reconciliation import _base58_decode
from qvet_autonomy.world.store import WorldGraphStore
from scripts.solana.test_capture_marketplace import prepare
from tests.autonomy import test_settlement_reconciler as settlement
from tests.autonomy.test_corridor_checkout import LocalRpc, payment
from tests.autonomy.test_corridor_releases import TILE
from tests.autonomy.test_world_store import _tile


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def index(root: Path) -> dict[str, str]:
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.iterdir())
        if p.is_file() and p.name != "index.json"
    }


def write(root: Path) -> None:
    root.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        session = prepare(work, "archive", 10000000, 2500000)["capture_session_id"]
        with EnterpriseStore(work / "enterprise.sqlite3", work / "chunks") as access:
            tenant = "local-validator-tenant"
            evidence = access.capture_attestation(tenant, session)
            if evidence is None:
                raise ValueError("unsigned fixture")
            signed, public, _ = evidence
            (root / "signed.json").write_text(
                signed.model_dump_json(by_alias=True), encoding="utf8"
            )
            (root / "public.txt").write_text(public)
            for i, chunk in enumerate(
                access.iter_capture_chunks(access.capture_session(tenant, session))
            ):
                (root / f"chunk-{i}.json").write_text(chunk.to_json(), encoding="utf8")
        shutil.copyfile(work / "capture-boot-first.mcap", root / "recording.mcap")
        (root / "settlement.json").write_text(
            json.dumps(settlement._finalized_responses())
        )
        records = json.loads((root / "settlement.json").read_bytes())
        instruction = records[1]["transaction"]["message"]["instructions"][0]["data"]
        (root / "instruction.bin").write_bytes(_base58_decode(instruction))
        for i, account in enumerate(records[2]["value"]):
            (root / f"account-{i}.bin").write_bytes(
                base64.b64decode(account["data"][0])
            )
        db = root / "purchases.sqlite3"
        with (
            EnterpriseStore(db, work / "files") as seller,
            WorldGraphStore(work / "tiles.sqlite3") as world,
        ):
            seller.create_tenant("seller", "Fixture seller")
            seller.create_tenant("buyer", "Fixture buyer")
            seller.grant_tile("seller", TILE)
            for v in (1, 2):
                world.publish(
                    _tile(
                        session=f"s{v}",
                        chunk=f"c{v}",
                        tile_id=TILE,
                        produced_at_ns=700 * v,
                    )
                )
                publish_corridor(
                    seller,
                    world,
                    CorridorSpec(
                        "road",
                        v,
                        "seller",
                        "local_test",
                        "fixture",
                        "fixture-local",
                        ((TILE, v),),
                        10000,
                    ),
                    now_ns=800 * v,
                )
                rpc = LocalRpc()
                payer = Keypair()
                mint, merchant = Pubkey.new_unique(), Pubkey.new_unique()
                checkout = LocalCheckout(
                    rpc, rpc.genesis, mint, merchant, "http://127.0.0.1:8080"
                )
                now = int(time.time())
                with CorridorStore(db) as store:
                    challenge = checkout.offer(
                        store, "buyer", "road", v, str(payer.pubkey()), now
                    )
                    if challenge is None:
                        raise ValueError("offer")
                    ident = str(
                        json.loads(json.dumps(challenge))["resource"]["url"]
                    ).split("/")[-2]
                    try:
                        checkout.purchase(
                            store,
                            "buyer",
                            ident,
                            payment(challenge, payer, mint, merchant),
                            now,
                        )
                    except CheckoutPending:
                        check(rpc.sends == 1, "expected committed submission")
                # LocalRpc loses the reply after accepting the transaction.
                rpc.finalized = True
                with CorridorStore(db) as store:
                    checkout.reconcile_batch(store, now=now + 1)
                    row = checkout.purchase(store, "buyer", ident, None, now + 2)
                    release = store.read("buyer", "road", v)
                    if row is None or release is None:
                        raise ValueError("missing entitlement")
                    check(rpc.sends == 1, "duplicate debit")
                    (root / f"signature-{v}.txt").write_text(str(row[0]["signature"]))
                    (root / f"receipt-{v}.txt").write_text(encode_receipt(*row))
                    (root / f"transaction-{v}.bin").write_bytes(
                        base64.b64decode(rpc.wire)
                    )
                    (root / f"road-{v}.geojson").write_bytes(release[1])
                    (root / f"manifest-{v}.json").write_bytes(release[0].encode())
    (root / "index.json").write_text(
        json.dumps(
            {
                "schema": "qvet.compatibility/1",
                "source": "synthetic",
                "files": index(root),
            },
            sort_keys=True,
        )
    )


def read(root: Path) -> None:
    descriptor = json.loads((root / "index.json").read_bytes())
    check(
        descriptor
        == {
            "schema": "qvet.compatibility/1",
            "source": "synthetic",
            "files": index(root),
        },
        "archive drift",
    )
    signed = SignedCapture.model_validate_json((root / "signed.json").read_bytes())
    signed.verify((root / "public.txt").read_text())
    chunks = [
        ObservationChunkV1.from_json((root / f"chunk-{i}.json").read_text())
        for i in range(len(signed.manifest.chunks))
    ]
    check(
        [chunk_commitment(c) for c in chunks]
        == [c.sha256 for c in signed.manifest.chunks],
        "signed chunk mismatch",
    )
    from qvet_autonomy.replay.session_reader import SessionReader

    events = tuple(SessionReader(root / "recording.mcap").iter_events())
    check(
        str(events[0].payload["session_id"]) == signed.manifest.session_id,
        "recording association",
    )
    with TemporaryDirectory() as tmp:
        copy = Path(tmp) / "reopen.sqlite3"
        shutil.copyfile(root / "purchases.sqlite3", copy)
        with settlement._seed_store(Path(tmp) / "workflow.sqlite3") as workflow:
            verifier = settlement._reconciler(
                workflow,
                settlement.SequenceRpc(
                    json.loads((root / "settlement.json").read_bytes())
                ),
            )
            result = verifier.reconcile_batch(now_ns=settlement.CONFIRMED_AT_NS + 1)
            check(
                result.finalized == 1
                and workflow.snapshot("campaign-001").campaign.settled_atomic
                == 2500000,
                "settlement instruction or accounts",
            )
        with CorridorStore(copy) as store:
            for v in (1, 2):
                bought = store.read("buyer", "road", v)
                if not bought or store.read("other", "road", v) is not None:
                    raise ValueError("access decision")
                manifest, data, _ = bought
                check(
                    data == (root / f"road-{v}.geojson").read_bytes()
                    and manifest.encode() == (root / f"manifest-{v}.json").read_bytes()
                    and json.loads(manifest)["version"] == v,
                    "release drift",
                )
                row = store.connection.execute(
                    "SELECT * FROM corridor_purchases WHERE buyer=? AND release_id=? AND version=?",
                    ("buyer", "road", v),
                ).fetchone()
                receipt = (root / f"receipt-{v}.txt").read_text()
                terms = json.loads(row["requirements_json"])
                tx = VersionedTransaction.from_bytes(
                    (root / f"transaction-{v}.bin").read_bytes()
                )
                tx.verify_and_hash_message()
                check(
                    str(tx.signatures[0]) == row["signature"]
                    and encode_receipt(row, terms) == receipt
                    and terms["resource"]["url"].split("/")[-2] == row["purchase_id"],
                    "receipt association",
                )
    print(
        "verified signed recording, accounts, instruction, two releases, transactions, receipts and entitlements"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("write", "read"))
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    (write if args.action == "write" else read)(args.directory)
