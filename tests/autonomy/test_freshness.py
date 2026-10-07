from __future__ import annotations

import unittest

from qvet_autonomy.freshness.decay import (
    DEFAULT_HALF_LIFE_SECONDS,
    FreshnessObservation,
    aggregate_h3_freshness,
    aggregate_tile_freshness,
    freshness_gain,
    freshness_score,
)


class FreshnessDecayTests(unittest.TestCase):
    def test_default_half_life_and_gain_match_exponential_decay(self) -> None:
        observed_ns = 1_800_000_000_000_000_000
        half_life_ns = int(DEFAULT_HALF_LIFE_SECONDS * 1_000_000_000)

        self.assertEqual(freshness_score(observed_ns, observed_ns), 1.0)
        self.assertAlmostEqual(
            freshness_score(observed_ns + half_life_ns, observed_ns),
            0.5,
            places=12,
        )
        self.assertAlmostEqual(
            freshness_gain(observed_ns + half_life_ns, observed_ns),
            0.5,
            places=12,
        )

    def test_freshness_degrades_monotonically_and_rejects_invalid_time(self) -> None:
        observed_ns = 100
        scores = tuple(
            freshness_score(observed_ns + offset, observed_ns)
            for offset in (0, 1_000_000_000, 10_000_000_000)
        )

        self.assertGreater(scores[0], scores[1])
        self.assertGreater(scores[1], scores[2])
        with self.assertRaisesRegex(ValueError, "current_time_ns"):
            freshness_score(99, observed_ns)
        with self.assertRaisesRegex(ValueError, "half_life"):
            freshness_score(101, observed_ns, half_life_seconds=0.0)

    def test_tile_and_h3_aggregates_apply_category_half_lives(self) -> None:
        now_ns = 1_800_604_800_000_000_000
        observations = (
            FreshnessObservation(
                last_observed_ns=1_800_000_000_000_000_000,
                category="arterial",
                weight=3.0,
            ),
            FreshnessObservation(
                last_observed_ns=1_800_000_000_000_000_000,
                category="local_road",
                weight=1.0,
            ),
        )
        overrides = {"arterial": 604_800.0, "local_road": 1_209_600.0}

        tile = aggregate_tile_freshness(
            "tile:001",
            observations,
            current_time_ns=now_ns,
            half_life_seconds_by_category=overrides,
        )
        cell = aggregate_h3_freshness(
            "8928308280fffff",
            observations,
            current_time_ns=now_ns,
            half_life_seconds_by_category=overrides,
        )

        expected = (0.5 * 3.0 + 2.0 ** -0.5) / 4.0
        self.assertAlmostEqual(tile.score, expected, places=12)
        self.assertAlmostEqual(tile.gain, 1.0 - expected, places=12)
        self.assertEqual(tile.spatial_kind, "TILE")
        self.assertEqual(cell.spatial_kind, "H3_CELL")
        self.assertEqual(tile.observation_count, 2)


if __name__ == "__main__":
    unittest.main()
