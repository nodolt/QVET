from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.signal_plan import MovementV1, SignalPlanV1, StageV1
from qvet_demo.simulation.sumo_adapter import SumoLaneObservation, SumoStateExtractor


class SumoAdapterParityTests(unittest.TestCase):
    def test_sumo_state_matches_canonical_intersection_schema(self) -> None:
        plan = SignalPlanV1(
            intersection_id="INT-SIM-1",
            ts_monotonic_ns=1_000_000_000,
            ts_utc_ns=1_800_000_000_000_000_000,
            age_ms=0,
            confidence=1.0,
            valid=True,
            movements=(MovementV1("N_THR>S_OUT", "N_THR", "S_OUT"),),
            stages=(
                StageV1("STAGE_NS", ("N_THR>S_OUT",), 7_000, 45_000, 3_500, 1_500),
            ),
            conflicts=(),
            plan_hash="sha256:sim-plan",
        )
        feedback = ControllerFeedbackV1(
            controller_id="SUMO-TLS-1",
            ts_monotonic_ns=1_000_000_000,
            ts_utc_ns=1_800_000_000_000_000_000,
            age_ms=0,
            confidence=1.0,
            valid=True,
            active_stage_id="STAGE_NS",
            stage_elapsed_ms=9_000,
            green_movements=("N_THR>S_OUT",),
        )
        state = SumoStateExtractor("QVET-SIM-001", "INT-SIM-1").extract(
            seq=7,
            ts_monotonic_ns=1_000_000_000,
            ts_utc_ns=1_800_000_000_000_000_000,
            lanes=(
                SumoLaneObservation(
                    lane_group_id="N_THR",
                    queue_veh=4,
                    queue_m=24.0,
                    occupancy=0.4,
                    mean_speed_mps=2.0,
                    arrival_rate_vps=0.3,
                    discharge_rate_vps=0.2,
                    storage_veh=12,
                    downstream_fill_ratio=0.2,
                ),
            ),
            signal_plan=plan,
            controller_feedback=feedback,
        )

        schema_path = (
            Path(__file__).resolve().parents[1]
            / "schemas"
            / "qvet.intersection_state.v1.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(state.to_dict())
        self.assertEqual(state.schema, "qvet.intersection_state/1")
        self.assertEqual(state.lane_groups[0].queue_veh, 4)


if __name__ == "__main__":
    unittest.main()
