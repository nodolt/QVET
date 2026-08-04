from __future__ import annotations

import asyncio
import struct
import tracemalloc
import unittest
from pathlib import Path

from qvet_demo.perception.radar.hardware_driver import (
    CanRadarDecoder,
    CanCaptureRecord,
    CanRadarFrame,
    RadarBinaryCaptureDecoder,
    RadarIngestDriver,
    RadarPacketError,
    SyntheticRadarFrameSource,
    TiMmWavePacketDecoder,
    TiCaptureRecord,
)


MAGIC_WORD = bytes((2, 1, 4, 3, 6, 5, 8, 7))
RAW_FIXTURE = Path(__file__).parent / "fixtures" / "radar_packets_raw.bin"


def build_ti_packet(frame_number: int, *, corrupt_length: bool = False) -> bytes:
    points = struct.pack("<ffffffff", 10.0, 1.0, 0.5, 2.0, 20.0, -2.0, 1.0, -3.0)
    side_info = struct.pack("<hhhh", 180, 70, 220, 80)
    rcs = struct.pack("<ff", 8.5, 12.25)
    tlvs = b"".join(
        (
            struct.pack("<II", 1, len(points)) + points,
            struct.pack("<II", 7, len(side_info)) + side_info,
            struct.pack("<II", 0x51564554, len(rcs)) + rcs,
        )
    )
    total_length = 40 + len(tlvs) + (4 if corrupt_length else 0)
    header = MAGIC_WORD + struct.pack(
        "<8I",
        0x05040001,
        total_length,
        0xA6843,
        frame_number,
        1_000_000,
        2,
        3,
        0,
    )
    return header + tlvs


class RadarDriverTests(unittest.TestCase):
    def test_physical_binary_fixture_preserves_exact_ti_and_can_vectors(self) -> None:
        capture = RadarBinaryCaptureDecoder().decode(RAW_FIXTURE.read_bytes())

        self.assertEqual(len(capture.records), 4)
        self.assertEqual(len(capture.ti_packets), 1)
        self.assertEqual(len(capture.can_frames), 3)
        ti_record = capture.ti_packets[0]
        self.assertIsInstance(ti_record, TiCaptureRecord)
        packet = TiMmWavePacketDecoder().decode(ti_record.packet)
        self.assertEqual(packet.frame_number, 7_201)
        self.assertEqual(packet.firmware_version, "5.5.0.2")
        self.assertEqual(len(packet.frame.points), 2)
        expected_ti = (
            (18.25, -3.5, 0.75, 7.25, 21.5, 10.25),
            (42.0, 5.25, 1.2, -2.5, 17.8, 15.5),
        )
        for point, expected in zip(packet.frame.points, expected_ti, strict=True):
            x, y, z = point.cartesian
            self.assertAlmostEqual(x, expected[0], places=4)
            self.assertAlmostEqual(y, expected[1], places=4)
            self.assertAlmostEqual(z, expected[2], places=4)
            self.assertAlmostEqual(point.radial_velocity_mps, expected[3], places=4)
            self.assertAlmostEqual(point.snr_db, expected[4], places=4)
            self.assertAlmostEqual(point.rcs_dbsm, expected[5], places=4)

        can_decoder = CanRadarDecoder()
        targets = tuple(
            target
            for record in capture.can_frames
            if isinstance(record, CanCaptureRecord)
            for target in can_decoder.decode(record.frame)
        )
        self.assertEqual(tuple(target.target_id for target in targets), (41, 73))
        self.assertAlmostEqual(targets[0].range_m, 68.4)
        self.assertAlmostEqual(targets[0].azimuth_deg, -7.25)
        self.assertAlmostEqual(targets[0].elevation_deg, 1.5)
        self.assertAlmostEqual(targets[0].radial_velocity_mps, 9.1)
        self.assertAlmostEqual(targets[0].snr_db, 22.1)
        self.assertAlmostEqual(targets[1].range_m, 123.4)
        self.assertAlmostEqual(targets[1].snr_db, 18.4)

    def test_physical_fixture_crc_rejects_corruption_without_memory_growth(self) -> None:
        payload = RAW_FIXTURE.read_bytes()
        corrupted = bytearray(payload)
        corrupted[-1] ^= 0xFF
        decoder = RadarBinaryCaptureDecoder()
        with self.assertRaises(RadarPacketError):
            decoder.decode(bytes(corrupted))

        tracemalloc.start()
        for _ in range(500):
            decoder.decode(payload)
        baseline, _ = tracemalloc.get_traced_memory()
        for _ in range(500):
            decoder.decode(payload)
        current, _ = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        self.assertLess(current - baseline, 65_536)

    def test_ti_tlv_decoder_extracts_coordinates_velocity_snr_and_rcs(self) -> None:
        decoded = TiMmWavePacketDecoder().decode(build_ti_packet(41))

        self.assertEqual(decoded.frame_number, 41)
        self.assertEqual(len(decoded.frame.points), 2)
        first = decoded.frame.points[0]
        self.assertAlmostEqual(first.cartesian[0], 10.0, places=5)
        self.assertAlmostEqual(first.radial_velocity_mps, 2.0)
        self.assertAlmostEqual(first.snr_db, 18.0)
        self.assertAlmostEqual(first.rcs_dbsm, 8.5)

    def test_ti_tlv_decoder_rejects_corrupt_and_truncated_packets(self) -> None:
        decoder = TiMmWavePacketDecoder()

        with self.assertRaises(RadarPacketError):
            decoder.decode(build_ti_packet(1, corrupt_length=True))
        with self.assertRaises(RadarPacketError):
            decoder.decode(build_ti_packet(1)[:-3])
        with self.assertRaises(RadarPacketError):
            decoder.decode(b"not-a-radar-packet")

    def test_can_fd_decoder_extracts_complete_target(self) -> None:
        payload = struct.pack("<HHhhhhh", 73, 12_340, 1_250, -175, -320, 184, 95)
        frame = CanRadarFrame(
            arbitration_id=0x18FF7000 | 73,
            data=payload,
            timestamp_us=9_000,
            is_fd=True,
        )

        targets = CanRadarDecoder().decode(frame)

        self.assertEqual(len(targets), 1)
        target = targets[0]
        self.assertEqual(target.target_id, 73)
        self.assertAlmostEqual(target.range_m, 123.4)
        self.assertAlmostEqual(target.azimuth_deg, 12.5)
        self.assertAlmostEqual(target.elevation_deg, -1.75)
        self.assertAlmostEqual(target.radial_velocity_mps, -3.2)
        self.assertAlmostEqual(target.snr_db, 18.4)
        self.assertAlmostEqual(target.rcs_dbsm, 9.5)

    def test_classical_can_fragments_emit_only_after_both_halves_arrive(self) -> None:
        decoder = CanRadarDecoder()
        kinematics = CanRadarFrame(
            0x18FF5000 | 9,
            struct.pack("<HHhh", 9, 4_500, -800, 625),
            1_000,
            False,
        )
        quality = CanRadarFrame(
            0x18FF6000 | 9,
            struct.pack("<Hhhh", 9, 125, 170, -35),
            1_010,
            False,
        )

        self.assertEqual(decoder.decode(kinematics), ())
        result = decoder.decode(quality)

        self.assertEqual(len(result), 1)
        self.assertAlmostEqual(result[0].range_m, 45.0)
        self.assertAlmostEqual(result[0].elevation_deg, 1.25)

    def test_ingest_ring_buffer_counts_sensor_and_overflow_drops(self) -> None:
        async def packets():
            for frame_number in (1, 2, 5, 6):
                yield build_ti_packet(frame_number)

        driver = RadarIngestDriver(buffer_capacity=2)
        asyncio.run(driver.ingest_ti_packets(packets()))

        self.assertEqual(tuple(item.frame_number for item in driver.frames), (5, 6))
        self.assertEqual(driver.stats.sensor_packet_drops, 2)
        self.assertEqual(driver.stats.buffer_overwrites, 2)
        self.assertEqual(driver.stats.decoded_packets, 4)

    def test_simulated_sensor_fallback_generates_100_hz_clutter_frames(self) -> None:
        async def collect():
            source = SyntheticRadarFrameSource(seed=9, rate_hz=100, realtime=False)
            return [frame async for frame in source.frames(limit=3)]

        frames = asyncio.run(collect())

        self.assertEqual(len(frames), 3)
        self.assertEqual(
            tuple(frame.timestamp_us for frame in frames), (0, 10_000, 20_000)
        )
        self.assertTrue(all(len(frame.points) >= 64 for frame in frames))


if __name__ == "__main__":
    unittest.main()
