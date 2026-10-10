from __future__ import annotations

import csv
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from qvet_autonomy.ingest.boreas import (
    BOREAS_ATTRIBUTION,
    BOREAS_LICENSE,
    decode_boreas_radar_png,
    ingest_boreas_session,
)
from qvet_autonomy.replay.session_reader import SessionReader


def _write_grayscale_png(path: Path, rows: list[bytes]) -> None:
    width = len(rows[0])
    height = len(rows)
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return (
            len(payload).to_bytes(4, "big")
            + body
            + (zlib.crc32(body) & 0xFFFFFFFF).to_bytes(4, "big")
        )

    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class BoreasIngestTests(unittest.TestCase):
    def test_classic_navtech_png_preserves_missing_doppler_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "1606417097528152.png"
            timestamp = 1_606_417_097_528_152
            encoder = 1_400
            metadata = timestamp.to_bytes(8, "little") + encoder.to_bytes(
                2, "little"
            ) + b"\x00"
            _write_grayscale_png(
                path,
                [metadata + bytes((0, 12, 220, 32))],
            )

            scan = decode_boreas_radar_png(path, power_threshold=0.5)

            self.assertEqual(scan.timestamp_us, timestamp)
            self.assertEqual(len(scan.detections), 1)
            detection = scan.detections[0]
            self.assertIsNone(detection.radial_velocity_mps)
            self.assertEqual(detection.radial_velocity_confidence, 0.0)
            self.assertGreater(detection.power_db, 0.0)

    def test_real_sensor_bridge_writes_attributed_schema_valid_mcap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "boreas-test-sequence"
            radar = root / "radar"
            applanix = root / "applanix"
            radar.mkdir(parents=True)
            applanix.mkdir()
            with (radar / "1606417097528152.csv").open(
                "w", encoding="utf-8", newline=""
            ) as stream:
                writer = csv.writer(stream)
                writer.writerow(
                    (
                        "range_m",
                        "azimuth_rad",
                        "elevation_rad",
                        "doppler_velocity_mps",
                        "power_db",
                    )
                )
                writer.writerow((12.5, 0.25, 0.0, -2.0, 18.0))
            (applanix / "gps_post_process.csv").write_text(
                "GPSTime,easting,northing,altitude,vel_east,vel_north,vel_up,"
                "roll,pitch,heading,angvel_z,angvel_y,angvel_x,accelz,accely,"
                "accelx,latitude,longitude\n"
                "1606417097.528152,0,0,0,1,2,0,0,0,0.2,0,0,0,0,0,0,"
                "0.764142628551,-1.386911466655\n",
                encoding="utf-8",
            )
            (applanix / "imu.csv").write_text(
                "GPSTime,angvel_z,angvel_y,angvel_x,accelz,accely,accelx\n"
                "1606417097.528152,0.1,0.2,0.3,9.7,0.4,0.5\n",
                encoding="utf-8",
            )
            output = Path(directory) / "boreas.mcap"

            result = ingest_boreas_session(root, output)
            events = tuple(SessionReader(output).iter_events())

            self.assertEqual(result.source_license, BOREAS_LICENSE)
            self.assertEqual(result.source_attribution, BOREAS_ATTRIBUTION)
            self.assertEqual(result.radar_frames, 1)
            config = next(
                event.payload
                for event in events
                if event.topic == "/qvet/device_config"
            )
            self.assertEqual(config["source_license"], "CC BY 4.0")
            self.assertEqual(
                config["source_attribution"], "Boreas Autonomous Driving Dataset"
            )
            radar_event = next(
                event.payload for event in events if event.topic == "/qvet/radar"
            )
            point = radar_event["radar_frame"]["points"][0]
            self.assertEqual(point["radial_velocity_mps"], -2.0)
            self.assertEqual(point["radial_velocity_confidence"], 1.0)


if __name__ == "__main__":
    unittest.main()
