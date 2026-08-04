from __future__ import annotations

import unittest

from qvet_demo.contracts.control_proposal import ControlProposalV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.signal_plan import MovementV1, SignalPlanV1, StageV1
from qvet_demo.integration.controller.sim import InMemoryControllerBackend
from qvet_demo.integration.safety.envelope import SafetyEnvelope
from qvet_demo.integration.safety.watchdog import ControlWatchdog


NOW_NS = 10_000_000_000


def plan(*, unsafe_stage: bool = False) -> SignalPlanV1:
    ew_movements = (
        ("E_THR>W_OUT", "N_THR>S_OUT")
        if unsafe_stage
        else ("E_THR>W_OUT",)
    )
    return SignalPlanV1(
        intersection_id="INT-1",
        ts_monotonic_ns=NOW_NS,
        ts_utc_ns=1_800_000_000_000_000_000,
        age_ms=0,
        confidence=1.0,
        valid=True,
        movements=(
            MovementV1("N_THR>S_OUT", "N_THR", "S_OUT"),
            MovementV1("E_THR>W_OUT", "E_THR", "W_OUT"),
        ),
        stages=(
            StageV1("STAGE_NS", ("N_THR>S_OUT",), 7_000, 45_000, 3_500, 1_500),
            StageV1("STAGE_EW", ew_movements, 7_000, 45_000, 3_500, 1_500),
        ),
        conflicts=(("N_THR>S_OUT", "E_THR>W_OUT"),),
        plan_hash="sha256:plan",
    )


def feedback(*, elapsed_ms: int = 8_000, pedestrian: bool = False) -> ControllerFeedbackV1:
    return ControllerFeedbackV1(
        controller_id="CTRL-1",
        ts_monotonic_ns=NOW_NS,
        ts_utc_ns=1_800_000_000_000_000_000,
        age_ms=5,
        confidence=1.0,
        valid=True,
        active_stage_id="STAGE_NS",
        stage_elapsed_ms=elapsed_ms,
        green_movements=("N_THR>S_OUT",),
        red_movements=("E_THR>W_OUT",),
        pedestrian_clearance=("CW_EAST",) if pedestrian else (),
    )


def proposal(*, ts_ns: int = NOW_NS) -> ControlProposalV1:
    return ControlProposalV1(
        node_id="QVET-NODE-001",
        input_seq=1,
        proposal_seq=1,
        ts_monotonic_ns=ts_ns,
        ts_utc_ns=1_800_000_000_000_000_000,
        age_ms=0,
        confidence=0.9,
        valid=True,
        action="REQUEST_STAGE",
        target_stage_id="STAGE_EW",
        desired_hold_ms=5_000,
        horizon_ms=5_000,
        ttl_ms=1_000,
        policy_version="quantum-verse/1",
        reason_code="QUEUE_PRESSURE",
    )


class SafetyEnvelopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.envelope = SafetyEnvelope(heartbeat_limit_ms=250)
        self.envelope.heartbeat(NOW_NS - 100_000_000)

    def test_rejects_stage_with_internal_movement_conflict(self) -> None:
        permitted, command, reason = self.envelope.evaluate_proposal(
            proposal(), feedback(), plan(unsafe_stage=True), now_monotonic_ns=NOW_NS
        )
        self.assertFalse(permitted)
        self.assertIsNone(command)
        self.assertEqual(reason, "TARGET_STAGE_CONFLICT")

    def test_rejects_transition_before_minimum_green(self) -> None:
        permitted, _, reason = self.envelope.evaluate_proposal(
            proposal(), feedback(elapsed_ms=6_999), plan(), now_monotonic_ns=NOW_NS
        )
        self.assertFalse(permitted)
        self.assertEqual(reason, "MIN_GREEN_ACTIVE")

    def test_pedestrian_clearance_precedes_stage_transition(self) -> None:
        permitted, _, reason = self.envelope.evaluate_proposal(
            proposal(), feedback(pedestrian=True), plan(), now_monotonic_ns=NOW_NS
        )
        self.assertFalse(permitted)
        self.assertEqual(reason, "PEDESTRIAN_CLEARANCE_ACTIVE")

    def test_stale_proposal_is_rejected(self) -> None:
        permitted, _, reason = self.envelope.evaluate_proposal(
            proposal(ts_ns=NOW_NS - 1_001_000_000),
            feedback(),
            plan(),
            now_monotonic_ns=NOW_NS,
        )
        self.assertFalse(permitted)
        self.assertEqual(reason, "PROPOSAL_EXPIRED")

    def test_valid_transition_contains_deterministic_clearance_schedule(self) -> None:
        permitted, command, reason = self.envelope.evaluate_proposal(
            proposal(), feedback(), plan(), now_monotonic_ns=NOW_NS
        )
        self.assertTrue(permitted)
        self.assertIsNone(reason)
        self.assertIsNotNone(command)
        assert command is not None
        self.assertEqual(command.yellow_ms, 3_500)
        self.assertEqual(command.all_red_ms, 1_500)

    def test_watchdog_releases_controller_after_500_ms(self) -> None:
        backend = InMemoryControllerBackend(initial_feedback=feedback())
        watchdog = ControlWatchdog(backend, timeout_ms=500)
        watchdog.heartbeat(NOW_NS)

        self.assertFalse(watchdog.tick(NOW_NS + 499_000_000))
        self.assertTrue(watchdog.tick(NOW_NS + 500_000_000))
        self.assertTrue(backend.control_released)


if __name__ == "__main__":
    unittest.main()
