from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionReader, SessionReadError


class McapReplayTests(unittest.TestCase):
    def test_unsupported_schema_engine_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "fixture.mcap"
            generate_deterministic_fixture(capture, duration_s=0.5)
            with (
                patch.dict(os.environ, {"QVET_MCAP_SCHEMA_ENGINE": "unsupported"}),
                self.assertRaisesRegex(
                    SessionReadError, "unsupported MCAP schema engine"
                ),
            ):
                tuple(SessionReader(capture).iter_events())

    @unittest.skipUnless(find_spec("jsonschema_rs"), "requires the opt-in Rust wheel")
    def test_rust_engine_preserves_replay_bytes_and_rejects_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "fixture.mcap"
            generate_deterministic_fixture(capture, duration_s=1.0)
            with patch.dict(os.environ, {"QVET_MCAP_SCHEMA_ENGINE": "python"}):
                expected = tuple(SessionReader(capture).iter_events())
            with patch.dict(os.environ, {"QVET_MCAP_SCHEMA_ENGINE": "rust"}):
                self.assertEqual(tuple(SessionReader(capture).iter_events()), expected)
                damaged = bytearray(capture.read_bytes())
                damaged[len(damaged) // 2] ^= 0xFF
                capture.write_bytes(damaged)
                with self.assertRaises(SessionReadError):
                    tuple(SessionReader(capture).iter_events())

    def test_same_seed_produces_byte_identical_capture(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.mcap"
            second = Path(directory) / "second.mcap"

            generate_deterministic_fixture(first, duration_s=1.0, seed=42)
            generate_deterministic_fixture(second, duration_s=1.0, seed=42)

            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_round_trip_recovers_timestamp_order_and_builds_lineage_chunks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            generated = generate_deterministic_fixture(capture, duration_s=1.0, seed=7)

            reader = SessionReader(capture)
            events = tuple(reader.iter_events())
            summary = reader.summary()

            self.assertEqual(summary.total_frames, len(events))
            self.assertEqual(summary.radar_detections, generated.radar_detections)
            self.assertEqual(summary.pose_samples, 11)
            self.assertEqual(summary.health_samples, 2)
            self.assertEqual(
                tuple(event.log_time_ns for event in events),
                tuple(sorted(event.log_time_ns for event in events)),
            )
            self.assertEqual(
                {event.topic for event in events},
                {
                    "/qvet/radar",
                    "/qvet/gnss",
                    "/qvet/imu",
                    "/qvet/device_health",
                    "/qvet/device_config",
                },
            )

            chunks = events_to_observation_chunks(
                events,
                session_id=generated.session_id,
                sensor_config_hash=generated.sensor_config_hash,
                firmware_version=generated.firmware_version,
                max_events_per_chunk=50,
            )
            self.assertGreater(len(chunks), 1)
            self.assertEqual(chunks[0].sequence_start, events[0].sequence)
            self.assertEqual(chunks[-1].sequence_end, events[-1].sequence)
            for chunk in chunks:
                payload = base64.b64decode(chunk.payload_base64, validate=True)
                self.assertEqual(
                    hashlib.sha256(payload).hexdigest(), chunk.checksum_sha256
                )
                self.assertEqual(chunk.uncompressed_size_bytes, len(payload))

    def test_capture_pose_velocity_is_the_derivative_of_position(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "kinematics.mcap"
            generate_deterministic_fixture(capture, duration_s=10.0, seed=42)
            pose_events = tuple(
                event
                for event in SessionReader(capture).iter_events()
                if event.topic == "/qvet/gnss"
            )
            for index in (10, 30, 60, 80, 90):
                before = pose_events[index - 1].payload
                current = pose_events[index].payload
                after = pose_events[index + 1].payload
                elapsed_s = (after["utc_ns"] - before["utc_ns"]) / 1_000_000_000.0
                latitude_m = (after["lat_deg"] - before["lat_deg"]) * 111_320.0
                longitude_m = (
                    (after["lon_deg"] - before["lon_deg"])
                    * 111_320.0
                    * math.cos(math.radians(41.7151))
                )
                velocity = current["velocity_enu_mps"]
                self.assertAlmostEqual(longitude_m / elapsed_s, velocity[0], delta=0.01)
                self.assertAlmostEqual(latitude_m / elapsed_s, velocity[1], delta=0.01)

    def test_corrupted_capture_raises_descriptive_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "session.mcap"
            generate_deterministic_fixture(capture, duration_s=1.0, seed=11)
            damaged = bytearray(capture.read_bytes())
            damaged[len(damaged) // 2] ^= 0xFF
            capture.write_bytes(damaged)

            with self.assertRaisesRegex(SessionReadError, "corrupt|CRC|decode"):
                tuple(SessionReader(capture).iter_events())

    def test_capture_and_replay_cli_commands(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "cli-session.mcap"
            created = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "capture-fixture",
                    "--output",
                    str(capture),
                    "--duration",
                    "1",
                    "--seed",
                    "42",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(created.returncode, 0, created.stderr)
            self.assertTrue(capture.is_file())

            replayed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "qvet_autonomy.cli",
                    "replay",
                    "--input",
                    str(capture),
                    "--json",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(replayed.returncode, 0, replayed.stderr)
            summary = json.loads(replayed.stdout)
            self.assertGreater(summary["total_frames"], 0)
            self.assertGreater(summary["radar_detections"], 0)
            self.assertEqual(summary["pose_samples"], 11)


if __name__ == "__main__":
    unittest.main()
