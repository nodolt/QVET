import importlib.util
import unittest

if importlib.util.find_spec("scipy") is None:
    raise unittest.SkipTest(
        "Doppler evaluation requires the autonomy research environment"
    )

import numpy as np

from qvet_autonomy.perception.doppler_velocity import estimate_sensor_velocity


class DopplerVelocityTests(unittest.TestCase):
    def test_estimates_sensor_velocity_from_range_displacement_not_chirp_flag(
        self,
    ) -> None:
        gen = np.random.default_rng(7)
        azimuth = np.arange(400) * 2 * np.pi / 400
        up = np.arange(400) % 2 == 0
        x = np.arange(768)
        texture = np.zeros(768)
        texture[gen.integers(80, 680, 45)] = gen.integers(130, 190, 45)
        projected = 7.0 * np.cos(azimuth) - 1.25 * np.sin(azimuth)
        signal = np.array(
            [
                np.interp(x + (1 if on else -1) * 0.05 * velocity / 0.04, x, texture)
                for on, velocity in zip(up, projected, strict=True)
            ]
        )
        fit = estimate_sensor_velocity(signal, azimuth, up, beta=0.05, bin_metres=0.04)
        self.assertIsNotNone(fit)
        assert fit is not None
        np.testing.assert_allclose(fit.velocity_xy_mps, (7.0, -1.25), atol=0.45)

    def test_refuses_missing_modes_or_blank_returns(self) -> None:
        azimuth = np.arange(400) * 2 * np.pi / 400
        signal = np.zeros((400, 768))
        self.assertIsNone(
            estimate_sensor_velocity(
                signal, azimuth, np.arange(400) % 2 == 0, beta=0.05, bin_metres=0.04
            )
        )
        self.assertIsNone(
            estimate_sensor_velocity(
                signal, azimuth, np.ones(400, dtype=bool), beta=0.05, bin_metres=0.04
            )
        )
