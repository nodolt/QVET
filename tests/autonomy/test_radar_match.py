import importlib.util
import unittest

if importlib.util.find_spec("scipy") is None:
    raise unittest.SkipTest("radar matching requires the autonomy research environment")

import numpy as np

from qvet_autonomy.localization.radar_match import normalized_shift


class RadarMatchTests(unittest.TestCase):
    def test_displacement_does_not_wrap_at_image_edge(self) -> None:
        rng = np.random.default_rng(44)
        moving = np.zeros((65, 65))
        moving[10:52, 10:52] = rng.uniform(0, 1, (42, 42))
        reference = np.zeros_like(moving)
        reference[13:55, 6:48] = moving[10:52, 10:52]
        match = normalized_shift(reference, moving, max_cells=6)
        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual((match.east_cells, match.north_cells), (-4, 3))
        self.assertAlmostEqual(match.score, 1.0)

    def test_abstains_on_blank_and_repetitive_geometry(self) -> None:
        blank = np.zeros((65, 65))
        self.assertIsNone(normalized_shift(blank, blank, max_cells=5))
        stripes = blank.copy()
        stripes[:, ::3] = 1.0
        self.assertIsNone(normalized_shift(stripes, stripes, max_cells=5))
