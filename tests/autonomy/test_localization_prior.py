import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

if find_spec("scipy") is None:
    raise unittest.SkipTest("localization requires the autonomy research environment")

import numpy as np

from qvet_autonomy.localization.corridor import radar_alignment
from qvet_autonomy.world.localization_prior import PriorBuilder, load_prior


class PriorTests(unittest.TestCase):
    def test_requires_repeat_support_and_keeps_radar_height_unknown(self) -> None:
        prior = PriorBuilder()
        for time in (10, 20):
            prior.add("radar", time, np.array([[0.12, 0.21], [0.15, 0.22]]))
        prior.add("radar", 30, np.array([[4.0, 5.0]]))
        prior.add("lidar", 40, np.array([[0.1, 0.2, 0.3]]))
        prior.add("lidar", 50, np.array([[0.1, 0.2, 0.3]]))
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            digest = prior.seal(directory, origin=(10.0, 20.0, 30.0), sources={})
            loaded = load_prior(directory, digest)
            rows = loaded.query((0.0, 0.0), 1.0, modality="radar")
            self.assertEqual(len(rows), 1)
            self.assertEqual(int(rows[0]["scan_support"]), 2)
            self.assertEqual(int(rows[0]["last_ns"]), 20)
            self.assertTrue(np.isnan(rows[0]["z_m"]))
            self.assertEqual(len(loaded.query((4.0, 5.0), 1.0, modality="radar")), 0)
            with (directory / "corridor.npy").open("ab") as stream:
                stream.write(b"tampered")
            with self.assertRaisesRegex(ValueError, "integrity"):
                load_prior(directory, digest)

    def test_radar_correction_is_planar_and_requires_overlap(self) -> None:
        rng = np.random.default_rng(9)
        scan = rng.uniform(-10, 10, (300, 2))
        expected = np.eye(4)
        expected[:2, 3] = (0.46, -0.38)
        initial = expected.copy()
        initial[:2, 3] = (0.12, -0.11)
        initial[2, 3] = 3.0
        estimate = radar_alignment(scan + expected[:2, 3], scan, initial)
        self.assertIsNotNone(estimate)
        assert estimate is not None
        np.testing.assert_allclose(estimate[:2, 3], expected[:2, 3], atol=0.08)
        self.assertEqual(estimate[2, 3], 3.0)
        self.assertIsNone(radar_alignment(scan + 60.0, scan, initial))
