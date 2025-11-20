from __future__ import annotations

import unittest

from qvet_demo.perception.radar.clustering import RadarDbscan
from qvet_demo.perception.radar.models import RadarPoint, TrackLifecycle
from qvet_demo.perception.radar.pipeline import RadarPerceptionPipeline
from qvet_demo.perception.radar.synthetic import (
    SyntheticRadarGenerator,
    SyntheticTarget,
    WeatherCondition,
)
from qvet_demo.perception.radar.tracking import MotionModel, MultiObjectTracker


class RadarPipelineTests(unittest.TestCase):
    def test_dbscan_filters_ground_and_low_snr_clutter(self) -> None:
        points = [
            RadarPoint.from_cartesian(10.0 + index * 0.1, 2.0, 0.8, 5.0, 12.0, 18.0)
            for index in range(5)
        ]
        points.extend(
            [
                RadarPoint.from_cartesian(40.0, 20.0, 0.0, 0.0, -15.0, 1.0),
                RadarPoint.from_cartesian(1.0, 1.0, 0.02, 0.0, 3.0, 20.0),
            ]
        )
        clusterer = RadarDbscan(
            epsilon_meters=0.7, minimum_points=3, minimum_snr_db=6.0
        )

        clusters = clusterer.cluster(points)

        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].point_count, 5)
        self.assertAlmostEqual(clusters[0].centroid_x, 10.2)

    def test_synthetic_stream_is_reproducible_in_adverse_weather(self) -> None:
        target = SyntheticTarget(
            "vehicle-1", x=30.0, y=2.0, vx=8.0, vy=0.0, rcs_dbsm=12.0
        )
        first = SyntheticRadarGenerator(seed=42).frame(
            (target,), timestamp_us=1_000_000, weather=WeatherCondition.HEAVY_RAIN
        )
        second = SyntheticRadarGenerator(seed=42).frame(
            (target,), timestamp_us=1_000_000, weather=WeatherCondition.HEAVY_RAIN
        )

        self.assertEqual(first, second)
        self.assertGreater(len(first.points), 4)

    def test_tracker_lifecycle_confirms_coasts_and_deletes_tracks(self) -> None:
        points = tuple(
            RadarPoint.from_cartesian(15.0 + index * 0.05, 1.0, 0.7, 4.0, 10.0, 20.0)
            for index in range(5)
        )
        cluster = RadarDbscan(epsilon_meters=0.5, minimum_points=3).cluster(points)[0]
        tracker = MultiObjectTracker(
            confirmation_hits=2,
            maximum_misses=1,
            association_gate_meters=3.0,
            motion_model=MotionModel.CONSTANT_VELOCITY,
        )

        tentative = tracker.update((cluster,), timestamp_us=1_000_000)
        confirmed = tracker.update((cluster,), timestamp_us=1_100_000)
        coasted = tracker.update((), timestamp_us=1_200_000)
        deleted = tracker.update((), timestamp_us=1_300_000)

        self.assertEqual(tentative[0].lifecycle, TrackLifecycle.TENTATIVE)
        self.assertEqual(confirmed[0].lifecycle, TrackLifecycle.CONFIRMED)
        self.assertEqual(coasted[0].lifecycle, TrackLifecycle.COASTED)
        self.assertEqual(deleted, ())

    def test_frame_pipeline_composes_filtering_clustering_and_tracking(self) -> None:
        target = SyntheticTarget(
            "vehicle-2", x=22.0, y=-1.5, vx=6.0, vy=0.0, rcs_dbsm=10.0
        )
        frame = SyntheticRadarGenerator(seed=3).frame((target,), timestamp_us=2_000_000)
        pipeline = RadarPerceptionPipeline(
            RadarDbscan(epsilon_meters=1.0, minimum_points=3),
            MultiObjectTracker(confirmation_hits=1),
        )

        result = pipeline.process(frame)

        self.assertEqual(result.timestamp_us, frame.timestamp_us)
        self.assertGreaterEqual(len(result.clusters), 1)
        self.assertEqual(result.tracks[0].lifecycle, TrackLifecycle.CONFIRMED)


if __name__ == "__main__":
    unittest.main()
