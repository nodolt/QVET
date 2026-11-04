from __future__ import annotations

import hashlib
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from qvet_autonomy.api.app import create_app
from qvet_autonomy.api.capture_worker import CaptureWorker
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.contracts.world_tile import WorldTileV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.channel_registry import load_schema_document
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.world.store import WorldGraphStore

from .test_enterprise_api import _auth, _chunk, _settings


class CaptureProcessingTests(unittest.TestCase):
    def test_authenticated_capture_publishes_tenant_scoped_dataset(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = _settings(root)
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                TestClient(create_app(settings)) as client,
            ):
                readers = {}
                sessions = {}
                for tenant, seed in (("tenant-a", 42), ("tenant-b", 43)):
                    access.create_tenant(tenant, tenant)
                    access.register_device(tenant, tenant)
                    readers[tenant] = _auth(
                        access.issue_api_key(
                            tenant_id=tenant,
                            role="CUSTOMER",
                            scopes=("world:read",),
                            label="integration",
                        ).token
                    )
                    device = _auth(
                        access.issue_api_key(
                            tenant_id=tenant,
                            role="CONTRIBUTOR",
                            scopes=("captures:write",),
                            label="integration",
                        ).token
                    )
                    mcap = root / f"{tenant}.mcap"
                    generate_deterministic_fixture(mcap, duration_s=2, seed=seed)
                    events = tuple(SessionReader(mcap).iter_events())
                    config = events[0].payload
                    session, sensor, firmware = (
                        str(config[key])
                        for key in (
                            "session_id",
                            "sensor_config_hash",
                            "firmware_version",
                        )
                    )
                    chunks = events_to_observation_chunks(
                        events,
                        session_id=session,
                        sensor_config_hash=sensor,
                        firmware_version=firmware,
                        max_events_per_chunk=80,
                    )
                    sessions[tenant] = (session, [chunk.chunk_id for chunk in chunks])
                    route = "/api/autonomy/v1/captures/sessions"
                    self.assertEqual(
                        client.post(
                            route,
                            headers=device,
                            json={
                                "session_id": session,
                                "device_id": tenant,
                                "expected_chunk_count": len(chunks),
                                "sensor_config_hash": sensor,
                                "firmware_version": firmware,
                                "created_at_ns": events[0].log_time_ns,
                            },
                        ).status_code,
                        201,
                    )
                    for chunk in reversed(chunks):
                        response = client.put(
                            f"{route}/{session}/chunks/{chunk.chunk_id}",
                            headers=device,
                            json=chunk.to_dict(),
                        )
                        self.assertEqual(response.status_code, 201, response.text)
                    response = client.post(
                        f"{route}/{session}/complete",
                        headers=device,
                        json={
                            "completed_at_ns": events[-1].log_time_ns,
                        },
                    )
                    self.assertEqual(response.json()["status"], "READY")

                with (
                    EnterpriseStore(
                        settings.enterprise_database_path, settings.capture_root
                    ) as reopened,
                    WorldGraphStore(settings.worldgraph_database_path) as world,
                ):
                    now = time.time_ns()
                    worker = CaptureWorker(
                        reopened, world, assume_aligned=True, clock=lambda: now
                    )
                    publish = world.publish

                    def interrupt(tile: WorldTileV1) -> None:
                        publish(tile)
                        raise sqlite3.OperationalError(
                            "interrupt before enterprise commit"
                        )

                    with patch.object(world, "publish", side_effect=interrupt):
                        self.assertEqual(worker.run_once(), "READY")
                    self.assertEqual(worker.run_once(), "PUBLISHED")
                    self.assertIsNone(worker.run_once())
                    now += 3_000_000_000
                    self.assertEqual(worker.run_once(), "PUBLISHED")
                    self.assertIsNone(worker.run_once())

                tiles = []
                for tenant, (session, chunks_ids) in sessions.items():
                    path = f"/api/autonomy/v1/world/datasets/{session}"
                    result = client.get(path, headers=readers[tenant])
                    self.assertEqual(result.status_code, 200, result.text)
                    self.assertEqual(
                        result.headers["cache-control"], "private, no-store"
                    )
                    payload = result.json()
                    Draft202012Validator(
                        load_schema_document("qvet.capture_dataset.v1.json")
                    ).validate(payload)
                    self.assertEqual(
                        hashlib.sha256(
                            canonical_json(payload["data"]).encode()
                        ).hexdigest(),
                        payload["data_sha256"],
                    )
                    self.assertEqual(payload["tile_version"], 1)
                    self.assertEqual(payload["data"]["input_chunk_ids"], chunks_ids)
                    self.assertTrue(payload["data"]["ego_trajectory"])
                    self.assertTrue(payload["data"]["features"])
                    first_pose = payload["data"]["ego_trajectory"][0]
                    self.assertEqual(
                        payload["data"]["ego_behavior_origin_wgs84"],
                        [
                            first_pose["lat_deg"],
                            first_pose["lon_deg"],
                            first_pose["alt_m"],
                        ],
                    )
                    self.assertIsInstance(
                        payload["data"]["ego_trajectory"][0]["timestamp_ns"], str
                    )
                    tiles.append(payload["tile_id"])
                    other = "tenant-a" if tenant == "tenant-b" else "tenant-b"
                    self.assertEqual(
                        client.get(path, headers=readers[other]).status_code, 404
                    )
                self.assertNotEqual(tiles[0], tiles[1])

    def test_lease_reacquisition_fences_stale_worker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as one,
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as two,
            ):
                one.create_tenant("tenant-a", "Tenant A")
                one.register_device("tenant-a", "device-a")
                one.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=1,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )
                one.store_chunk("tenant-a", _chunk())
                one.complete_capture_session("tenant-a", "session-a", 100)
                old = one.claim_capture(now_ns=101, lease_ns=10)
                assert old is not None
                self.assertIsNone(two.claim_capture(now_ns=110, lease_ns=10))
                new = two.claim_capture(now_ns=111, lease_ns=10)
                assert new is not None
                self.assertNotEqual(old.token, new.token)
                self.assertFalse(
                    one.fail_capture(old, "INVALID_CAPTURE", now_ns=112, retry=False)
                )
                self.assertTrue(
                    two.fail_capture(new, "INVALID_CAPTURE", now_ns=112, retry=False)
                )
                self.assertEqual(
                    one.capture_session("tenant-a", "session-a").status, "FAILED"
                )
                self.assertIsNone(one.claim_capture(now_ns=130, lease_ns=10))

    def test_corrupt_chunk_fails_without_publication(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = _settings(Path(directory))
            with (
                EnterpriseStore(
                    settings.enterprise_database_path, settings.capture_root
                ) as access,
                WorldGraphStore(settings.worldgraph_database_path) as world,
            ):
                access.create_tenant("tenant-a", "Tenant A")
                access.register_device("tenant-a", "device-a")
                access.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=1,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )
                access.store_chunk("tenant-a", _chunk())
                access.complete_capture_session("tenant-a", "session-a", 300)
                paths = list(settings.capture_root.rglob("*.json"))
                self.assertEqual(len(paths), 1)
                paths[0].write_bytes(b"{}")
                self.assertEqual(
                    CaptureWorker(access, world, assume_aligned=True).run_once(),
                    "FAILED",
                )
                self.assertEqual(
                    access.capture_processing_error("tenant-a", "session-a"),
                    "INVALID_OR_UNSUPPORTED_CAPTURE",
                )
                self.assertIsNone(access.get_capture_dataset("tenant-a", "session-a"))
