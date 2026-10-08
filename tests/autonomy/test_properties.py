from __future__ import annotations

import random
import unittest

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.localization.geo import enu_to_wgs84, wgs84_to_enu
from qvet_autonomy.rewards.fees import U64_MAX, split_protocol_fee


class AutonomyPropertyTests(unittest.TestCase):
    def test_wgs84_enu_roundtrip_stays_below_point_one_millimeter(self) -> None:
        random_source = random.Random(8_041)
        samples = [
            (-60.0, -180.0, -100.0, -5_000.0, -5_000.0, -50.0),
            (0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            (60.0, 180.0, 3_000.0, 5_000.0, 5_000.0, 50.0),
        ]
        samples.extend(
            (
                random_source.uniform(-60.0, 60.0),
                random_source.uniform(-180.0, 180.0),
                random_source.uniform(-100.0, 3_000.0),
                random_source.uniform(-5_000.0, 5_000.0),
                random_source.uniform(-5_000.0, 5_000.0),
                random_source.uniform(-50.0, 50.0),
            )
            for _ in range(512)
        )

        for ref_lat, ref_lon, ref_alt, east, north, up in samples:
            latitude, longitude, altitude = enu_to_wgs84(
                east,
                north,
                up,
                ref_lat,
                ref_lon,
                ref_alt,
            )
            roundtrip = wgs84_to_enu(
                latitude,
                longitude,
                altitude,
                ref_lat,
                ref_lon,
                ref_alt,
            )
            error_m = sum(
                (actual - expected) ** 2
                for actual, expected in zip(roundtrip, (east, north, up))
            ) ** 0.5
            self.assertLess(error_m, 1e-4)

    def test_uint64_fee_splits_conserve_every_atomic_unit(self) -> None:
        random_source = random.Random(4_020)
        values = [0, 1, 9_999, 10_000, U64_MAX - 1, U64_MAX]
        values.extend(random_source.getrandbits(64) for _ in range(1_024))
        fee_rates = [0, 1, 200, 1_000, 5_000, 10_000]

        for gross_reward_atomic in values:
            for fee_bps in fee_rates:
                contributor_payout, treasury_fee = split_protocol_fee(
                    gross_reward_atomic,
                    fee_bps,
                )
                self.assertEqual(
                    contributor_payout + treasury_fee,
                    gross_reward_atomic,
                )
                self.assertGreaterEqual(contributor_payout, 0)
                self.assertGreaterEqual(treasury_fee, 0)

    def test_canonical_json_is_stable_under_recursive_key_permutations(self) -> None:
        random_source = random.Random(402)
        for sample_index in range(256):
            payload: JsonValue = {
                f"key-{sample_index:03d}": {
                    "nested-z": [sample_index, True, None, f"value-{sample_index}"],
                    "nested-a": {
                        "longitude": random_source.randint(-180_000, 180_000),
                        "latitude": random_source.randint(-60_000, 60_000),
                    },
                },
                "schema": "qvet.property_fixture/1",
                "sequence": sample_index,
            }
            expected = canonical_json(payload)
            for _ in range(8):
                permuted = _permute(payload, random_source)
                self.assertEqual(canonical_json(permuted), expected)


def _permute(value: JsonValue, random_source: random.Random) -> JsonValue:
    if isinstance(value, list):
        return [_permute(item, random_source) for item in value]
    if isinstance(value, dict):
        items = list(value.items())
        random_source.shuffle(items)
        return {key: _permute(item, random_source) for key, item in items}
    return value


if __name__ == "__main__":
    unittest.main()
