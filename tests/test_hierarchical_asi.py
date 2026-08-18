from __future__ import annotations

import unittest

from qvet_demo.decision_engine.asi.emergency_preemption import (
    EmergencyPreemptionCoordinator,
    PriorityTokenAuthority,
)
from qvet_demo.decision_engine.asi.hierarchical_engine import (
    HierarchicalAsiEngine,
    IntersectionDecisionInput,
)
from qvet_demo.decision_engine.coordinated_max_pressure import LaneState


class HierarchicalAsiTests(unittest.TestCase):
    def test_four_tier_pipeline_meters_a_feeder_before_spillback(self) -> None:
        engine = HierarchicalAsiEngine(node_id="NODE-05", seed=5)
        decision = engine.decide(
            IntersectionDecisionInput(
                now_ms=10_000,
                last_heartbeat_ms=9_800,
                current_phase=2,
                phase_elapsed_seconds=11.0,
                lanes={
                    "north_in": LaneState("north_in", 31.0, 40.0),
                    "north_out": LaneState("north_out", 37.0, 40.0),
                    "east_in": LaneState("east_in", 20.0, 40.0),
                    "east_out": LaneState("east_out", 12.0, 40.0),
                },
                neighbor_pressures={"NODE-01": 0.84, "NODE-09": 0.76},
                neighbor_velocities_mps={"NODE-01": 12.0, "NODE-09": 11.5},
                radar_velocity_mps=11.8,
                optical_velocity_mps=11.6,
            )
        )

        self.assertEqual(decision.tier_count, 4)
        self.assertTrue(decision.spillback_prevented)
        self.assertLess(decision.feeder_metering_factor, 1.0)
        self.assertIn(decision.selected_phase, (2, 4))
        self.assertLess(decision.local_compute_ms, 10.0)

    def test_watchdog_forces_cabinet_fallback(self) -> None:
        engine = HierarchicalAsiEngine(node_id="NODE-01", seed=1)
        decision = engine.decide(
            IntersectionDecisionInput(
                now_ms=2_000,
                last_heartbeat_ms=1_400,
                current_phase=2,
                phase_elapsed_seconds=20.0,
                lanes={
                    "north_in": LaneState("north_in", 10.0, 40.0),
                    "north_out": LaneState("north_out", 4.0, 40.0),
                    "east_in": LaneState("east_in", 8.0, 40.0),
                    "east_out": LaneState("east_out", 3.0, 40.0),
                },
            )
        )

        self.assertEqual(decision.mode, "cabinet_fallback")
        self.assertEqual(decision.selected_phase, 2)

    def test_cryptographic_emergency_route_preempts_then_restores(self) -> None:
        authority = PriorityTokenAuthority.from_seed(b"municipal-authority")
        token = authority.issue(
            vehicle_id="EV-17",
            route=("NODE-01", "NODE-05", "NODE-09"),
            issued_at_us=1_000_000,
            expires_at_us=3_000_000,
        )
        coordinator = EmergencyPreemptionCoordinator(
            trusted_authorities=(authority.public_key,)
        )

        activation = coordinator.activate(token, now_us=1_500_000)
        self.assertEqual(activation.active_node, "NODE-01")
        self.assertEqual(coordinator.advance("NODE-01").active_node, "NODE-05")
        self.assertEqual(coordinator.advance("NODE-05").active_node, "NODE-09")
        restored = coordinator.advance("NODE-09")
        self.assertFalse(restored.active)
        self.assertTrue(restored.standard_coordination_restored)

        tampered = token.with_route(("NODE-01", "NODE-13"))
        with self.assertRaisesRegex(ValueError, "signature"):
            coordinator.activate(tampered, now_us=1_500_000)


if __name__ == "__main__":
    unittest.main()
