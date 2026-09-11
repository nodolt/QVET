from __future__ import annotations

import math
import unittest

import numpy as np

from qvet_demo.perception.radar.auto_calibrate import (
    RadarAutoCalibrator,
    generate_calibration_capture,
    verify_calibration_profile,
)


class RadarCalibrationTests(unittest.TestCase):
    def test_ground_plane_recovers_mounting_angles_and_height(self) -> None:
        points = generate_calibration_capture(
            mounting_height_m=7.0,
            pitch_deg=-6.0,
            roll_deg=1.5,
            yaw_deg=12.0,
            seed=19,
        )

        profile = RadarAutoCalibrator(seed=19).calibrate(
            points,
            mounting_height_m=7.0,
            signing_seed=bytes(range(32)),
        )

        self.assertAlmostEqual(profile.pitch_deg, -6.0, delta=0.35)
        self.assertAlmostEqual(profile.roll_deg, 1.5, delta=0.35)
        self.assertAlmostEqual(profile.yaw_deg, 12.0, delta=0.75)
        self.assertAlmostEqual(profile.mounting_height_m, 7.0, delta=0.05)
        self.assertLess(profile.ground_rmse_m, 0.08)

    def test_cartesian_projection_stays_within_point_two_meters(self) -> None:
        points = generate_calibration_capture(
            mounting_height_m=7.0,
            pitch_deg=-5.0,
            roll_deg=2.0,
            yaw_deg=-9.0,
            seed=7,
        )
        calibrator = RadarAutoCalibrator(seed=7)
        profile = calibrator.calibrate(
            points,
            mounting_height_m=7.0,
            signing_seed=bytes(reversed(range(32))),
        )

        ground_errors = []
        for point in points[:80]:
            projected = calibrator.project(point, profile)
            ground_errors.append(abs(projected[2]))

        self.assertLess(float(np.percentile(ground_errors, 95)), 0.2)
        self.assertEqual(len(profile.radar_to_intersection), 4)
        self.assertGreaterEqual(len(profile.approach_lane_polygons), 4)

    def test_profile_signature_detects_payload_tampering(self) -> None:
        points = generate_calibration_capture(
            mounting_height_m=6.5,
            pitch_deg=-4.0,
            roll_deg=0.5,
            yaw_deg=7.0,
            seed=3,
        )
        profile = RadarAutoCalibrator(seed=3).calibrate(
            points,
            mounting_height_m=6.5,
            signing_seed=bytes([11] * 32),
        )

        artifact = profile.to_artifact()
        self.assertEqual(artifact["signerRole"], "test")
        self.assertTrue(verify_calibration_profile(artifact))
        artifact["mountingHeightM"] = math.nextafter(6.5, 7.0)
        self.assertFalse(verify_calibration_profile(artifact))


if __name__ == "__main__":
    unittest.main()
