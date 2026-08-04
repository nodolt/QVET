from __future__ import annotations

import unittest
from decimal import Decimal

from qvet_demo.telemetry.tokenomics import (
    MunicipalBurn,
    NodeTrafficProof,
    ProofOfTrafficEngine,
    TokenomicsPolicy,
)


class TokenomicsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = ProofOfTrafficEngine(
            TokenomicsPolicy(daily_emission_atomic=1_000_000, token_decimals=6)
        )

    def test_reward_distribution_is_exact_and_neighbor_verified(self) -> None:
        proofs = (
            NodeTrafficProof("NODE-01", 1440, 1440, 0, 1000, 980, 0.92, 0, 5_000_000),
            NodeTrafficProof("NODE-02", 1430, 1440, 1, 900, 850, 0.86, 0, 5_000_000),
            NodeTrafficProof("NODE-03", 1400, 1440, 2, 700, 650, 0.74, 1, 5_000_000),
        )

        settlement = self.engine.settle_day(proofs)

        self.assertEqual(sum(item.reward_atomic for item in settlement.nodes), 1_000_000)
        self.assertEqual(
            sum((item.reward_share for item in settlement.nodes), Decimal("0")),
            Decimal("1"),
        )
        first = next(item for item in settlement.nodes if item.node_id == "NODE-01")
        self.assertEqual(first.verified_vehicle_count, 980)
        self.assertGreater(first.reward_atomic, settlement.nodes[-1].reward_atomic)

    def test_state_discrepancy_or_invalid_transition_slashes_twenty_percent_once(self) -> None:
        proof = NodeTrafficProof(
            "NODE-04",
            1440,
            1440,
            0,
            500,
            500,
            0.9,
            0,
            10_000_000,
            state_discrepancies=2,
            invalid_transition_claims=1,
        )

        result = self.engine.settle_day((proof,)).nodes[0]

        self.assertEqual(result.slashed_atomic, 2_000_000)
        self.assertEqual(result.collateral_after_atomic, 8_000_000)
        self.assertEqual(result.challenge_status, "slashed")

    def test_municipal_license_fee_models_buy_and_burn_in_atomic_units(self) -> None:
        burn = self.engine.calculate_municipal_burn(
            MunicipalBurn(
                license_fee=Decimal("500"),
                token_price=Decimal("0.25"),
                payment_asset="USDC",
            )
        )

        self.assertEqual(burn.tokens_burned_atomic, 2_000_000_000)
        self.assertEqual(burn.payment_asset, "USDC")

    def test_invalid_metrics_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            NodeTrafficProof("NODE-05", 1441, 1440, 0, 10, 10, 0.9, 0, 1_000)


if __name__ == "__main__":
    unittest.main()
