from __future__ import annotations

import base64
import hashlib
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts.observation_chunk import ObservationChunkV1
from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1
from qvet_autonomy.world.store import WorldGraphStore


class IngestionStoreTests(unittest.TestCase):
    def test_concurrent_identical_uploads_leave_one_durable_chunk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "enterprise.sqlite3"
            captures = root / "captures"
            with EnterpriseStore(database, captures) as store:
                _register_device(store)
                store.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=1,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )

            def upload() -> bool:
                with EnterpriseStore(database, captures) as store:
                    return store.store_chunk("tenant-a", _chunk(0)).replayed

            barrier = Barrier(2)
            real_write_text = Path.write_text

            def synchronized_write_text(
                path: Path, data: str, **options: object
            ) -> int:
                written = real_write_text(path, data, **options)
                barrier.wait(timeout=5)
                return written

            with (
                patch("pathlib.Path.write_text", synchronized_write_text),
                ThreadPoolExecutor(max_workers=2) as executor,
            ):
                results = tuple(executor.map(lambda _: upload(), range(2)))

            self.assertEqual(sorted(results), [False, True])
            self.assertTrue(
                (captures / "tenant-a" / "session-a" / "chunk-000000.json").is_file()
            )

    def test_accepts_out_of_order_chunks_and_replays_identical_upload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "captures"
            ) as store:
                _register_device(store)
                store.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=2,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )
                second = store.store_chunk("tenant-a", _chunk(1))
                replay = store.store_chunk("tenant-a", _chunk(1))
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    store.complete_capture_session("tenant-a", "session-a", 200)
                first = store.store_chunk("tenant-a", _chunk(0))
                completed = store.complete_capture_session("tenant-a", "session-a", 201)

            self.assertFalse(second.replayed)
            self.assertTrue(replay.replayed)
            self.assertFalse(first.replayed)
            self.assertEqual(completed.status, "READY")
            self.assertEqual(completed.received_chunk_count, 2)

    def test_rejects_corruption_and_conflicting_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "captures"
            ) as store:
                _register_device(store)
                store.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=1,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )
                with self.assertRaisesRegex(ValueError, "checksum"):
                    store.store_chunk("tenant-a", _chunk(0, checksum="0" * 64))
                store.store_chunk("tenant-a", _chunk(0))
                with self.assertRaisesRegex(ValueError, "different payload"):
                    store.store_chunk("tenant-a", _chunk(0, payload=b"changed"))

    def test_publishes_completed_capture_once_with_exact_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with EnterpriseStore(
                root / "enterprise.sqlite3", root / "captures"
            ) as store:
                _register_device(store)
                store.start_capture_session(
                    tenant_id="tenant-a",
                    device_id="device-a",
                    session_id="session-a",
                    expected_chunk_count=1,
                    sensor_config_hash="config-a",
                    firmware_version="1.0.0",
                    created_at_ns=100,
                )
                store.store_chunk("tenant-a", _chunk(0))
                store.complete_capture_session("tenant-a", "session-a", 200)
                with WorldGraphStore(root / "worldgraph.sqlite3") as world:
                    published = store.publish_capture_tile(
                        tenant_id="tenant-a",
                        session_id="session-a",
                        tile=_tile(),
                        world_store=world,
                        processed_at_ns=300,
                    )
                    replay = store.publish_capture_tile(
                        tenant_id="tenant-a",
                        session_id="session-a",
                        tile=_tile(),
                        world_store=world,
                        processed_at_ns=301,
                    )
                    self.assertEqual(len(world.history(_tile().tile_id)), 1)

            self.assertFalse(published.replayed)
            self.assertTrue(replay.replayed)
            self.assertEqual(replay.session.status, "PUBLISHED")


def _register_device(store: EnterpriseStore) -> None:
    store.create_tenant("tenant-a", "Tenant A")
    store.register_device("tenant-a", "device-a")


def _chunk(
    index: int,
    *,
    payload: bytes | None = None,
    checksum: str | None = None,
) -> ObservationChunkV1:
    encoded = payload if payload is not None else f"payload-{index}".encode()
    digest = checksum if checksum is not None else hashlib.sha256(encoded).hexdigest()
    return ObservationChunkV1(
        session_id="session-a",
        chunk_id=f"chunk-{index:06d}",
        sequence_start=index * 10,
        sequence_end=index * 10 + 9,
        capture_start_ns=index * 100,
        capture_end_ns=index * 100 + 99,
        sensor_config_hash="config-a",
        firmware_version="1.0.0",
        codec="qvet.canonical-json/1",
        checksum_sha256=digest,
        payload_base64=base64.b64encode(encoded).decode("ascii"),
        uncompressed_size_bytes=len(encoded),
        compressed_size_bytes=len(encoded),
        confidence=1.0,
    )


def _tile() -> WorldTileV1:
    feature = WorldFeatureV1(
        feature_id="landmark:session-a",
        feature_type="STATIC_RADAR_LANDMARK",
        coordinate_frame="local_enu",
        geometry_xyz_m=((1.0, 2.0, 0.0),),
        first_seen_ns=100,
        last_seen_ns=200,
        observation_count=1,
        confidence=0.8,
        status="PUBLISHED",
        source_session_ids=("session-a",),
        source_chunk_ids=("chunk-000000",),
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
        input_chunk_ids=("chunk-000000",),
    )
