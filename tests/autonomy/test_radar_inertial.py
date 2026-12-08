import importlib.util
import unittest

if any(
    importlib.util.find_spec(name) is None
    for name in ("numpy", "scipy", "PIL", "psutil", "kiss_icp")
):
    raise unittest.SkipTest("radar-inertial replay requires the research environment")

import numpy as np

from scripts.radar_inertial import Imu, RadarVelocity, propagate


class RadarInertialTests(unittest.TestCase):
    def test_level_acceleration_compensates_gravity_and_integrates_position(
        self,
    ) -> None:
        samples = tuple(
            Imu(t, np.zeros(3), np.array([2.0, 0.0, 9.80665]))
            for t in range(0, 1_000_000_001, 5_000_000)
        )
        result = propagate(
            samples, 0, 1_000_000_000, np.eye(3), np.zeros(3), np.eye(4), ()
        )
        self.assertIsNotNone(result)
        assert result is not None
        np.testing.assert_allclose(result.displacement_m, [1, 0, 0], atol=1e-8)
        np.testing.assert_allclose(result.velocity_mps, [2, 0, 0], atol=1e-8)

    def test_radar_sample_available_after_scoring_time_cannot_move_the_estimate(
        self,
    ) -> None:
        samples = tuple(
            Imu(t, np.zeros(3), np.array([0.0, 0.0, 9.80665]))
            for t in range(0, 1_000_000_001, 5_000_000)
        )
        late = RadarVelocity(500_000_000, 1_000_000_001, (3.0, 0.0))
        result = propagate(
            samples, 0, 1_000_000_000, np.eye(3), np.zeros(3), np.eye(4), (late,)
        )
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.radar_updates, 0)
        np.testing.assert_allclose(result.displacement_m, [0, 0, 0])

    def test_imu_gap_abstains_instead_of_inventing_measurements(self) -> None:
        samples = (Imu(0, np.zeros(3), np.array([0.0, 0.0, 9.80665])),)
        self.assertIsNone(
            propagate(samples, 0, 50_000_000, np.eye(3), np.zeros(3), np.eye(4), ())
        )
