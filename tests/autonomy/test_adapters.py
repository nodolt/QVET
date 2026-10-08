from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from qvet_autonomy.adapters.geojson_export import world_tile_to_geojson
from qvet_autonomy.adapters.ros_radar import (
    export_mcap_to_ros,
    observation_chunk_to_ros,
)
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.world.tile_builder import build_world_tile


class AutonomyAdapterTests(unittest.TestCase):
    def test_ros_export_matches_radar_msgs_shapes_and_chunk_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            fixture = generate_deterministic_fixture(
                capture,
                duration_s=0.5,
                seed=42,
            )
            events = tuple(SessionReader(capture).iter_events())
            chunks = events_to_observation_chunks(
                events,
                session_id=fixture.session_id,
                sensor_config_hash=fixture.sensor_config_hash,
                firmware_version=fixture.firmware_version,
                max_events_per_chunk=len(events),
            )

            chunk_messages = observation_chunk_to_ros(chunks[0])
            exported = export_mcap_to_ros(capture)
            scans = exported["scans"]
            tracks = exported["tracks"]

            self.assertGreater(len(chunk_messages), 0)
            self.assertIsInstance(scans, list)
            self.assertIsInstance(tracks, list)
            self.assertEqual(len(scans), len(chunk_messages))
            self.assertEqual(len(tracks), len(chunk_messages))
            first_scan = scans[0]
            first_tracks = tracks[0]
            self.assertEqual(
                first_scan["ros_message_type"],
                "radar_msgs/msg/RadarScan",
            )
            self.assertEqual(
                first_tracks["ros_message_type"],
                "radar_msgs/msg/RadarTracks",
            )
            self.assertEqual(first_scan["header"]["frame_id"], "radar_sensor")
            self.assertGreater(len(first_scan["returns"]), 0)
            self.assertEqual(
                len(first_tracks["tracks"][0]["position_covariance"]),
                6,
            )
            self.assertEqual(
                len(first_tracks["tracks"][0]["velocity_covariance"]),
                6,
            )

    def test_geojson_export_reprojects_world_features_to_wgs84(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            generate_deterministic_fixture(capture, duration_s=1.0, seed=8)
            tile = build_world_tile(capture)

            geojson = world_tile_to_geojson(tile, reference_alt_m=464.0)
            features = geojson["features"]
            metadata = geojson["qvet_metadata"]

            self.assertEqual(geojson["type"], "FeatureCollection")
            self.assertIsInstance(features, list)
            self.assertEqual(len(features), len(tile.features))
            self.assertEqual(metadata["coordinate_frame"], "WGS84")
            self.assertEqual(metadata["source_coordinate_frame"], "local_enu")
            for feature in features:
                self.assertEqual(feature["type"], "Feature")
                self.assertIn(
                    feature["geometry"]["type"],
                    {"Point", "LineString", "MultiPoint"},
                )

    def test_export_cli_commands_write_ros_and_geojson_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture = root / "session.mcap"
            tile_path = root / "tile.json"
            ros_path = root / "radar.json"
            geojson_path = root / "tile.geojson"
            generate_deterministic_fixture(capture, duration_s=0.5, seed=11)
            tile_path.write_text(build_world_tile(capture).to_json(), encoding="utf-8")

            ros_result = _run_cli(
                "export-ros",
                "--input",
                str(capture),
                "--output",
                str(ros_path),
            )
            geojson_result = _run_cli(
                "export-geojson",
                "--input-tile",
                str(tile_path),
                "--output",
                str(geojson_path),
            )

            self.assertEqual(ros_result.returncode, 0, ros_result.stderr)
            self.assertEqual(geojson_result.returncode, 0, geojson_result.stderr)
            self.assertEqual(
                json.loads(ros_path.read_text())["schema"],
                "qvet.ros_radar_export/1",
            )
            self.assertEqual(
                json.loads(geojson_path.read_text())["type"],
                "FeatureCollection",
            )


def _run_cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "qvet_autonomy.cli", *arguments],
        check=False,
        capture_output=True,
        text=True,
    )


if __name__ == "__main__":
    unittest.main()
