from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.localization.geo import WGS84_A_M, WGS84_F, wgs84_to_enu
from qvet_autonomy.localization.pose import interpolate_pose
from qvet_autonomy.perception.static_landmarks import (
    compensate_radial_velocity,
    is_static_reflection,
)
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.world.tile_builder import build_world_tile


SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "schemas"
    / "autonomy"
    / "qvet.world_tile.v1.json"
)


def _pose(
    *, timestamp_ns: int, latitude_deg: float, longitude_deg: float, yaw_rad: float
) -> MobilePoseV1:
    return MobilePoseV1(
        session_id="session-localization",
        seq=timestamp_ns,
        device_monotonic_ns=timestamp_ns,
        utc_ns=timestamp_ns,
        utc_uncertainty_ns=50,
        utc_confidence=1.0,
        lat_deg=latitude_deg,
        lon_deg=longitude_deg,
        alt_m=100.0,
        position_confidence=1.0,
        orientation_enu_xyzw=(
            0.0,
            0.0,
            math.sin(yaw_rad / 2.0),
            math.cos(yaw_rad / 2.0),
        ),
        orientation_confidence=1.0,
        velocity_enu_mps=(0.0, 10.0, 0.0),
        velocity_confidence=1.0,
        position_covariance_m2=(0.1, 0.0, 0.0, 0.1, 0.0, 0.2),
        orientation_covariance_rad2=(0.01, 0.0, 0.0, 0.01, 0.0, 0.02),
        source="test",
    )


class WorldTileTests(unittest.TestCase):
    def test_wgs84_projection_matches_known_equatorial_vectors(self) -> None:
        eccentricity_sq = WGS84_F * (2.0 - WGS84_F)
        meridian_radius_m = WGS84_A_M * (1.0 - eccentricity_sq)
        east_longitude_deg = math.degrees(1.0 / WGS84_A_M)
        north_latitude_deg = math.degrees(1.0 / meridian_radius_m)

        east = wgs84_to_enu(0.0, east_longitude_deg, 0.0, 0.0, 0.0, 0.0)
        north = wgs84_to_enu(north_latitude_deg, 0.0, 0.0, 0.0, 0.0, 0.0)
        up = wgs84_to_enu(0.0, 0.0, 10.0, 0.0, 0.0, 0.0)

        self.assertAlmostEqual(east[0], 1.0, places=7)
        self.assertAlmostEqual(east[1], 0.0, places=7)
        self.assertAlmostEqual(north[1], 1.0, places=7)
        self.assertAlmostEqual(up[2], 10.0, places=7)

    def test_pose_interpolation_is_deterministic_and_clamps_boundaries(self) -> None:
        first = _pose(
            timestamp_ns=100,
            latitude_deg=41.0,
            longitude_deg=44.0,
            yaw_rad=0.0,
        )
        second = _pose(
            timestamp_ns=200,
            latitude_deg=43.0,
            longitude_deg=46.0,
            yaw_rad=math.pi / 2.0,
        )

        midpoint = interpolate_pose((first, second), 150)
        before = interpolate_pose((first, second), 50)
        after = interpolate_pose((first, second), 250)

        self.assertEqual(midpoint.time_ns, 150)
        self.assertAlmostEqual(midpoint.lat_deg, 42.0)
        self.assertAlmostEqual(midpoint.lon_deg, 45.0)
        self.assertAlmostEqual(midpoint.orientation_enu_xyzw[2], math.sin(math.pi / 8.0))
        self.assertAlmostEqual(midpoint.orientation_enu_xyzw[3], math.cos(math.pi / 8.0))
        self.assertEqual(before.lat_deg, first.lat_deg)
        self.assertEqual(after.lat_deg, second.lat_deg)
        self.assertEqual(midpoint, interpolate_pose((first, second), 150))

    def test_doppler_compensation_separates_static_and_dynamic_points(self) -> None:
        static_velocity = compensate_radial_velocity(
            radial_velocity_mps=-10.0,
            ego_velocity_enu_mps=(0.0, 10.0, 0.0),
            ray_unit_enu=(0.0, 1.0, 0.0),
        )
        dynamic_velocity = compensate_radial_velocity(
            radial_velocity_mps=-7.0,
            ego_velocity_enu_mps=(0.0, 10.0, 0.0),
            ray_unit_enu=(0.0, 1.0, 0.0),
        )

        self.assertAlmostEqual(static_velocity, 0.0)
        self.assertTrue(is_static_reflection(static_velocity))
        self.assertFalse(is_static_reflection(dynamic_velocity))

    def test_fixture_builds_deterministic_schema_valid_tile_with_lineage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            fixture = generate_deterministic_fixture(
                capture, duration_s=2.0, seed=42
            )
            events = tuple(SessionReader(capture).iter_events())
            chunks = events_to_observation_chunks(
                events,
                session_id=fixture.session_id,
                sensor_config_hash=fixture.sensor_config_hash,
                firmware_version=fixture.firmware_version,
            )

            tile = build_world_tile(capture)
            repeated = build_world_tile(capture)

            schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(tile.to_dict())
            self.assertEqual(tile, repeated)
            self.assertEqual(tile.version, 1)
            self.assertEqual(tile.coordinate_frame, "local_enu")
            self.assertEqual(tile.input_session_ids, (fixture.session_id,))
            self.assertEqual(
                tile.input_chunk_ids, tuple(chunk.chunk_id for chunk in chunks)
            )
            self.assertGreater(len(tile.features), 0)
            self.assertTrue(
                all(feature.observation_count >= 3 for feature in tile.features)
            )
            self.assertTrue(
                all(
                    feature.coordinate_frame == "local_enu"
                    for feature in tile.features
                )
            )

    def test_build_world_cli_writes_tile_and_json_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            output = Path(directory) / "tile.json"
            generate_deterministic_fixture(capture, duration_s=2.0, seed=9)

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "build-world",
                    "--input",
                    str(capture),
                    "--output",
                    str(output),
                    "--json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            payload = json.loads(output.read_text(encoding="utf-8"))
            schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(payload)
            self.assertEqual(summary["tile_id"], payload["tile_id"])
            self.assertEqual(summary["feature_count"], len(payload["features"]))
            self.assertEqual(summary["freshness_score"], 1.0)
            self.assertIn("bounds", summary)
            self.assertIn("observation_window", summary)


if __name__ == "__main__":
    unittest.main()
