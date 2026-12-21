"""Exercise an independent exact-SVM buyer against the two local MCAP releases."""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import os
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from multiprocessing import get_context
from multiprocessing.connection import Connection
from pathlib import Path
from typing import TypedDict

import httpx2 as httpx
import uvicorn
from fastapi import Request, Response
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from starlette.middleware.base import RequestResponseEndpoint

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.corridor_checkout import FeeSponsor, LocalCheckout, encode_header
from qvet_autonomy.api.corridors import CorridorStore
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.workflow.reconciliation import HttpSolanaRpcTransport
from scripts.corridor_buyer import Bounds, CorridorRequest, Listing, NewestPoint
from scripts.corridor_consumer import inspect_landmarks
from scripts.solana.test_corridor_checkout_local import (
    MAX_AGE_NS,
    OWNER,
    PRICE,
    RELEASE_ID,
    RPC,
    WithholdSendResponse,
)

REGION: Bounds = (44.8270, 41.7152, 44.8272, 41.7160)
BUYER = "local-machine-buyer"
CONTROL = "local-machine-control"
BUYER_BIN = Path("native/x402-buyer/target/debug") / (
    "qvet-x402-buyer.exe" if os.name == "nt" else "qvet-x402-buyer"
)


class Market(TypedDict):
    """Preconfigured public terms. The buyer never needs the checkout or sponsor key."""

    origin: str
    genesis: str
    mint: str
    merchant: str
    fee_payer: str


def _catalog(database: Path, request: CorridorRequest) -> list[Listing]:
    """Owner-side fixture quotes. Only summaries cross into the buyer's selection."""
    listings: list[Listing] = []
    with CorridorStore(database) as store:
        for version in (1, 2):
            release = store.read(OWNER, request.release_id, version)
            if release is None:
                raise RuntimeError("expected both published fixture versions")
            encoded, artifact, digest = release
            manifest = json.loads(encoded)
            newest = NewestPoint()
            inspect_landmarks(
                manifest,
                artifact,
                request.release_id,
                version,
                request.bounds,
                as_of_ns=request.as_of_ns,
                max_age_ns=request.as_of_ns,
                on_fresh_point=newest,
            )
            listings.append(
                Listing(
                    request.release_id,
                    version,
                    request.bounds,
                    newest.seen_ns,
                    manifest["price_atomic"],
                    digest,
                )
            )
    return listings


def _serve(
    listener: socket.socket,
    settings: ApiSettings,
    checkout: LocalCheckout,
    events: Connection,
    interrupt: bool,
    replay: tuple[str, int] | None,
) -> None:
    class Server(uvicorn.Server):
        async def startup(self, sockets: list[socket.socket] | None = None) -> None:
            await super().startup(sockets=sockets)
            events.send(self.started)

    if interrupt:
        checkout = replace(checkout, rpc=WithholdSendResponse(checkout.rpc, events))
    app = create_app(settings, checkout=checkout)
    if replay is not None:
        signature, slot = replay

        @app.middleware("http")
        async def substitute_receipt(
            request: Request, call_next: RequestResponseEndpoint
        ) -> Response:
            # Tamper only with the response. Leave the original ledger untouched.
            response = await call_next(request)
            header = response.headers.get("PAYMENT-RESPONSE")
            if header is not None:
                receipt = json.loads(base64.b64decode(header, validate=True))
                receipt["transaction"] = signature
                receipt["extensions"]["qvet"]["finalizedSlot"] = slot
                response.headers["PAYMENT-RESPONSE"] = encode_header(receipt)
            return response

    # A Windows completion port cannot attach to the same listener after
    # another process exits. A selector keeps the reserved URL across restarts.
    with events, asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as loop:
        server = Server(
            uvicorn.Config(
                app, log_level="error", access_log=False, proxy_headers=False
            )
        )
        loop.run(server.serve(sockets=[listener]))


@contextmanager
def _api(
    listener: socket.socket,
    settings: ApiSettings,
    checkout: LocalCheckout,
    *,
    interrupt: bool = False,
    replay: tuple[str, int] | None = None,
) -> Iterator[Callable[[], tuple[str, str] | None]]:
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    child = context.Process(
        target=_serve, args=(listener, settings, checkout, sender, interrupt, replay)
    )
    child.start()
    sender.close()
    try:
        with receiver:
            if not receiver.poll(30) or receiver.recv() is not True:
                raise RuntimeError("loopback API did not start")

            def accepted() -> tuple[str, str] | None:
                if not receiver.poll(0.1):
                    return None
                signature, wire = receiver.recv()
                if not isinstance(signature, str) or not isinstance(wire, str):
                    raise TypeError("invalid validator acknowledgment")
                return signature, wire

            yield accepted
    finally:
        if child.is_alive():
            child.kill()
        child.join(5)
        if child.exitcode is None:
            raise RuntimeError("loopback API did not stop")
        child.close()


def _issue(settings: ApiSettings, tenant: str) -> str:
    with EnterpriseStore(
        settings.enterprise_database_path, settings.capture_root
    ) as access:
        access.create_tenant(tenant, tenant)
        return access.issue_api_key(
            tenant_id=tenant,
            role="CUSTOMER",
            scopes=("world:read",),
            label="local x402",
        ).token


def _offer(
    client: httpx.Client,
    request: CorridorRequest,
    listing: Listing,
    market: Market,
    payer: Pubkey,
    token: str,
    *,
    legacy_control: bool = False,
) -> tuple[str, dict[str, object]]:
    path = f"/api/autonomy/v1/corridors/{listing.release_id}/{listing.version}"
    headers = {"Authorization": f"Bearer {token}"}
    if client.get(path + "/artifact", headers=headers).status_code != 404:
        raise RuntimeError("buyer had access before payment")
    response = client.post(
        path + "/purchase",
        headers=headers,
        json={"payer": str(payer), "sponsored": True},
    )
    if response.status_code != 402:
        raise RuntimeError(f"expected a payment challenge, got {response.status_code}")
    challenge = json.loads(
        base64.b64decode(response.headers["PAYMENT-REQUIRED"], validate=True)
    )
    if challenge != response.json():
        raise RuntimeError("payment header and body disagree")
    url = request.approve(
        listing,
        challenge,
        origin=market["origin"],
        payer=str(payer),
        legacy_control=legacy_control,
    )
    return url, {
        **market,
        "approved": challenge,
        "payer": str(payer),
        "amount_atomic": request.price_atomic,
        "digest": listing.artifact_sha256,
        "token": token,
    }


def _buy(order: dict[str, object], signer: Keypair | None = None) -> dict[str, object]:
    # Credentials go through a private pipe, never command arguments or evidence.
    if signer is not None:
        order = {**order, "keypair": list(bytes(signer))}
    result = subprocess.run(
        [str(BUYER_BIN.resolve())],
        input=json.dumps(order).encode(),
        capture_output=True,
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"upstream buyer failed: {result.stderr.decode(errors='replace')[:500]}"
        )
    parsed: object = json.loads(result.stdout)
    if not isinstance(parsed, dict):
        raise TypeError("invalid buyer result")
    return parsed


def _legacy_omissions(
    order: dict[str, object], outcome: dict[str, object]
) -> list[str]:
    """Identify the first mismatch before the checkout inspects transaction bytes."""
    approved, echoed = order["approved"], outcome.get("echoed")
    if not isinstance(approved, dict) or not isinstance(echoed, dict):
        raise TypeError("missing control offer or SDK response")
    expected = approved["accepts"][0]
    submitted = echoed["accepted"]
    omitted = sorted(set(expected["extra"]) - set(submitted["extra"]))
    restored = {**submitted["extra"], **{k: expected["extra"][k] for k in omitted}}
    if (
        omitted != ["blockhash", "buyer", "lastValidBlockHeight"]
        or echoed["x402Version"] != approved["x402Version"]
        or echoed["resource"] != approved["resource"]
        or {**submitted, "extra": restored} != expected
    ):
        raise RuntimeError("unexpected difference in the SDK's legacy payment terms")
    return omitted


def _pending(database: Path, signature: str, wire: str) -> None:
    with CorridorStore(database) as store:
        rows = store.connection.execute(
            """SELECT p.signature, p.finalized_slot, a.transaction_b64, a.reserved_fee
               FROM corridor_purchases p JOIN corridor_sponsored_attempts a USING(purchase_id)
               WHERE p.buyer IN (?, ?)""",
            (CONTROL, BUYER),
        ).fetchall()
        if len(rows) != 1 or tuple(rows[0]) != (signature, None, wire, 10_001):
            raise RuntimeError("relay did not preserve a single pending transaction")
        if store.read(BUYER, RELEASE_ID, 2) is not None:
            raise RuntimeError("buyer gained access before verified finality")


def run(root: Path, genesis: str, mint: Pubkey, merchant: Pubkey) -> dict[str, object]:
    settings = ApiSettings(
        root / "enterprise.sqlite3",
        root / "workflow.sqlite3",
        root / "worldgraph.sqlite3",
        root / "chunks",
    )
    request = CorridorRequest(RELEASE_ID, REGION, time.time_ns(), MAX_AGE_NS, PRICE)
    old, fresh = _catalog(settings.enterprise_database_path, request)
    listing = request.select([old, fresh])
    if listing is None or listing.version != 2 or request.select([old]) is not None:
        raise RuntimeError("expected only the refresh to qualify")
    if request.select([replace(fresh, price_atomic=PRICE + 1)]) is not None:
        raise RuntimeError("buyer accepted an unapproved price")
    buyer = Keypair.from_bytes((root / "machine/test-sponsored-buyer").read_bytes())
    sponsor = Keypair.from_bytes((root / "machine/test-fee-payer").read_bytes())
    control, token = _issue(settings, CONTROL), _issue(settings, BUYER)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        market = Market(
            origin=origin,
            genesis=genesis,
            mint=str(mint),
            merchant=str(merchant),
            fee_payer=str(sponsor.pubkey()),
        )
        reader = LocalCheckout(
            HttpSolanaRpcTransport(RPC, loopback_only=True),
            genesis,
            mint,
            merchant,
            origin,
        )
        legacy = replace(reader, sponsor=FeeSponsor(sponsor, 10_001, 10_001))
        candidate = replace(
            reader, sponsor=FeeSponsor(sponsor, 10_001, 10_001, "exact-svm-v0")
        )

        with (
            _api(listener, settings, legacy),
            httpx.Client(base_url=origin, trust_env=False) as client,
        ):
            _, baseline = _offer(
                client,
                request,
                listing,
                market,
                buyer.pubkey(),
                control,
                legacy_control=True,
            )
            outcome = _buy(baseline, buyer)
            if (
                outcome.get("status") != 422
                or outcome.get("signed") is not True
                or outcome.get("problem")
                != {
                    "code": "PAYMENT_INVALID",
                    "message": "payment does not match the immutable offer",
                }
            ):
                raise RuntimeError(
                    f"unexpected upstream control result: {outcome.get('status')} {outcome.get('problem')}"
                )
            omitted = _legacy_omissions(baseline, outcome)

        with ThreadPoolExecutor(max_workers=1) as pool:
            with _api(listener, settings, candidate, interrupt=True) as accepted:
                with httpx.Client(base_url=origin, trust_env=False) as client:
                    url, order = _offer(
                        client, request, listing, market, buyer.pubkey(), token
                    )
                purchase = pool.submit(_buy, order, buyer)
                deadline = time.monotonic() + 30
                while (submitted := accepted()) is None:
                    if purchase.done():
                        failed = purchase.result()
                        raise RuntimeError(
                            f"buyer exited before relay: HTTP {failed.get('status')} {failed.get('problem')}"
                        )
                    if time.monotonic() >= deadline:
                        raise TimeoutError("no validator acknowledgment")
                signature, wire = submitted
                _pending(settings.enterprise_database_path, signature, wire)
            # The submitting API died before delivering its response. Recover
            # with a new process that holds no sponsor key. A second buyer
            # process polls the same entitlement without a signing key.
            with _api(listener, settings, reader):
                concurrent = _buy(order)
                result = purchase.result(timeout=85)
                if result.get("status") != 200 or result.get("signed") is not True:
                    raise RuntimeError("upstream buyer did not recover")
            artifact = base64.b64decode(str(result["artifact"]), validate=True)
            receipt = json.loads(
                base64.b64decode(str(result["receipt"]), validate=True)
            )
            detail = receipt["extensions"]["qvet"]
            if (
                receipt["transaction"] != signature
                or receipt["payer"] != str(buyer.pubkey())
                or receipt["amount"] != str(PRICE)
                or detail["feePayer"] != str(sponsor.pubkey())
                or type(detail["finalizedSlot"]) is not int
            ):
                raise RuntimeError("receipt differs from the authorized purchase")

        with (
            _api(listener, settings, reader),
            httpx.Client(base_url=origin, trust_env=False) as client,
        ):
            headers = {"Authorization": f"Bearer {token}"}
            path = f"/api/autonomy/v1/corridors/{RELEASE_ID}/{listing.version}"
            # Start a new buyer process with no key material after a second API restart.
            repeated = _buy(order)
            for retry in (concurrent, repeated):
                if (
                    retry.get("status") != 200
                    or retry.get("signed") is not False
                    or retry.get("artifact") != result["artifact"]
                    or retry.get("receipt") != result["receipt"]
                ):
                    raise RuntimeError("signer-free recovery changed the delivery")
            if (
                client.get(
                    url, headers={"Authorization": f"Bearer {control}"}
                ).status_code
                != 404
                or client.get(path + "/artifact", headers=headers)
                .raise_for_status()
                .content
                != artifact
            ):
                raise RuntimeError("redelivery or tenant isolation failed")
            manifest = client.get(path, headers=headers).raise_for_status().json()
            received_ns = time.time_ns()
            report = request.consume(
                listing, manifest, artifact, received_ns=received_ns
            )
            try:
                request.consume(
                    listing, manifest, artifact + b" ", received_ns=received_ns
                )
            except ValueError as error:
                if "artifact does not match" not in str(error):
                    raise
            else:
                raise RuntimeError("substituted artifact accepted")

        # The previous customer paid the same price for the same bytes on this validator.
        with CorridorStore(settings.enterprise_database_path) as store:
            other = store.connection.execute(
                """SELECT signature, finalized_slot FROM corridor_purchases
                   WHERE release_id = ? AND version = ? AND buyer <> ?
                     AND finalized_slot IS NOT NULL ORDER BY finalized_slot LIMIT 1""",
                (listing.release_id, listing.version, BUYER),
            ).fetchone()
            if other is None or other["signature"] == signature:
                raise RuntimeError("missing unrelated finalized payment")
            replay = (str(other["signature"]), int(other["finalized_slot"]))
        with _api(listener, settings, reader, replay=replay):
            try:
                _buy(order)
            except RuntimeError as error:
                if "finalized transaction does not match the order" not in str(error):
                    raise
            else:
                raise RuntimeError(
                    "buyer accepted another customer's finalized payment"
                )
    return {
        "client": "r402-http/r402-svm 0.22.0",
        "legacy_http": outcome["status"],
        "legacy_rejection": outcome["problem"],
        "legacy_omitted_extra": omitted,
        "release_id": RELEASE_ID,
        "version": listing.version,
        "bounds": REGION,
        "as_of_ns": str(request.as_of_ns),
        "received_ns": str(received_ns),
        "max_age_ns": str(request.max_age_ns),
        "fresh": report.fresh,
        "stale": report.stale,
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "artifact_bytes": len(artifact),
        "signature": signature,
        "wire_sha256": hashlib.sha256(
            base64.b64decode(wire, validate=True)
        ).hexdigest(),
        "finalized_slot": str(detail["finalizedSlot"]),
        "receipt_header_sha256": hashlib.sha256(
            str(result["receipt"]).encode("ascii")
        ).hexdigest(),
        "pending_gets": {
            "buyer": result["pending_gets"],
            "concurrent_reader": concurrent["pending_gets"],
            "after_restart": repeated["pending_gets"],
        },
        "concurrent_reader_signed": concurrent["signed"],
        "redelivery_signed": repeated["signed"],
        "recovery": "lost-response-restart-signer-free-redelivery",
        "rejected": [
            "stale",
            "overpriced",
            "substituted",
            "other-tenant",
            "unrelated-receipt",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("state_directory", type=Path)
    parser.add_argument("genesis")
    parser.add_argument("mint", type=Pubkey.from_string)
    parser.add_argument("merchant", type=Pubkey.from_string)
    args = parser.parse_args()
    print(json.dumps(run(args.state_directory, args.genesis, args.mint, args.merchant)))
