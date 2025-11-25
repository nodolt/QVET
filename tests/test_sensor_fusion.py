from __future__ import annotations

import unittest

from qvet_demo.perception.fusion.association import CameraRadarFusion, generalized_iou
from qvet_demo.perception.fusion.models import (
    BoundingBox2D,
    CameraDetection,
    ProjectedRadarTrack,
)
from qvet_demo.perception.fusion.privacy import VolatilePixelBuffer


class SensorFusionTests(unittest.TestCase):
    def test_generalized_iou_is_one_for_identical_boxes(self) -> None:
        box = BoundingBox2D(10.0, 10.0, 30.0, 30.0)
        self.assertAlmostEqual(generalized_iou(box, box), 1.0)

    def test_hungarian_assignment_fuses_tracks_without_pixel_data(self) -> None:
        cameras = (
            CameraDetection(
                "cam-a", BoundingBox2D(10, 10, 30, 30), "passenger_car", 0.96
            ),
            CameraDetection("cam-b", BoundingBox2D(70, 10, 95, 40), "bus", 0.91),
        )
        radars = (
            ProjectedRadarTrack(
                "radar-b",
                BoundingBox2D(69, 9, 96, 41),
                (20.0, 2.0, 1.0),
                (6.0, 0.0),
                ((1.0, 0.0), (0.0, 1.0)),
                "lane-west",
            ),
            ProjectedRadarTrack(
                "radar-a",
                BoundingBox2D(9, 9, 31, 31),
                (12.0, 1.0, 0.8),
                (4.0, 0.0),
                ((1.0, 0.0), (0.0, 1.0)),
                "lane-north",
            ),
        )

        fused = CameraRadarFusion(maximum_cost=3.0).fuse(
            cameras, radars, timestamp_us=50
        )

        self.assertEqual([track.track_id for track in fused], ["radar-a", "radar-b"])
        self.assertEqual(
            [track.classification for track in fused], ["passenger_car", "bus"]
        )
        self.assertEqual(fused[0].approach_lane, "lane-north")

    def test_volatile_pixel_buffer_zeroizes_memory(self) -> None:
        pixels = bytearray(b"sensitive-pixel-buffer")

        with VolatilePixelBuffer(pixels) as frame:
            self.assertEqual(frame.view[0], ord("s"))

        self.assertTrue(all(value == 0 for value in pixels))
        with self.assertRaises(RuntimeError):
            _ = frame.view


if __name__ == "__main__":
    unittest.main()
