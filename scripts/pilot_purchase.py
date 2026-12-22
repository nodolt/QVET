"""Two independently charged fixture versions on the disposable validator."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import httpx2 as httpx
from solders.keypair import Keypair
from solders.pubkey import Pubkey

from qvet_autonomy.api.corridor_checkout import FeeSponsor, LocalCheckout, encode_header
from qvet_autonomy.api.corridors import CorridorSpec, CorridorStore, publish_corridor
from qvet_autonomy.api.recovery import settings_at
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
from scripts.protected_capture import (
    cutover,
    deny_originals,
    generation,
    provision,
    supervised,
)
from scripts.solana.test_corridor_checkout_local import (
    ORIGIN,
    PRICE,
    RPC,
    partial_payment,
)
from scripts.worldgraph_capture import OWNER, digest
from scripts.worldgraph_delivery import checkpoint, files
from scripts.worldgraph_scene import START
from scripts.worldgraph_score import initial

SALE = "paid-fixture-update"


def delivery(
    response: httpx.Response, artifact: bytes, receipt: str
) -> dict[str, object]:
    if (
        response.status_code != 200
        or response.content != artifact
        or response.headers["PAYMENT-RESPONSE"] != receipt
        or response.headers["ETag"] != '"' + digest(artifact) + '"'
    ):
        raise ValueError("paid delivery mismatch")
    observed = json.loads(base64.b64decode(response.headers["PAYMENT-RESPONSE"]))
    return {
        "transaction": digest(observed["transaction"].encode()),
        "slot": observed["extensions"]["qvet"]["finalizedSlot"],
        "status": response.status_code,
        "etag": response.headers["ETag"],
        "receipt": digest(response.headers["PAYMENT-RESPONSE"].encode()),
        "body": digest(response.content),
        "cache": response.headers["Cache-Control"],
    }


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
    archive = provision(root)
    folder_device = root / "device"
    folder_device.mkdir()
    devices = [enroll(live, f"rig{i}") for i in range(8)]
    owner = reader(live, OWNER)
    headers = reader(live, "local-buyer")
    outsider = reader(live, "other-buyer")
    visits = []
    rows: list[dict[str, object]] = []
    paid: list[tuple[str, bytes, str]] = []
    evidence: dict[str, object] = {}
    offset = int(time.time()) - START // NS - 150
    epoch = START + offset * NS
    for version, arrivals in ((1, initial()[:-1]), (2, ())):
        if version == 2:
            live, visit, evidence = cutover(
                root,
                live,
                archive,
                devices,
                owner,
                offset,
                (SALE, 1, digest(paid[0][1])),
            )
            visits = [visit]
            live = replace(live, protected_checkout=True)
        with (
            supervised(live, archive) if version == 2 else nullcontext(),
            api(live, checkout) as c,
        ):
            for i, t, points in arrivals:
                path = stage(
                    folder_device, devices[i], f"sample{i}", offset + t, points
                )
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
                submitted = dropped.status_code
                retry_after = dropped.headers.get("Retry-After")
                if submitted == 202 and retry_after != "1":
                    raise ValueError("missing polling interval")
            readonly = replace(checkout, sponsor=None)
            with CorridorStore(live.enterprise_database_path) as db:
                pinned = db.connection.execute(
                    "SELECT signature FROM corridor_purchases WHERE purchase_id=? AND buyer=?",
                    (resource.split("/")[-2], "local-buyer"),
                ).fetchone()
            if not pinned or not pinned[0]:
                raise ValueError("missing submitted intent")
            watcher = subprocess.run(
                [sys.executable, "-B", "-m", "scripts.pilot_finality"],
                input=json.dumps(
                    {"signature": pinned[0], "version": version, "start": sent}
                ),
                text=True,
                check=False,
            )
            if watcher.returncode != (73 if version == 2 else 0):
                raise RuntimeError("payment observer failed")
            if version == 2:
                if not archive.grant().review:
                    raise ValueError("independent purchase interlock missing")
                evidence["observer_exit_after_finality"] = watcher.returncode
                evidence["protected_checkout_hold"] = True
            while True:
                with CorridorStore(live.enterprise_database_path) as db:
                    readonly.reconcile_batch(db, now=int(time.time()))
                    decision = db.connection.execute(
                        "SELECT purchase_id,signature,finalized_slot FROM corridor_purchases WHERE release_id=? AND version=? AND buyer=?",
                        (SALE, version, "local-buyer"),
                    ).fetchone()
                if time.monotonic() - sent > 65:
                    raise TimeoutError("unresolved payment")
                if decision and decision[2] is not None:
                    break
                time.sleep(0.5)
            if not decision[1] or decision[0] != resource.split("/")[-2]:
                raise ValueError("intent mismatch")
            with c.stream("GET", resource, headers=headers) as lost:
                if lost.status_code != 200:
                    raise ValueError("final reply unavailable")
                lost_receipt = digest(lost.headers["PAYMENT-RESPONSE"].encode())
                lost_etag = lost.headers["ETag"]
            reply = c.get(resource, headers=headers).raise_for_status()
            receipt = reply.headers["PAYMENT-RESPONSE"]
            if (
                reply.content != artifact
                or c.get(resource, headers=outsider).status_code != 404
                or json.loads(base64.b64decode(receipt))["transaction"] != decision[1]
            ):
                raise ValueError("wrong receipt or tenant")
            manifest, copy, proof = files(root / "buyer", version)
            first = delivery(reply, copy.read_bytes(), receipt)
            retry = delivery(c.get(resource, headers=headers), artifact, receipt)
            paid.append((resource, artifact, receipt))
            rows.append(
                {
                    "version": version,
                    "artifact": digest(artifact),
                    "receipt": digest(receipt.encode()),
                    "finality_s": time.monotonic() - sent,
                    "price_atomic": PRICE,
                    "intent": digest(decision[0].encode()),
                    "transaction": digest(decision[1].encode()),
                    "slot": decision[2],
                    "offer": challenge.status_code,
                    "submitted": submitted,
                    "retry_after": retry_after,
                    "lost_final": {
                        "status": lost.status_code,
                        "receipt": lost_receipt,
                        "etag": lost_etag,
                    },
                    "first": first,
                    "fixture_proof": proof.read_bytes().decode(),
                    "fixture_manifest": manifest.read_bytes().decode(),
                    "fixture_artifact": copy.read_bytes().decode(),
                    "retry": retry,
                    "manifest": digest(manifest.read_bytes()),
                    "proof": digest(proof.read_bytes()),
                    "checkpoint": checkpoint(proof.read_bytes()),
                    "previous": json.loads(proof.read_bytes())["previous"],
                    "arrivals": [
                        a["session"] for a in json.loads(proof.read_bytes())["arrivals"]
                    ],
                }
            )
    try:
        archive.restore_to(root / "stale")
    except ValueError as exc:
        if str(exc) != "current authority requires review":
            raise
        evidence["stale_history"] = "held for review"
    else:
        raise ValueError("stale generation served")
    latest = generation(live, archive, (SALE, 2, digest(artifact)))
    with deny_originals(
        root, (root / "live", folder_device, root / "replacement")
    ) as denied:
        fresh = archive.restore_to(root / "restored")
        with api(fresh, readonly) as client:
            for row, (url, data, saved) in zip(rows, paid, strict=True):
                row["restore"] = delivery(client.get(url, headers=headers), data, saved)
                row["restore_retry"] = delivery(
                    client.get(url, headers=headers), data, saved
                )
            missing = client.get(
                url.replace(url.split("/")[-2], "0" * 64), headers=headers
            )
            if missing.status_code != 404:
                raise ValueError("missing purchase delivered")
    print(
        json.dumps(
            {
                "versions": rows,
                "redelivery": True,
                "cross_version": 404,
                "other_tenant": 404,
                "missing": missing.status_code,
                "recovery": evidence,
                "paid_generation": latest.generation,
                "paid_denied": denied,
            }
        )
    )


if __name__ == "__main__":
    main()
