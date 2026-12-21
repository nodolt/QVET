"""Two independently charged fixture versions on the disposable validator."""

from __future__ import annotations

import base64
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

from solders.keypair import Keypair
from solders.pubkey import Pubkey

from qvet_autonomy.api.corridor_checkout import FeeSponsor, LocalCheckout, encode_header
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.recovery import authority, restore, settings_at, snapshot
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.workflow.reconciliation import HttpSolanaRpcTransport
from qvet_autonomy.world.landmark_revision import NS
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_recovery import (
    api,
    enroll,
    process,
    reader,
    receive,
    release,
    stage,
    upload,
)
from scripts.solana.test_corridor_checkout_local import (
    ORIGIN,
    PRICE,
    RPC,
    partial_payment,
)
from scripts.worldgraph_capture import OWNER, digest
from scripts.worldgraph_scene import START
from scripts.worldgraph_score import initial

SALE = "paid-fixture-update"


def main() -> None:
    folder, genesis, mint, merchant = sys.argv[1:]
    root = Path(folder).resolve()
    live = settings_at(root / "live")
    buyer = Keypair.from_bytes((root / "test-sponsored-buyer").read_bytes())
    sponsor = Keypair.from_bytes((root / "test-fee-payer").read_bytes())
    checkout = LocalCheckout(
        HttpSolanaRpcTransport(RPC, loopback_only=True),
        genesis,
        Pubkey.from_string(mint),
        Pubkey.from_string(merchant),
        ORIGIN,
        sponsor=FeeSponsor(sponsor, PRICE, 2 * PRICE),
    )
    devices = [enroll(live, f"rig{i}") for i in range(7)]
    owner = reader(live, OWNER)
    headers = reader(live, "local-buyer")
    outsider = reader(live, "other-buyer")
    visits = []
    rows = []
    offset = int(time.time()) - START // NS - 150
    epoch = START + offset * NS
    with api(live, checkout) as c:
        for version, arrivals in ((1, initial()[:-1]), (2, initial()[-1:])):
            for i, t, points in arrivals:
                path = stage(root, devices[i], f"sample{i}", offset + t, points)
                upload(str(c.base_url), devices[i], path)
                visits.append(
                    process(
                        live,
                        devices[i],
                        path.with_suffix(".mcap"),
                        epoch + (t + 1 if version == 1 else 80) * NS,
                    )
                )
            now = epoch + (70 if version == 1 else 82) * NS
            name = visits[-1].session
            release(live, name, version, now)
            artifact = receive(root, c, owner, tuple(visits), version, now)
            with (
                EnterpriseStore(
                    live.enterprise_database_path, live.capture_root
                ) as access,
                WorldGraphStore(live.worldgraph_database_path) as world,
            ):
                tile = world.latest(
                    str(access.capture_session(OWNER, name).published_tile_id)
                )
                published = publish_corridor(
                    access,
                    world,
                    CorridorSpec(
                        SALE,
                        version,
                        OWNER,
                        "local_test",
                        "fixture",
                        "synthetic only",
                        ((tile.tile_id, tile.version),),
                        PRICE,
                    ),
                    now_ns=now,
                )
            base = f"/api/autonomy/v1/corridors/{SALE}/{version}"
            if (
                published["artifact_sha256"] != digest(artifact)
                or c.get(base + "/artifact", headers=headers).status_code != 404
            ):
                raise ValueError("unpaid or wrong version")
            challenge = c.post(
                base + "/purchase",
                headers=headers,
                json={"payer": str(buyer.pubkey()), "sponsored": True},
            )
            if challenge.status_code != 402:
                raise ValueError("offer missing")
            offer = json.loads(base64.b64decode(challenge.headers["PAYMENT-REQUIRED"]))
            terms = offer["accepts"][0]
            resource = offer["resource"]["url"].removeprefix(ORIGIN)
            if (
                not resource.startswith("/api/autonomy/v1/corridor-purchases/")
                or digest(artifact) not in offer["resource"]["description"]
                or int(terms["amount"]) != PRICE
            ):
                raise ValueError("incorrect purchase commitment")
            wire = partial_payment(buyer, checkout.mint, checkout.merchant, terms)
            payment = encode_header(
                {
                    "x402Version": 2,
                    "resource": offer["resource"],
                    "accepted": terms,
                    "payload": {"transaction": wire},
                }
            )
            sent = time.monotonic()
            with c.stream(
                "GET", resource, headers={**headers, "PAYMENT-SIGNATURE": payment}
            ) as dropped:
                if dropped.status_code not in (200, 202):
                    raise ValueError(f"submission failed {dropped.status_code}")
            readonly = replace(checkout, sponsor=None)
            while True:
                with CorridorStore(live.enterprise_database_path) as db:
                    readonly.reconcile_batch(db, now=int(time.time()))
                    decision = db.connection.execute(
                        "SELECT purchase_id,signature,finalized_slot FROM corridor_purchases WHERE release_id=? AND version=? AND buyer=?",
                        (SALE, version, "local-buyer"),
                    ).fetchone()
                if decision and decision[2] is not None:
                    break
                if time.monotonic() - sent > 65:
                    raise TimeoutError("unresolved payment")
                time.sleep(0.5)
            if not decision[1] or decision[0] != resource.split("/")[-2]:
                raise ValueError("intent mismatch")
            reply = c.get(resource, headers=headers).raise_for_status()
            receipt = reply.headers["PAYMENT-RESPONSE"]
            if (
                reply.content != artifact
                or c.get(resource, headers=outsider).status_code != 404
                or json.loads(base64.b64decode(receipt))["transaction"] != decision[1]
            ):
                raise ValueError("wrong receipt or tenant")
            rows.append(
                {
                    "version": version,
                    "artifact": digest(artifact),
                    "receipt": digest(receipt.encode()),
                    "finality_s": time.monotonic() - sent,
                    "price_atomic": PRICE,
                }
            )
    pin = snapshot(live, root / "backup")
    trust = authority(live.enterprise_database_path)
    (root / "live").rename(root / "unavailable")
    fresh = restore(
        root / "backup",
        root / "restored",
        pin.sha256,
        current_authority=trust,
        checkpoint=(SALE, 2, digest(artifact)),
    )
    with api(fresh, readonly) as client:
        again = client.get(resource, headers=headers).raise_for_status()
        if again.content != artifact or again.headers["PAYMENT-RESPONSE"] != receipt:
            raise ValueError("restored purchase mismatch")
    print(
        json.dumps(
            {
                "versions": rows,
                "redelivery": True,
                "cross_version": 404,
                "other_tenant": 404,
            }
        )
    )


if __name__ == "__main__":
    main()
