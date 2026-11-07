import unittest

import numpy as np

from qvet_autonomy.world.registration import evaluate_registration


class RepeatRegistrationTests(unittest.TestCase):
    def test_corrects_small_drift_on_disjoint_holdout(self) -> None:
        samples = np.random.default_rng(393).uniform(-8, 8, size=(120, 3))
        delta = np.array([0.22, -0.13, 0.08])
        fit, holdout = samples[:80], samples[80:]
        result = evaluate_registration(fit, fit - delta, holdout, holdout - delta)
        self.assertTrue(result.accepted, result)
        self.assertLess(result.corrected_holdout_m, 0.005)
        self.assertAlmostEqual(
            result.translation_m, float(np.linalg.norm(delta)), places=3
        )

    def test_rejects_low_overlap_and_degenerate_geometry(self) -> None:
        points = np.random.default_rng(3).uniform(-8, 8, size=(120, 3))
        self.assertFalse(
            evaluate_registration(points, points + 20, points, points + 20).accepted
        )
        line = np.column_stack((np.arange(120), np.zeros((120, 2))))
        self.assertFalse(
            evaluate_registration(line, line + 0.1, line, line + 0.1).accepted
        )

    def test_rejects_correction_that_hurts_independent_scan(self) -> None:
        samples = np.random.default_rng(234).uniform(-8, 8, size=(120, 3))
        fit, holdout = samples[:80], samples[80:]
        self.assertFalse(
            evaluate_registration(fit, fit + 0.3, holdout, holdout).accepted
        )
