from __future__ import annotations

import unittest

from qvet_demo.contracts.control_proposal import ControllerCommandV1
from qvet_demo.contracts.signal_plan import MovementV1, SignalPlanV1, StageV1
from qvet_demo.integration.controller.ntcip1202 import Ntcip1202Backend
from qvet_demo.integration.ntcip.objects import NtcipObject, phase_group_mask
from qvet_demo.integration.ntcip.transport import MemoryNtcipTransport


def signal_plan() -> SignalPlanV1:
    return SignalPlanV1(
        intersection_id="INT-1",
        ts_monotonic_ns=1,
        ts_utc_ns=2,
        age_ms=0,
        confidence=1.0,
        valid=True,
        movements=(
            MovementV1("N_THR>S_OUT", "N_THR", "S_OUT"),
            MovementV1("E_THR>W_OUT", "E_THR", "W_OUT"),
        ),
        stages=(
            StageV1("STAGE_NS", ("N_THR>S_OUT",), 7_000, 45_000, 3_500, 1_500),
            StageV1("STAGE_EW", ("E_THR>W_OUT",), 7_000, 45_000, 3_500, 1_500),
        ),
        conflicts=(("N_THR>S_OUT", "E_THR>W_OUT"),),
        plan_hash="sha256:plan",
    )


class ControllerAbstractionTests(unittest.TestCase):
    def test_signal_plan_detects_movement_and_stage_conflicts(self) -> None:
        plan = signal_plan()
        self.assertTrue(plan.movements_conflict("N_THR>S_OUT", "E_THR>W_OUT"))
        self.assertTrue(plan.stages_conflict("STAGE_NS", "STAGE_EW"))
        self.assertFalse(plan.stage_has_internal_conflict("STAGE_NS"))

    def test_ntcip_backend_translates_stage_to_dual_ring_calls(self) -> None:
        transport = MemoryNtcipTransport()
        backend = Ntcip1202Backend(
            transport,
            stage_phase_map={"STAGE_NS": (2, 6), "STAGE_EW": (4, 8)},
        )
        command = ControllerCommandV1(
            node_id="QVET-NODE-001",
            ts_monotonic_ns=10,
            ts_utc_ns=20,
            age_ms=0,
            confidence=1.0,
            valid=True,
            action="TRANSITION_STAGE",
            target_stage_id="STAGE_EW",
            desired_hold_ms=5_000,
            yellow_ms=3_500,
            all_red_ms=1_500,
        )

        backend.propose_stage(command)

        expected = phase_group_mask((4, 8))
        self.assertIn(
            (NtcipObject.PHASE_CONTROL_VEHICLE_CALL.oid_for_group(1), expected),
            transport.operations,
        )
        self.assertIn(
            (NtcipObject.PHASE_CONTROL_HOLD.oid_for_group(1), expected),
            transport.operations,
        )


if __name__ == "__main__":
    unittest.main()
