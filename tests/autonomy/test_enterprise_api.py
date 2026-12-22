from __future__ import annotations

import base64
import gzip
import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore


class EnterpriseApiTests(unittest.TestCase):
    def test_chunk_coding_limits_before_storage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as store,
                TestClient(create_app(settings)) as client,
            ):
                store.create_tenant("fleet", "Fleet")
                store.register_device("fleet", "device-a")
                key = store.issue_api_key(
                    tenant_id="fleet",
                    role="CONTRIBUTOR",
                    scopes=("captures:write",),
                    label="writer",
                )
                root = "/api/autonomy/v1/captures/sessions"
                headers = {**_auth(key.token), "Content-Type": "application/json"}
                self.assertEqual(
                    client.post(
                        root, headers=headers, json=_session_request()
                    ).status_code,
                    201,
                )
                url = root + "/session-a/chunks/chunk-000000"
                raw = _chunk().to_json().encode()
                encoded = gzip.compress(raw)
                for coding, body, expected in (
                    ("br", raw, 415),
                    ("gzip, gzip", encoded, 415),
                    ("gzip", encoded[:-1], 400),
                    ("gzip", encoded + encoded, 400),
                    ("gzip", encoded + b"extra", 400),
                    ("gzip", gzip.compress(b" " * (8 * 1024**2) + raw), 413),
                ):
                    with self.subTest(coding=coding, size=len(body)):
                        response = client.put(
                            url,
                            headers={**headers, "Content-Encoding": coding},
                            content=body,
                        )
                        self.assertEqual(response.status_code, expected)
                        self.assertEqual(
                            "Accept-Encoding" in response.headers, expected == 415
                        )
                self.assertEqual(
                    store.capture_session("fleet", "session-a").received_chunk_count, 0
                )

    def test_extent_coverage_paginates_entitled_matches(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            sample = _tile()
            geometry = replace(sample.features[0], geometry_xyz_m=((1000.0, 0.0, 0.0),))
            tiles = tuple(
                replace(
                    sample,
                    tile_id=f"tile:enu:0:0:{suffix * 64}",
                    features=(geometry,),
                )
                for suffix in "abc"
            )
            with (
                WorldGraphStore(settings.worldgraph_database_path) as world,
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
            ):
                for tile in tiles:
                    world.publish(tile)
                access.create_tenant("tenant-b", "Tenant B")
                key = access.issue_api_key(
                    tenant_id="tenant-b",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="integration",
                )
                access.grant_tile("tenant-b", tiles[1].tile_id)
                access.grant_tile("tenant-b", tiles[2].tile_id)
            with TestClient(create_app(settings)) as client:
                params = {
                    "minLatitude": -0.001,
                    "maxLatitude": 0.001,
                    "minLongitude": 0.008,
                    "maxLongitude": 0.010,
                    "pageSize": 1,
                }
                endpoint = "/api/autonomy/v1/world/coverage"
                legacy = client.get(endpoint, params=params, headers=_auth(key.token))
                first = client.get(
                    endpoint,
                    params={**params, "match": "extent"},
                    headers=_auth(key.token),
                )
                past_end = client.get(
                    endpoint,
                    params={**params, "match": "extent", "page": 3},
                    headers=_auth(key.token),
                )
            self.assertEqual(legacy.json()["data"], [])
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.headers["Cache-Control"], "private, no-store")
            self.assertEqual(
                [tile["tile_id"] for tile in first.json()["data"]], [tiles[1].tile_id]
            )
            self.assertEqual(first.json()["pagination"]["totalItems"], 2)
            self.assertEqual(past_end.json()["data"], [])
            self.assertEqual(past_end.json()["pagination"]["totalItems"], 2)

    def test_rejects_request_bodies_above_the_service_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            body = b'{"padding":"' + (b"x" * (8 * 1024 * 1024)) + b'"}'
            with TestClient(create_app(settings)) as client:
                response = client.post(
                    "/api/autonomy/v1/campaigns",
                    content=body,
                    headers={"Content-Type": "application/json"},
                )

            self.assertEqual(response.status_code, 413)
            self.assertEqual(
                response.json(),
                {
                    "error": {
                        "code": "REQUEST_TOO_LARGE",
                        "message": "The request body exceeds the service limit",
                    }
                },
            )

    def test_rejects_role_scope_escalation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                with self.assertRaisesRegex(ValueError, "role"):
                    store.issue_api_key(
                        tenant_id="tenant-a",
                        role="CONTRIBUTOR",
                        scopes=("world:read",),
                        label="overprivileged",
                    )

    def test_authenticates_and_isolates_worldgraph_by_tenant(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = _settings(root)
            tile = _tile()
            with WorldGraphStore(settings.worldgraph_database_path) as world:
                world.publish(tile)
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                store.create_tenant("tenant-b", "Tenant B")
                key_a = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="integration",
                )
                key_b = store.issue_api_key(
                    tenant_id="tenant-b",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="integration",
                )
                campaign_key = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CUSTOMER",
                    scopes=("campaigns:read",),
                    label="campaigns",
                )
                store.grant_tile("tenant-a", tile.tile_id)

            with TestClient(create_app(settings)) as client:
                path = f"/api/autonomy/v1/world/tiles/{tile.tile_id}"
                with self.assertLogs(level="INFO") as logs:
                    unauthenticated = client.get(path)
                    wrong_scope = client.get(path, headers=_auth(campaign_key.token))
                    forbidden = client.get(path, headers=_auth(key_b.token))
                    authorized = client.get(path, headers=_auth(key_a.token))

            self.assertEqual(wrong_scope.status_code, 403)
            self.assertEqual(wrong_scope.json()["error"]["code"], "FORBIDDEN")
            for key in (campaign_key, key_a, key_b):
                self.assertFalse(any(key.token in line for line in logs.output))
                for response in (unauthenticated, wrong_scope, forbidden, authorized):
                    self.assertFalse(key.token in response.text)
                    self.assertFalse(key.token in str(response.headers))

            self.assertEqual(unauthenticated.status_code, 401)
            self.assertEqual(unauthenticated.json()["error"]["code"], "UNAUTHORIZED")
            self.assertEqual(forbidden.status_code, 404)
            self.assertEqual(authorized.status_code, 200)
            self.assertEqual(authorized.json()["tile_id"], tile.tile_id)

    def test_exposes_health_readiness_and_openapi(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with TestClient(create_app(settings)) as client:
                live = client.get("/health/live")
                ready = client.get("/health/ready")
                schema = client.get("/openapi.json")

            self.assertEqual(live.json(), {"status": "ok"})
            self.assertEqual(ready.status_code, 200)
            self.assertEqual(ready.json()["status"], "ready")
            self.assertIn("/api/autonomy/v1/world/coverage", schema.json()["paths"])

    def test_rate_limits_authenticated_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = _settings(root, request_limit=1)
            tile = _tile()
            with WorldGraphStore(settings.worldgraph_database_path) as world:
                world.publish(tile)
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                key = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="limited",
                )
                store.grant_tile("tenant-a", tile.tile_id)
            path = f"/api/autonomy/v1/world/tiles/{tile.tile_id}"
            with TestClient(create_app(settings)) as client:
                first = client.get(path, headers=_auth(key.token))
                limited = client.get(path, headers=_auth(key.token))

            self.assertEqual(first.status_code, 200)
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.json()["error"]["code"], "RATE_LIMITED")

    def test_contributor_uploads_and_completes_a_capture(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                store.register_device("tenant-a", "device-a")
                key = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CONTRIBUTOR",
                    scopes=("captures:read", "captures:write"),
                    label="device",
                )
            with TestClient(create_app(settings)) as client:
                created = client.post(
                    "/api/autonomy/v1/captures/sessions",
                    headers=_auth(key.token),
                    json=_session_request(),
                )
                uploaded = client.put(
                    "/api/autonomy/v1/captures/sessions/session-a/chunks/chunk-000000",
                    headers=_auth(key.token),
                    json=_chunk().to_dict(),
                )
                completed = client.post(
                    "/api/autonomy/v1/captures/sessions/session-a/complete",
                    headers=_auth(key.token),
                    json={"completed_at_ns": 300},
                )

            self.assertEqual(created.status_code, 201)
            self.assertEqual(uploaded.status_code, 201)
            self.assertEqual(completed.status_code, 200)
            self.assertEqual(completed.json()["status"], "READY")

    def test_campaign_reads_enforce_ownership(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
                workflow.register_campaign(
                    campaign_id="campaign-a",
                    budget_atomic=10_000_000,
                    max_bounty_atomic=2_500_000,
                    created_at_ns=100,
                    expires_at_ns=10_000,
                )
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                store.create_tenant("tenant-b", "Tenant B")
                key_a = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CUSTOMER",
                    scopes=("campaigns:read",),
                    label="customer-a",
                )
                key_b = store.issue_api_key(
                    tenant_id="tenant-b",
                    role="CUSTOMER",
                    scopes=("campaigns:read",),
                    label="customer-b",
                )
                store.assign_campaign("tenant-a", "campaign-a")
            with TestClient(create_app(settings)) as client:
                path = "/api/autonomy/v1/campaigns/campaign-a"
                authorized = client.get(path, headers=_auth(key_a.token))
                hidden = client.get(path, headers=_auth(key_b.token))

            self.assertEqual(authorized.status_code, 200)
            self.assertEqual(authorized.json()["campaign"]["campaign_id"], "campaign-a")
            self.assertEqual(hidden.status_code, 404)

    def test_only_one_tenant_may_create_campaign_with_same_terms(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                headers = []
                for tenant in ("tenant-a", "tenant-b"):
                    store.create_tenant(tenant, tenant)
                    key = store.issue_api_key(
                        tenant_id=tenant,
                        role="CUSTOMER",
                        scopes=("campaigns:read", "campaigns:write"),
                        label=tenant,
                    )
                    headers.append(_auth(key.token))
            path = "/api/autonomy/v1/campaigns"
            terms = {
                "campaign_id": "campaign-race",
                "budget_atomic": 1000,
                "max_bounty_atomic": 200,
                "created_at_ns": 100,
                "expires_at_ns": 1000,
            }
            with (
                TestClient(create_app(settings)) as client,
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                results = list(
                    pool.map(
                        lambda auth: client.post(path, headers=auth, json=terms),
                        headers,
                    )
                )
                self.assertEqual(
                    sorted(result.status_code for result in results), [201, 409]
                )
                winner = next(
                    index
                    for index, result in enumerate(results)
                    if result.status_code == 201
                )
                self.assertEqual(
                    client.get(
                        path + "/campaign-race", headers=headers[1 - winner]
                    ).status_code,
                    404,
                )
                self.assertEqual(
                    client.post(path, headers=headers[winner], json=terms).status_code,
                    201,
                )
                with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
                    workflow.register_campaign(
                        campaign_id="operator-only",
                        budget_atomic=1000,
                        max_bounty_atomic=200,
                        created_at_ns=100,
                        expires_at_ns=1000,
                    )
                unowned = client.post(
                    path,
                    headers=headers[winner],
                    json={**terms, "campaign_id": "operator-only"},
                )
                self.assertEqual(unowned.status_code, 409)
                self.assertEqual(
                    client.get(
                        path + "/operator-only", headers=headers[winner]
                    ).status_code,
                    404,
                )

    def test_customer_creates_and_reads_campaign(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as store:
                store.create_tenant("tenant-a", "Tenant A")
                key = store.issue_api_key(
                    tenant_id="tenant-a",
                    role="CUSTOMER",
                    scopes=("campaigns:read", "campaigns:write"),
                    label="customer",
                )
            payload = {
                "campaign_id": "campaign-a",
                "budget_atomic": 10_000_000,
                "max_bounty_atomic": 2_500_000,
                "created_at_ns": 100,
                "expires_at_ns": 10_000,
            }
            with TestClient(create_app(settings)) as client:
                created = client.post(
                    "/api/autonomy/v1/campaigns", headers=_auth(key.token), json=payload
                )
                retrieved = client.get(
                    "/api/autonomy/v1/campaigns/campaign-a", headers=_auth(key.token)
                )
                malformed = client.post(
                    "/api/autonomy/v1/campaigns",
                    headers=_auth(key.token),
                    json={**payload, "budget_atomic": True},
                )

            self.assertEqual(created.status_code, 201)
            self.assertEqual(retrieved.status_code, 200)
            self.assertEqual(
                retrieved.json()["campaign"]["available_atomic"], 10_000_000
            )
            self.assertEqual(malformed.status_code, 422)
            self.assertEqual(
                malformed.json(),
                {
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "message": "The request payload is invalid",
                    }
                },
            )


def _settings(root: Path, request_limit: int = 120) -> ApiSettings:
    return ApiSettings(
        enterprise_database_path=root / "enterprise.sqlite3",
        workflow_database_path=root / "workflow.sqlite3",
        worldgraph_database_path=root / "worldgraph.sqlite3",
        capture_root=root / "captures",
        request_limit_per_minute=request_limit,
    )


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _session_request() -> dict[str, object]:
    return {
        "device_id": "device-a",
        "session_id": "session-a",
        "expected_chunk_count": 1,
        "sensor_config_hash": "config-a",
        "firmware_version": "1.0.0",
        "created_at_ns": 100,
    }


def _chunk() -> ObservationChunkV1:
    payload = b"capture-payload"
    return ObservationChunkV1(
        session_id="session-a",
        chunk_id="chunk-000000",
        sequence_start=0,
        sequence_end=9,
        capture_start_ns=100,
        capture_end_ns=200,
        sensor_config_hash="config-a",
        firmware_version="1.0.0",
        codec="qvet.canonical-json/1",
        checksum_sha256=hashlib.sha256(payload).hexdigest(),
        payload_base64=base64.b64encode(payload).decode("ascii"),
        uncompressed_size_bytes=len(payload),
        compressed_size_bytes=len(payload),
        confidence=1.0,
    )


def _tile() -> WorldTileV1:
    feature = WorldFeatureV1(
        feature_id="landmark:a",
        feature_type="STATIC_RADAR_LANDMARK",
        coordinate_frame="local_enu",
        geometry_xyz_m=((1.0, 2.0, 0.0),),
        first_seen_ns=100,
        last_seen_ns=200,
        observation_count=3,
        confidence=0.8,
        status="PUBLISHED",
        source_session_ids=("session-a",),
        source_chunk_ids=("chunk-a",),
    )
    return WorldTileV1(
        tile_id="tile:enu:41.715100:44.827100",
        version=1,
        parent_version=None,
        produced_at_ns=200,
        observation_from_ns=100,
        observation_to_ns=200,
        coordinate_frame="local_enu",
        features=(feature,),
        freshness_score=1.0,
        latest_useful_observation_ns=200,
        confidence=0.8,
        source_count=1,
        pipeline_version="test/1",
        input_session_ids=("session-a",),
        input_chunk_ids=("chunk-a",),
    )
