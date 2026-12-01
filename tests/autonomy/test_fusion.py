import unittest
from importlib.util import find_spec

if find_spec("scipy") is None:
    raise unittest.SkipTest("multimodal replay requires the research environment")

import numpy as np

from qvet_autonomy.perception.fusion import Detection, FusionTracker
from qvet_autonomy.world.occupancy_examples import examples, frame_cells


def observed(sensor: str, east: float, north: float = 0.0) -> Detection:
    return Detection(sensor, east, north, 0.3 if sensor == "lidar" else 0.8, "fixture")


class FusionTests(unittest.TestCase):
    def test_reobservation_uses_sweep_after_input_availability_and_keeps_missingness(
        self,
    ) -> None:
        same = np.array([[1.2, 2.5]])
        other = np.array([[8.2, 4.0]])
        frames = [
            frame_cells(100, 160, None, same, 90),
            frame_cells(170, 185, None, other, 150),
            frame_cells(190, 220, None, same, 180),
        ]
        first = next(row for row in examples(frames) if row["frame_ns"] == 100)
        self.assertEqual(first["target_start_ns"], 180)
        self.assertEqual(first["radar_present"], 0)
        self.assertEqual(first["prior_lidar_returns"], 0)
        self.assertTrue(first["reobserved"])

    def test_radar_updates_an_existing_lidar_track_and_position(self) -> None:
        tracker = FusionTracker()
        self.assertEqual(tracker.advance(1_000_000_000, [observed("lidar", 0.0)]), [])
        lidar = tracker.advance(1_100_000_000, [observed("lidar", 0.2)])[0]
        joint = tracker.advance(1_170_000_000, [observed("radar", 1.2)])[0]
        self.assertEqual(joint.track_id, lidar.track_id)
        self.assertEqual(joint.modalities, 3)
        self.assertGreater(joint.east, lidar.east)
        self.assertIsNone(joint.measured_range_rate_mps)

    def test_track_coasts_without_accepting_clutter_and_retires_after_gap(self) -> None:
        tracker = FusionTracker()
        tracker.advance(1_000_000_000, [observed("radar", 0)])
        active = tracker.advance(1_200_000_000, [observed("radar", 0.1)])[0]
        coast = tracker.advance(1_500_000_000, [observed("lidar", 50)])[0]
        self.assertEqual(coast.track_id, active.track_id)
        self.assertEqual(coast.modalities, 1)
        self.assertTrue(coast.coasting)
        self.assertEqual(tracker.advance(2_100_000_000, []), [])

    def test_crossing_during_dropout_keeps_both_track_identities(self) -> None:
        tracker = FusionTracker()
        tracker.advance(
            1_000_000_000, [observed("lidar", -2.4), observed("lidar", 2.4)]
        )
        confirmed = tracker.advance(
            1_200_000_000, [observed("lidar", -1.6), observed("lidar", 1.6)]
        )
        eastbound, westbound = (track.track_id for track in confirmed)
        tracker.advance(
            1_400_000_000, [observed("radar", -0.8), observed("radar", 0.8)]
        )
        coasting = tracker.advance(1_600_000_000, [])
        self.assertEqual({track.track_id for track in coasting}, {eastbound, westbound})
        self.assertTrue(all(track.coasting for track in coasting))
        resumed = {
            track.track_id: track
            for track in tracker.advance(
                1_800_000_000, [observed("lidar", -0.8), observed("lidar", 0.8)]
            )
        }
        self.assertEqual(set(resumed), {eastbound, westbound})
        self.assertGreater(resumed[eastbound].east, 0.0)
        self.assertLess(resumed[westbound].east, 0.0)
        self.assertFalse(any(track.coasting for track in resumed.values()))

    def test_rejects_clock_regression_and_invalid_uncertainty(self) -> None:
        tracker = FusionTracker()
        tracker.advance(1_000_000_000, [])
        with self.assertRaises(ValueError):
            tracker.advance(999_999_999, [])
        with self.assertRaises(ValueError):
            Detection("radar", 0, 0, float("nan"), "fixture")

    def test_doppler_only_updates_radial_component_with_ego_compensation(self) -> None:
        tracker = FusionTracker()
        tracker.advance(1_000_000_000, [observed("lidar", 12)])
        measurement = Detection(
            "radar", 12, 0, 0.8, "fixture", range_rate=(3.0, 0.2, 0.0, 0.0, 2.0, 0.0)
        )
        output = tracker.advance(1_050_000_000, [measurement])[0]
        self.assertAlmostEqual(output.east_mps, 5.0, delta=0.1)
        self.assertAlmostEqual(output.north_mps, 0.0, delta=0.01)
        self.assertEqual(output.measured_range_rate_mps, 3.0)
