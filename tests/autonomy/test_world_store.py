from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.contracts.world_tile import WorldFeatureV1, WorldTileV1
from qvet_autonomy.world.store import WorldGraphStore


class WorldGraphStoreTests(unittest.TestCase):
    def test_publishes_incremental_versions_and_preserves_feature_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "worldgraph.sqlite3"
            with WorldGraphStore(path) as store:
                first = store.publish(_tile(session="session-a", chunk="chunk-a"))
                second = store.publish(
                    _tile(
                        session="session-b",
                        chunk="chunk-b",
                        produced_at_ns=300,
                        observation_count=5,
                        confidence=0.9,
                    ),
                    expected_parent_version=1,
                )
                latest = store.latest("tile:enu:41.715100:44.827100")
                history = store.history("tile:enu:41.715100:44.827100")

            self.assertFalse(first.replayed)
            self.assertFalse(second.replayed)
            self.assertEqual(second.tile.version, 2)
            self.assertEqual(second.tile.parent_version, 1)
            self.assertEqual(latest, second.tile)
            self.assertEqual(tuple(tile.version for tile in history), (1, 2))
            feature = latest.features[0]
            self.assertEqual(feature.feature_id, "landmark:stable-001")
            self.assertEqual(feature.observation_count, 8)
            self.assertEqual(feature.first_seen_ns, 100)
            self.assertEqual(feature.last_seen_ns, 300)
            self.assertEqual(feature.source_session_ids, ("session-a", "session-b"))
            self.assertEqual(feature.source_chunk_ids, ("chunk-a", "chunk-b"))

    def test_duplicate_source_replays_without_creating_a_version(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            WorldGraphStore(Path(directory) / "worldgraph.sqlite3") as store,
        ):
            tile = _tile(session="session-a", chunk="chunk-a")
            first = store.publish(tile)
            replay = store.publish(tile)

            self.assertFalse(first.replayed)
            self.assertTrue(replay.replayed)
            self.assertEqual(replay.tile, first.tile)
            self.assertEqual(len(store.history(tile.tile_id)), 1)
            with self.assertRaisesRegex(ValueError, "lineage"):
                store.publish(
                    _tile(
                        session="session-a",
                        chunk="chunk-a",
                        confidence=0.9,
                    )
                )

    def test_rejects_partial_duplicate_lineage_and_stale_concurrent_parent(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "worldgraph.sqlite3"
            with WorldGraphStore(path) as first_writer:
                first_writer.publish(_tile(session="session-a", chunk="chunk-a"))
                with self.assertRaisesRegex(ValueError, "lineage"):
                    first_writer.publish(
                        _tile(
                            session="session-b",
                            chunk="chunk-a",
                            produced_at_ns=250,
                        )
                    )
                first_writer.publish(
                    _tile(
                        session="session-b",
                        chunk="chunk-b",
                        produced_at_ns=300,
                    ),
                    expected_parent_version=1,
                )
                with self.assertRaisesRegex(ValueError, "parent version"):
                    first_writer.publish(
                        _tile(
                            session="session-c",
                            chunk="chunk-c",
                            produced_at_ns=400,
                        ),
                        expected_parent_version=1,
                    )

    def test_queries_latest_tiles_through_geographic_rtree(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with WorldGraphStore(Path(directory) / "worldgraph.sqlite3") as store:
                tbilisi = _tile(session="session-a", chunk="chunk-a")
                batumi = _tile(
                    session="session-b",
                    chunk="chunk-b",
                    tile_id="tile:enu:41.616800:41.636700",
                )
                store.publish(tbilisi)
                store.publish(batumi)

                local = store.query_geographic_coverage(
                    min_latitude=41.7,
                    max_latitude=41.8,
                    min_longitude=44.7,
                    max_longitude=44.9,
                )

            self.assertEqual(local, (tbilisi,))


def _tile(
    *,
    session: str,
    chunk: str,
    tile_id: str = "tile:enu:41.715100:44.827100",
    produced_at_ns: int = 200,
    observation_count: int = 3,
    confidence: float = 0.8,
) -> WorldTileV1:
    feature = WorldFeatureV1(
        feature_id="landmark:stable-001",
        feature_type="STATIC_RADAR_LANDMARK",
        coordinate_frame="local_enu",
        geometry_xyz_m=((1.0, 2.0, 0.0),),
        first_seen_ns=produced_at_ns - 100,
        last_seen_ns=produced_at_ns,
        observation_count=observation_count,
        confidence=confidence,
        status="PUBLISHED",
        source_session_ids=(session,),
        source_chunk_ids=(chunk,),
    )
    return WorldTileV1(
        tile_id=tile_id,
        version=1,
        parent_version=None,
        produced_at_ns=produced_at_ns,
        observation_from_ns=produced_at_ns - 100,
        observation_to_ns=produced_at_ns,
        coordinate_frame="local_enu",
        features=(feature,),
        freshness_score=1.0,
        latest_useful_observation_ns=produced_at_ns,
        confidence=confidence,
        source_count=1,
        pipeline_version="test-world/1",
        input_session_ids=(session,),
        input_chunk_ids=(chunk,),
    )


if __name__ == "__main__":
    unittest.main()
