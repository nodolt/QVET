"""MCAP, signed replay and overlap checks for the multisensor capture channel."""

from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.ingest.capture_geometry import validate_capture_geometry
from qvet_autonomy.ingest.pipeline import (
    decode_observation_chunk,
    events_to_observation_chunks,
)
from qvet_autonomy.replay.fixture import generate_deterministic_fixture
from qvet_autonomy.replay.session_reader import SessionEvent, SessionReader
from qvet_autonomy.replay.session_writer import SessionWriter


class MultisensorCaptureTests(unittest.TestCase):
    def test_lidar_survives_mcap_and_the_same_signed_chunk_codec(self) -> None:
        frame: dict[str, JsonValue] = {
            "schema": "qvet.lidar_frame/1",
            "session_id": "capture",
            "sensor_id": "lidar",
            "frame_seq": 3,
            "utc_ns": 1_000_000_000,
            "clock_uncertainty_ns": 1_000_000,
            "coordinate_frame": "lidar_sensor",
            "points": [{"offset_ns": -10_000_000, "xyz_mm": [4200, -1200, 500]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.mcap"
            with SessionWriter(path) as writer:
                writer.write_lidar(frame)
            (event,) = tuple(SessionReader(path).iter_events())
            self.assertEqual(event.topic, "/qvet/lidar")
            self.assertEqual(event.payload, frame)
            (chunk,) = events_to_observation_chunks(
                (event,),
                session_id="capture",
                sensor_config_hash="config",
                firmware_version="fixture",
            )
            self.assertEqual(decode_observation_chunk(chunk, max_events=1), (event,))

    def test_selected_lidar_profile_refuses_missing_unposed_or_mismatched_data(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            radar_path = Path(directory) / "radar.mcap"
            generate_deterministic_fixture(radar_path, duration_s=0.2)
            events = tuple(SessionReader(radar_path).iter_events())
        with self.assertRaisesRegex(ValueError, "configured LiDAR is missing"):
            validate_capture_geometry(events, lidar_sensor_id="installed")
        stamp = events[0].log_time_ns
        frame = SessionEvent(
            "/qvet/lidar",
            "qvet.lidar_frame/1",
            stamp,
            stamp,
            len(events),
            {
                "sensor_id": "installed",
                "utc_ns": stamp,
                "frame_seq": 1,
                "clock_uncertainty_ns": 1_000_000,
                "points": [{"offset_ns": -1, "xyz_mm": [4000, 100, 100]}],
            },
            b"",
        )
        with self.assertRaisesRegex(ValueError, "synchronized GNSS bracket"):
            validate_capture_geometry((*events, frame), lidar_sensor_id="installed")
        with self.assertRaisesRegex(ValueError, "sensor identity"):
            validate_capture_geometry((*events, frame), lidar_sensor_id="other")
        on_pose = replace(
            frame,
            payload={
                **frame.payload,
                "points": [
                    {"offset_ns": 0, "xyz_mm": [4000, 100, 100]},
                ],
            },
        )
        self.assertEqual(
            len(
                validate_capture_geometry(
                    (*events, on_pose), lidar_sensor_id="installed"
                )
            ),
            3,
        )
        with self.assertRaisesRegex(ValueError, "sequence"):
            validate_capture_geometry(
                (*events, on_pose, on_pose), lidar_sensor_id="installed"
            )
