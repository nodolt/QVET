"""Ordinary release checks against the real in-process enterprise application."""

from __future__ import annotations

import base64
import csv
import hashlib
import inspect
import json
import logging
import os
import sqlite3
import time
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from starlette.routing import Route

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.corridor_checkout import LocalCheckout
from qvet_autonomy.api.corridors import CorridorSpec, publish_corridor
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore
from scripts.pilot_contract import fingerprint
from scripts.solana.test_capture_marketplace import prepare

from .release_policy import FRAMEWORK, POLICY, cases, key, route
from .test_corridor_checkout import LocalRpc, payment
from .test_corridor_releases import TILE
from .test_enterprise_api import _auth, _chunk, _session_request, _settings
from .test_world_store import _tile

FLEET = "local-validator-tenant"
SPONSOR = "local-validator-sponsor"
DEVICE = "local-validator-device"
CONTRACT = "f023c2a2958afe1d35891248f0cebfd9faed98613695e8f469b1ef11fb356914"


def check_routes(app: FastAPI) -> None:
    expected = {route(op): op.scope for op in POLICY}
    registered: dict[tuple[str, str], str] = {}
    implicit: set[tuple[str, str]] = set()
    for item in app.routes:
        methods = getattr(item, "methods", None)
        if not methods or not isinstance(item, Route):
            raise AssertionError("Unclassified route")
        for method in methods:
            pair = key(method, item.path)
            if pair in registered or pair in implicit:
                raise AssertionError("Duplicate route")
            if isinstance(item, APIRoute):
                required = [
                    inspect.getclosurevars(dep.call).nonlocals["scope"]
                    for dep in item.dependant.dependencies
                    if inspect.isfunction(dep.call)
                    and "scope" in inspect.getclosurevars(dep.call).nonlocals
                ]
                if len(required) > 1:
                    raise AssertionError("Ambiguous permissions")
                registered[pair] = required[0] if required else ""
            else:
                implicit.add(pair)
    actual: dict[tuple[str, str], str] = {}
    with TestClient(app) as client:
        doc = client.get("/openapi.json").raise_for_status().json()
    for path, ops in doc["paths"].items():
        for method, operation in ops.items():
            pair = key(method, path)
            scope = operation.get("x-qvet-scope", "")
            if pair in actual or operation.get("security") != (
                [{"EnterpriseBearer": []}] if scope else None
            ):
                raise AssertionError("Contract access mismatch")
            actual[pair] = scope
    if (
        len(expected) != len(POLICY)
        or implicit != FRAMEWORK
        or registered != expected
        or actual != expected
        or fingerprint(doc) != CONTRACT
    ):
        raise AssertionError("Route, scope or wire contract drift")


def state(settings: ApiSettings, rpc: LocalRpc) -> bytes:
    # Read only explicitly named business tables, never identity or audit data.
    digest = hashlib.sha256(str(rpc.sends).encode())
    for path, tables in (
        (
            settings.enterprise_database_path,
            (
                "capture_sessions",
                "capture_chunks",
                "tile_entitlements",
                "corridor_releases",
                "corridor_purchases",
                "corridor_sponsored_attempts",
            ),
        ),
        (
            settings.worldgraph_database_path,
            ("world_tile_versions", "world_tile_latest"),
        ),
        (settings.workflow_database_path, ("campaigns", "missions", "settlements")),
    ):
        with closing(sqlite3.connect(path)) as db:
            for table in tables:
                for row in sorted(map(repr, db.execute(f"SELECT * FROM {table}"))):
                    digest.update(row.encode())
    return digest.digest()


class ApiMatrix(unittest.TestCase):
    def test_routes(self) -> None:
        with TemporaryDirectory() as tmp:
            check_routes(create_app(_settings(Path(tmp))))

    def test_business_cases(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            proof = prepare(root, "matrix-campaign", 10_000_000, 2_500_000)
            cfg = replace(_settings(root), capture_root=root / "chunks")
            rpc = LocalRpc()
            mint, merchant = Pubkey.new_unique(), Pubkey.new_unique()
            checkout = LocalCheckout(
                rpc, rpc.genesis, mint, merchant, "http://127.0.0.1:8080"
            )
            with (
                EnterpriseStore(cfg.enterprise_database_path, cfg.capture_root) as db,
                WorldGraphStore(cfg.worldgraph_database_path) as world,
                TestClient(create_app(cfg, checkout=checkout)) as client,
            ):
                with AutonomyWorkflowStore(cfg.workflow_database_path) as workflow:
                    cell = workflow.mapping_mission(
                        "local-validator-mission"
                    ).target_h3_cells[0]
                db.register_device(FLEET, "device-a")
                db.register_device(SPONSOR, "device-b")
                world.publish(
                    _tile(session="matrix-session", chunk="matrix-chunk", tile_id=TILE)
                )
                db.grant_tile(FLEET, TILE)
                manifest = publish_corridor(
                    db,
                    world,
                    CorridorSpec(
                        "matrix-road",
                        1,
                        FLEET,
                        "local_test",
                        "fixture",
                        "local-fixture-rights",
                        ((TILE, 1),),
                        10000,
                    ),
                    now_ns=500,
                )
                now = time.time_ns()
                expires = now + 300_000_000_000
                args = {
                    "campaign_id": "new-campaign",
                    "session_id": "session-a",
                    "chunk_id": "chunk-000000",
                    "mission_id": "local-validator-mission",
                    "device_id": DEVICE,
                    "tile_id": TILE,
                    "release_id": "matrix-road",
                    "version": "1",
                }
                payer = Keypair()
                payloads: dict[str, object] = {
                    "/campaigns": {
                        "campaign_id": "new-campaign",
                        "budget_atomic": 100000,
                        "max_bounty_atomic": 25000,
                        "created_at_ns": now,
                        "expires_at_ns": expires,
                    },
                    "/campaigns/{campaign_id}/missions": {
                        "mission_id": "new-mission",
                        "target_h3_cells": ["872830828ffffff"],
                        "created_at_ns": str(now),
                        "valid_from_ns": str(now),
                        "valid_until_ns": str(expires),
                        "minimum_quality_bps": 4000,
                        "budget_atomic": 70000,
                        "max_bounty_atomic": 20000,
                    },
                    "/missions/{mission_id}/collection-advice": {
                        "byte_budget": 1000,
                        "spend_budget_atomic": 2500000,
                        "candidates": [
                            {
                                "opportunity_id": "test",
                                "cell": cell,
                                "observed_at_ns": str(now),
                                "expected_quality_bps": 9000,
                                "wire_bytes": 500,
                            }
                        ],
                    },
                    "/captures/sessions": _session_request(),
                    "/captures/sessions/{session_id}/chunks/{chunk_id}": _chunk().to_dict(),
                    "/captures/sessions/{session_id}/complete": {
                        "completed_at_ns": 300
                    },
                    "/corridors/{release_id}/{version}/purchase": {
                        "payer": str(payer.pubkey())
                    },
                }
                result: list[dict[str, object]] = []
                secrets: set[str] = set()

                def token(org: str, perm: str, bound: bool = False) -> str:
                    value = db.issue_api_key(
                        tenant_id=org,
                        role="CONTRIBUTOR"
                        if perm.startswith("captures")
                        else "CUSTOMER",
                        scopes=(perm,),
                        label="matrix",
                        device_id=DEVICE if bound else None,
                    ).token
                    secrets.add(value)
                    return value

                for op in POLICY:
                    org = (
                        SPONSOR
                        if op.scope.startswith("campaigns") or "purchase" in op.path
                        else FLEET
                    )
                    method, template = route(op)
                    if "datasets" in template:
                        args["session_id"] = proof["capture_session_id"]
                    url = template.format(**args)
                    if op.path == "/world/coverage":
                        url += "?minLatitude=-89&maxLatitude=89&minLongitude=-179&maxLongitude=179"
                    if op.path.endswith("/coverage") and "missions" in template:
                        url += "?max_age_seconds=3600"
                    for case, want in cases(op).items():
                        row: dict[str, object] = {
                            "method": method,
                            "path": template,
                            "scope": op.scope,
                            "ownership": op.owner,
                            "case": case,
                            "expected": want,
                            "observed": 0,
                            "test_id": f"ApiMatrix/{method}/{template}/{case}",
                            "result": "fail",
                        }
                        result.append(row)
                        with self.subTest(operation=op.path, case=case):
                            marker = uuid4().hex
                            secrets.add(marker)
                            headers = {"X-Client-Trace": marker}
                            body = payloads.get(op.path)
                            if case == "scope":
                                headers.update(
                                    _auth(
                                        token(
                                            org,
                                            "campaigns:read"
                                            if op.scope != "campaigns:read"
                                            else "world:read",
                                        )
                                    )
                                )
                            elif case == "allowed":
                                headers.update(_auth(token(org, op.scope)))
                            elif case == "other":
                                bound = op.owner == "device"
                                headers.update(
                                    _auth(
                                        token(
                                            FLEET
                                            if org == SPONSOR or bound
                                            else SPONSOR,
                                            op.scope,
                                            bound,
                                        )
                                    )
                                )
                            before = state(cfg, rpc)
                            with self.assertLogs(level=logging.INFO) as logs:
                                reply = client.request(
                                    method, url, headers=headers, json=body
                                )
                            row["observed"] = reply.status_code
                            self.assertEqual(reply.status_code, want)
                            data = reply.json()
                            private = set(secrets)
                            for k in ("payment-response", "payment-required"):
                                if k in reply.headers:
                                    private.add(reply.headers[k])
                            events = [
                                e.diagnostic
                                for e in logs.records
                                if hasattr(e, "diagnostic")
                            ]
                            output = (
                                repr([vars(e) for e in logs.records])
                                + repr(logs.output)
                                + json.dumps(events)
                            )
                            self.assertFalse(
                                any(m in output for m in private), "private diagnostic"
                            )
                            self.assertFalse(
                                any(
                                    m in repr(reply.headers) + reply.text
                                    for m in secrets
                                ),
                                "private response",
                            )
                            self.assertEqual(len(events), 1)
                            self.assertTrue(
                                set(events[0]) == {"status", "operation", "request_id"}
                                and events[0]["status"] == want
                                and events[0]["request_id"]
                                == reply.headers["x-request-id"]
                            )
                            if want in {401, 403, 404, 409}:
                                self.assertTrue(
                                    before == state(cfg, rpc),
                                    "denial changed business state",
                                )
                                self.assertTrue(
                                    set(data) == {"error"}
                                    and set(data["error"]) == {"code", "message"}
                                    and bool(data["error"]["message"])
                                )
                                if case in {"missing", "scope"}:
                                    self.assertTrue(
                                        data["error"]["code"]
                                        == (
                                            "FORBIDDEN"
                                            if case == "scope"
                                            else "UNAUTHORIZED"
                                        )
                                    )
                            elif case == "public":
                                self.assertTrue(data == {"status": op.shape})
                            else:
                                self.assertTrue(op.shape in data, "response contract")
                                if op.shape == "pagination":
                                    self.assertTrue(
                                        any(t["tile_id"] == TILE for t in data["data"])
                                        == (case == "allowed")
                                    )
                                if op.shape == "features":
                                    self.assertTrue(
                                        hashlib.sha256(reply.content).hexdigest()
                                        == manifest["artifact_sha256"]
                                    )
                                if want == 402:
                                    self.assertTrue(
                                        json.loads(
                                            base64.b64decode(
                                                reply.headers["payment-required"]
                                            )
                                        )
                                        == data
                                    )
                                    if case == "allowed":
                                        args["purchase_id"] = data["resource"][
                                            "url"
                                        ].split("/")[-2]
                                        signed = payment(data, payer, mint, merchant)
                                        secrets.add(signed)
                                        rpc.timeout_after_send = False
                                        resource = (
                                            "/api/autonomy/v1/corridor-purchases/"
                                            + args["purchase_id"]
                                            + "/artifact"
                                        )
                                        with self.assertLogs(
                                            level=logging.INFO
                                        ) as payment_logs:
                                            submitted = client.get(
                                                resource,
                                                headers={
                                                    **headers,
                                                    "PAYMENT-SIGNATURE": signed,
                                                },
                                            )
                                        diagnostic = repr(
                                            [vars(e) for e in payment_logs.records]
                                        )
                                        self.assertFalse(
                                            any(
                                                m
                                                in diagnostic
                                                + repr(submitted.headers)
                                                + submitted.text
                                                for m in private | {signed}
                                            ),
                                            "private payment submission",
                                        )
                                        self.assertEqual(submitted.status_code, 202)
                                        rpc.finalized = True
                                if "purchase_id" in template:
                                    receipt = json.loads(
                                        base64.b64decode(
                                            reply.headers["payment-response"]
                                        )
                                    )
                                    self.assertTrue(
                                        receipt["payer"] == str(payer.pubkey())
                                        and receipt["success"] is True
                                        and bool(receipt["transaction"])
                                        and isinstance(
                                            receipt["extensions"]["qvet"][
                                                "finalizedSlot"
                                            ],
                                            int,
                                        )
                                    )
                                    self.assertEqual(rpc.sends, 1)
                            row["result"] = "pass"
                if dest := os.environ.get("QVET_API_CASES"):
                    with Path(dest).open("x", encoding="utf8", newline="") as stream:
                        writer = csv.DictWriter(stream, fieldnames=list(result[0]))
                        writer.writeheader()
                        writer.writerows(result)
