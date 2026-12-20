"""Exercise corridor checkout with a fresh local-validator mint."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sqlite3
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from multiprocessing import get_context
from multiprocessing.connection import Connection
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import Message
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.transaction import Transaction

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.corridor_checkout import (
    MEMO,
    TOKEN,
    FeeSponsor,
    LocalCheckout,
    associated_token,
    encode_header,
)
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.workflow.reconciliation import (
    HttpSolanaRpcTransport,
    SolanaRpcTransport,
)
from qvet_autonomy.world.store import WorldGraphStore
from scripts.corridor_consumer import PinnedRelease, compare_releases, inspect_landmarks

ORIGIN = "http://127.0.0.1:8080"
RPC = "http://127.0.0.1:8899"
OWNER = "local-validator-tenant"
BUYER = "local-corridor-buyer"
PRICE = 10_000
RELEASE_ID = "local-validator-corridor"
BOUNDS = (43.0, 41.0, 46.0, 43.0)
MAX_AGE_NS = 6 * 60 * 60 * 1_000_000_000


def _release_path(version: int) -> str:
    return f"/api/autonomy/v1/corridors/{RELEASE_ID}/{version}"


def offer(
    root: Path,
    settings: ApiSettings,
    checkout: LocalCheckout,
    session: str,
    payer: str,
    version: int,
) -> dict[str, str]:
    with (
        EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access,
        WorldGraphStore(settings.worldgraph_database_path) as world,
    ):
        dataset = access.get_capture_dataset(OWNER, session)
        if dataset is None:
            raise RuntimeError("fixture capture was not published")
        tile_id, tile_version = dataset["tile_id"], dataset["tile_version"]
        if not isinstance(tile_id, str) or not isinstance(tile_version, int):
            raise TypeError("invalid published capture version")
        release = publish_corridor(
            access,
            world,
            CorridorSpec(
                RELEASE_ID,
                version,
                OWNER,
                "local_test",
                "fixture",
                "qvet-synthetic-mcap",
                ((tile_id, tile_version),),
                PRICE,
            ),
            now_ns=time.time_ns(),
        )
        access.create_tenant(BUYER, "Local corridor buyer")
        credential = access.issue_api_key(
            tenant_id=BUYER,
            role="CUSTOMER",
            scopes=("world:read",),
            label="local corridor",
        )
    with TestClient(create_app(settings, checkout=checkout)) as client:
        headers = {"Authorization": f"Bearer {credential.token}"}
        if (
            client.get(
                f"/api/autonomy/v1/world/datasets/{session}", headers=headers
            ).status_code
            != 404
        ):
            raise RuntimeError("corridor buyer gained source dataset access")
        if (
            client.get(
                _release_path(version) + "/artifact", headers=headers
            ).status_code
            != 404
        ):
            raise RuntimeError("buyer received the release before paying")
        response = client.post(
            _release_path(version) + "/purchase",
            json={"payer": payer, "sponsored": checkout.sponsor is not None},
            headers=headers,
        )
        if response.status_code != 402:
            raise RuntimeError(
                f"checkout did not issue a payment offer: {response.status_code}"
            )
        challenge = json.loads(base64.b64decode(response.headers["PAYMENT-REQUIRED"]))
    with (root / f"corridor-checkout-{version}.json").open(
        "x", encoding="utf-8"
    ) as handle:
        json.dump(
            {
                "token": credential.token,
                "digest": release["artifact_sha256"],
                "challenge": challenge,
            },
            handle,
        )
    return {"memo": str(challenge["accepts"][0]["extra"]["memo"])}


def pay(
    root: Path,
    settings: ApiSettings,
    checkout: LocalCheckout,
    transaction: str,
    version: int,
    *,
    interrupt: bool = False,
) -> dict[str, str]:
    state = json.loads(
        (root / f"corridor-checkout-{version}.json").read_text(encoding="utf-8")
    )
    challenge = state["challenge"]
    headers = {"Authorization": f"Bearer {state['token']}"}
    resource = challenge["resource"]["url"].removeprefix(ORIGIN)
    payment = encode_header(
        {
            "x402Version": 2,
            "resource": challenge["resource"],
            "accepted": challenge["accepts"][0],
            "payload": {"transaction": transaction},
        }
    )
    recovery = (
        recover_sponsored_checkout(
            settings, checkout, resource, headers, payment, version
        )
        if interrupt
        else {}
    )
    with TestClient(create_app(settings, checkout=checkout)) as client:
        response = client.get(
            resource, headers={**headers, "PAYMENT-SIGNATURE": payment}
        )
        if response.status_code not in (200, 202):
            raise RuntimeError(
                f"payment submission failed: {response.status_code} {response.text}"
            )
        initial_status = (
            response.json().get("detail")
            if response.status_code == 202
            else "delivered"
        )
    deadline = time.monotonic() + 55
    while True:
        with CorridorStore(settings.enterprise_database_path) as store:
            result = checkout.reconcile_batch(store, now=int(time.time()))
            if store.read(BUYER, RELEASE_ID, version) is not None:
                break
        if time.monotonic() >= deadline or result["rejected"] or result["review"]:
            raise RuntimeError(
                f"payment worker did not verify finality: {result}; initial submission: {initial_status}"
            )
        time.sleep(1)
        if checkout.sponsor is not None:
            with TestClient(create_app(settings, checkout=checkout)) as retry_client:
                retry = retry_client.get(
                    resource, headers={**headers, "PAYMENT-SIGNATURE": payment}
                )
                if retry.status_code not in (200, 202):
                    raise RuntimeError(
                        f"sponsored retry failed: {retry.status_code} {retry.text}"
                    )
    with TestClient(create_app(settings, checkout=checkout)) as client:
        response = client.get(resource, headers=headers)
        if response.status_code != 200:
            raise RuntimeError(
                f"payment did not finalize: {response.status_code} {response.text}"
            )
        digest = hashlib.sha256(response.content).hexdigest()
        if digest != state["digest"] or response.headers["ETag"] != f'"{digest}"':
            raise RuntimeError("artifact does not match the paid release")
        receipt = json.loads(base64.b64decode(response.headers["PAYMENT-RESPONSE"]))
        release_path = _release_path(version)
        canonical = client.get(release_path + "/artifact", headers=headers)
        if canonical.status_code != 200 or canonical.content != response.content:
            raise RuntimeError("buyer cannot re-download the paid artifact")
        manifest = client.get(release_path, headers=headers).raise_for_status().json()
        age_reference = time.time_ns()
        report = inspect_landmarks(
            manifest,
            canonical.content,
            RELEASE_ID,
            version,
            BOUNDS,
            as_of_ns=age_reference,
            max_age_ns=MAX_AGE_NS,
        )
        if version == 1 and (report.stale <= 0 or report.fresh):
            raise RuntimeError(
                "buyer did not identify the pinned corridor as due for a six-hour refresh"
            )
        retry = client.get(resource, headers={**headers, "PAYMENT-SIGNATURE": payment})
        if (
            retry.status_code != 200
            or retry.content != canonical.content
            or retry.headers.get("ETag") != f'"{digest}"'
            or retry.headers.get("PAYMENT-RESPONSE")
            != response.headers["PAYMENT-RESPONSE"]
        ):
            raise RuntimeError("retry changed the paid artifact or receipt")
        if version == 2:
            earlier_path = _release_path(1)
            earlier = PinnedRelease(
                1,
                client.get(earlier_path, headers=headers).raise_for_status().json(),
                client.get(earlier_path + "/artifact", headers=headers)
                .raise_for_status()
                .content,
            )
            comparison = compare_releases(
                RELEASE_ID,
                earlier,
                PinnedRelease(2, manifest, canonical.content),
                BOUNDS,
                as_of_ns=age_reference,
                max_age_ns=MAX_AGE_NS,
            )
            if comparison.fresh_delta <= 0 or comparison.stale_delta >= 0:
                raise RuntimeError(
                    "the refreshed corridor did not improve under one freshness cutoff"
                )
            (root / "corridor-comparison.json").write_text(
                json.dumps(
                    {
                        "bounds": BOUNDS,
                        "as_of_ns": str(age_reference),
                        "max_age_ns": str(MAX_AGE_NS),
                        "fresh_delta": comparison.fresh_delta,
                        "stale_delta": comparison.stale_delta,
                    },
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
        name = "corridor" if version == 1 else "corridor-refresh"
        (root / f"{name}.geojson").write_bytes(canonical.content)
        (root / f"{name}-manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    return {
        **recovery,
        "signature": str(receipt["transaction"]),
        "artifact_sha256": digest,
        "stale_landmark_points": str(report.stale),
        "fresh_landmark_points": str(report.fresh),
    }


class WithholdSendResponse:
    """Forward the real send, then hold the reply until the parent kills the API."""

    def __init__(self, rpc: SolanaRpcTransport, accepted: Connection) -> None:
        self.rpc = rpc
        self.accepted = accepted

    def request(self, method: str, params: Sequence[object]) -> object:
        result = self.rpc.request(method, params)
        if method == "sendTransaction":
            if not isinstance(result, str) or not isinstance(params[0], str):
                raise TypeError("invalid submission evidence")
            self.accepted.send((result, params[0]))
            time.sleep(60)
            raise TimeoutError("recovery test did not terminate the API")
        return result


def submit_without_response(
    settings: ApiSettings,
    checkout: LocalCheckout,
    resource: str,
    headers: dict[str, str],
    accepted: Connection,
) -> None:
    interrupted = replace(checkout, rpc=WithholdSendResponse(checkout.rpc, accepted))
    with accepted, TestClient(create_app(settings, checkout=interrupted)) as client:
        client.get(resource, headers=headers)


def recover_sponsored_checkout(
    settings: ApiSettings,
    checkout: LocalCheckout,
    resource: str,
    headers: dict[str, str],
    payment: str,
    version: int,
) -> dict[str, str]:
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    request_headers = {**headers, "PAYMENT-SIGNATURE": payment}
    child = context.Process(
        target=submit_without_response,
        args=(settings, checkout, resource, request_headers, sender),
    )
    query = """SELECT p.signature, p.finalized_slot, a.transaction_b64,
                      a.fee_payer, a.last_valid_height, a.reserved_fee
               FROM corridor_purchases p JOIN corridor_sponsored_attempts a
               USING(purchase_id) WHERE p.buyer = ? AND p.release_id = ? AND p.version = ?"""

    def snapshot(name: str) -> Path:
        destination = settings.enterprise_database_path.with_name(name)
        with CorridorStore(settings.enterprise_database_path) as live:
            backup = sqlite3.connect(destination)
            try:
                live.connection.backup(backup)
            finally:
                backup.close()
        return destination

    before_intent = snapshot("checkout-before-attempt.sqlite3")
    child.start()
    sender.close()
    try:
        with receiver:
            if not receiver.poll(30):
                raise TimeoutError("validator did not acknowledge the sponsored send")
            signature, wire = receiver.recv()
        with CorridorStore(settings.enterprise_database_path) as store:
            before = store.connection.execute(
                query, (BUYER, RELEASE_ID, version)
            ).fetchone()
            if before is None or tuple(before)[:3] != (signature, None, wire):
                raise RuntimeError(
                    "accepted wire was not durably pending before termination"
                )
            if store.read(BUYER, RELEASE_ID, version) is not None:
                raise RuntimeError("entitlement existed before finality verification")
        durable_intent = snapshot("checkout-before-finality.sqlite3")
    finally:
        if child.is_alive():
            child.kill()
        child.join(5)
    if child.exitcode in (0, None):
        raise RuntimeError("the submitting API process did not terminate abruptly")

    barrier = Barrier(2, timeout=10)

    def retry() -> tuple[int, bytes]:
        with TestClient(create_app(settings, checkout=checkout)) as client:
            barrier.wait()
            response = client.get(resource, headers=request_headers)
            return response.status_code, response.content

    with ThreadPoolExecutor(max_workers=2) as pool:
        retries = [pool.submit(retry), pool.submit(retry)]
        results = [item.result(timeout=30) for item in retries]
    if any(status not in (200, 202) for status, _ in results):
        raise RuntimeError("concurrent checkout retry failed")

    deadline = time.monotonic() + 45
    while True:
        with CorridorStore(settings.enterprise_database_path) as store:
            result = checkout.reconcile_batch(store, now=int(time.time()))
            after = store.connection.execute(
                query, (BUYER, RELEASE_ID, version)
            ).fetchall()
        if len(after) != 1 or (after[0][0], *after[0][2:]) != (before[0], *before[2:]):
            raise RuntimeError("retry replaced the original sponsored payment")
        if after[0][1] is not None:
            break
        if time.monotonic() >= deadline or result["rejected"] or result["review"]:
            raise RuntimeError(
                "accepted transaction did not reconcile after termination"
            )
        time.sleep(0.5)

    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as access:
        access.create_tenant("local-checkout-outsider", "Local checkout outsider")
        outsider = access.issue_api_key(
            tenant_id="local-checkout-outsider",
            role="CUSTOMER",
            scopes=("world:read",),
            label="isolated checkout recovery",
        )
    with TestClient(create_app(settings, checkout=checkout)) as client:
        delivery = client.get(resource, headers=headers).raise_for_status()
        redelivery = client.get(resource, headers=request_headers).raise_for_status()
        denied = client.get(
            resource, headers={"Authorization": f"Bearer {outsider.token}"}
        )
        if (
            delivery.content != redelivery.content
            or delivery.headers["PAYMENT-RESPONSE"]
            != redelivery.headers["PAYMENT-RESPONSE"]
            or denied.status_code != 404
            or any(
                body != delivery.content for status, body in results if status == 200
            )
        ):
            raise RuntimeError("recovered delivery or tenant isolation differs")
    with CorridorStore(before_intent) as restored:
        checkout.reconcile_batch(restored, now=int(time.time()))
        if restored.read(BUYER, RELEASE_ID, version) is not None:
            raise RuntimeError("restored ledger granted access without payment intent")
    with CorridorStore(durable_intent) as restored:
        if restored.read(BUYER, RELEASE_ID, version) is not None:
            raise RuntimeError("pre-finality snapshot unexpectedly has an entitlement")
        reconciliation = checkout.reconcile_batch(restored, now=int(time.time()))
        restored_release = restored.read(BUYER, RELEASE_ID, version)
        if (
            reconciliation["finalized"] != 1
            or restored_release is None
            or restored_release[1] != delivery.content
        ):
            raise RuntimeError(
                "retained authenticated intent did not restore entitlement"
            )
    if pilot := os.environ.get("QVET_PILOT_RUN"):
        from scripts.pilot_recovery import rehearse

        rehearse(
            Path(pilot),
            settings,
            replace(checkout, sponsor=None),
            resource,
            headers,
            delivery.content,
            delivery.headers["PAYMENT-RESPONSE"],
        )
    return {
        "recovery": "accepted-response-lost-process-killed-two-retries",
        "recovery_signature": str(signature),
        "recovery_fee_payer": str(after[0][3]),
        "recovery_last_valid_height": str(after[0][4]),
        "recovery_wire_sha256": hashlib.sha256(base64.b64decode(wire)).hexdigest(),
        "recovery_restore": "retained-intent-finalized;missing-intent-no-access",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("keys", "offer", "pay"))
    parser.add_argument("state_directory", type=Path)
    parser.add_argument("genesis")
    parser.add_argument("mint", type=Pubkey.from_string)
    parser.add_argument("merchant", type=Pubkey.from_string)
    parser.add_argument("value")
    parser.add_argument("--payer")
    parser.add_argument("--version", type=int, choices=(1, 2), required=True)
    parser.add_argument("--sponsored", action="store_true")
    args = parser.parse_args()
    root = args.state_directory
    sponsor_file, buyer_file = (root / "test-fee-payer", root / "test-sponsored-buyer")
    if args.phase == "keys":
        keys = (Keypair(), Keypair())
        for path, key in zip((sponsor_file, buyer_file), keys, strict=True):
            with path.open("xb") as stream:
                stream.write(bytes(key))
        print(
            json.dumps(
                {"feePayer": str(keys[0].pubkey()), "buyer": str(keys[1].pubkey())}
            )
        )
        return
    settings = ApiSettings(
        enterprise_database_path=root / "enterprise.sqlite3",
        workflow_database_path=root / "workflow.sqlite3",
        worldgraph_database_path=root / "worldgraph.sqlite3",
        capture_root=root / "chunks",
    )
    checkout = LocalCheckout(
        HttpSolanaRpcTransport(RPC, loopback_only=True),
        args.genesis,
        args.mint,
        args.merchant,
        ORIGIN,
        sponsor=FeeSponsor(
            Keypair.from_bytes(sponsor_file.read_bytes()), 10_000, 10_000
        )
        if args.sponsored
        else None,
    )
    if args.phase == "offer":
        if args.payer is None:
            parser.error("offer requires --payer")
        result = offer(root, settings, checkout, args.value, args.payer, args.version)
    else:
        transaction = args.value
        if args.sponsored:
            buyer = Keypair.from_bytes(buyer_file.read_bytes())
            state = json.loads(
                (root / f"corridor-checkout-{args.version}.json").read_text()
            )
            terms = state["challenge"]["accepts"][0]
            extra = terms["extra"]
            transfer = Instruction(
                TOKEN,
                b"\x0c" + int(terms["amount"]).to_bytes(8, "little") + b"\x06",
                [
                    AccountMeta(
                        associated_token(buyer.pubkey(), args.mint), False, True
                    ),
                    AccountMeta(args.mint, False, False),
                    AccountMeta(
                        associated_token(args.merchant, args.mint), False, True
                    ),
                    AccountMeta(buyer.pubkey(), True, False),
                ],
            )
            message = Message.new_with_blockhash(
                [transfer, Instruction(MEMO, extra["memo"].encode(), [])],
                Pubkey.from_string(extra["feePayer"]),
                Hash.from_string(extra["blockhash"]),
            )
            partial = Transaction.populate(
                message,
                [
                    Signature.default(),
                    buyer.sign_message(bytes(message)),
                ],
            )
            transaction = base64.b64encode(bytes(partial)).decode()
        result = pay(
            root,
            settings,
            checkout,
            transaction,
            args.version,
            interrupt=args.sponsored,
        )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
