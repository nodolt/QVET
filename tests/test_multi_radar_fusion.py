from __future__ import annotations

import unittest

from qvet_demo.contracts.radar import RadarCalibrationV1
from qvet_demo.contracts.track import TrackFrameV1, TrackV1
from qvet_demo.perception.radar.multi_radar_fusion import MultiRadarFusion


IDENTITY = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)


def frame(sensor_id: str, local_id: str, x_m: float, ts_ns: int) -> TrackFrameV1:
    return TrackFrameV1(
        node_id="QVET-NODE-001",
        frame_seq=1,
        ts_monotonic_ns=ts_ns,
        ts_utc_ns=1_800_000_000_000_000_000 + ts_ns,
        age_ms=0,
        confidence=0.95,
        valid=True,
        source_ids=(sensor_id,),
        tracks=(
            TrackV1(
                track_id=local_id,
                ts_monotonic_ns=ts_ns,
                ts_utc_ns=1_800_000_000_000_000_000 + ts_ns,
                age_ms=0,
                confidence=0.95,
                valid=True,
                x_m=x_m,
                y_m=2.0,
                z_m=0.5,
                vx_mps=8.0,
                vy_mps=0.0,
                position_covariance=(0.2, 0.0, 0.0, 0.2),
                source_mask=(sensor_id,),
            ),
        ),
    )


class MultiRadarFusionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.north = RadarCalibrationV1("RADAR-NORTH-01", "INT-1", IDENTITY, 0.05)
        self.west = RadarCalibrationV1("RADAR-WEST-01", "INT-1", IDENTITY, 0.05)
        self.fusion = MultiRadarFusion(mahalanobis_gate=9.21, maximum_track_age_ms=500)

    def test_overlapping_sectors_emit_one_track_with_both_sources(self) -> None:
        fused = self.fusion.fuse(
            (
                frame("RADAR-NORTH-01", "N-7", 20.0, 1_000_000_000),
                frame("RADAR-WEST-01", "W-9", 20.2, 1_001_000_000),
            ),
            (self.north, self.west),
            fusion_monotonic_ns=1_001_000_000,
            fusion_utc_ns=1_800_000_001_001_000_000,
        )

        self.assertEqual(len(fused.tracks), 1)
        self.assertEqual(
            fused.tracks[0].source_mask,
            ("RADAR-NORTH-01", "RADAR-WEST-01"),
        )

    def test_sector_handoff_preserves_global_track_identity(self) -> None:
        first = self.fusion.fuse(
            (frame("RADAR-NORTH-01", "N-7", 20.0, 1_000_000_000),),
            (self.north, self.west),
            fusion_monotonic_ns=1_000_000_000,
            fusion_utc_ns=1_800_000_001_000_000_000,
        )
        second = self.fusion.fuse(
            (frame("RADAR-WEST-01", "W-9", 20.8, 1_100_000_000),),
            (self.north, self.west),
            fusion_monotonic_ns=1_100_000_000,
            fusion_utc_ns=1_800_000_001_100_000_000,
        )

        self.assertEqual(len(second.tracks), 1)
        self.assertEqual(second.tracks[0].track_id, first.tracks[0].track_id)
        self.assertEqual(
            second.tracks[0].source_mask,
            ("RADAR-NORTH-01", "RADAR-WEST-01"),
        )


if __name__ == "__main__":
    unittest.main()
