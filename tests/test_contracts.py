from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from qvet_demo.contracts.control_proposal import ControlProposalV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.corridor_sync import CorridorSyncV1, OutgoingPlatoonV1
from qvet_demo.contracts.health import NodeHealthV1, SensorHealthV1
from qvet_demo.contracts.intersection_state import (
    HealthStateV1,
    IntersectionStateV1,
    LaneGroupStateV1,
    MovementStateV1,
    NeighborStateV1,
)
from qvet_demo.contracts.radar import RadarFrameV1, RadarPointV1
from qvet_demo.contracts.signal_plan import MovementV1, SignalPlanV1, StageV1
from qvet_demo.contracts.track import TrackFrameV1, TrackV1


NOW_MONOTONIC_NS = 10_000_000_000
NOW_UTC_NS = 1_800_000_000_000_000_000
SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def feedback() -> ControllerFeedbackV1:
    return ControllerFeedbackV1(
        controller_id="CTRL-001",
        ts_monotonic_ns=NOW_MONOTONIC_NS,
        ts_utc_ns=NOW_UTC_NS,
        age_ms=5,
        confidence=1.0,
        valid=True,
        active_stage_id="STAGE_NS",
        stage_elapsed_ms=12_000,
        green_movements=("N_THR>S_OUT",),
        red_movements=("E_THR>W_OUT",),
    )


class CanonicalContractTests(unittest.TestCase):
    def test_all_top_level_contracts_round_trip_through_canonical_json(self) -> None:
        point = RadarPointV1(
            sensor_id="RADAR-NORTH-01",
            frame_seq=12,
            sensor_time_ns=NOW_UTC_NS,
            host_rx_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=4,
            confidence=0.98,
            valid=True,
            x_m=14.2,
            y_m=-3.4,
            z_m=0.6,
            radial_velocity_mps=-8.4,
            snr_db=18.6,
            noise_db=4.1,
            rcs_dbsm=7.2,
            quality_flags=3,
        )
        radar = RadarFrameV1(
            sensor_id="RADAR-NORTH-01",
            frame_seq=12,
            sensor_time_ns=NOW_UTC_NS,
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=4,
            confidence=0.98,
            valid=True,
            clock_uncertainty_us=80,
            calibration_id="cal:north:4",
            points=(point,),
        )
        track = TrackV1(
            track_id="T-1",
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=8,
            confidence=0.96,
            valid=True,
            x_m=14.2,
            y_m=-3.4,
            z_m=0.6,
            vx_mps=-8.4,
            vy_mps=0.2,
            position_covariance=(0.12, 0.01, 0.01, 0.18),
            source_mask=("RADAR-NORTH-01",),
            lane_id="N_THR",
            distance_to_stopline_m=14.5,
        )
        track_frame = TrackFrameV1(
            node_id="QVET-NODE-001",
            frame_seq=12,
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=8,
            confidence=0.96,
            valid=True,
            tracks=(track,),
            source_ids=("RADAR-NORTH-01",),
        )
        state = IntersectionStateV1(
            node_id="QVET-NODE-001",
            intersection_id="INT-001",
            seq=12,
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            state_age_ms=8,
            confidence=0.95,
            valid=True,
            calibration_hash="sha256:cal",
            map_hash="sha256:map",
            controller=feedback(),
            lane_groups=(
                LaneGroupStateV1(
                    lane_group_id="N_THR",
                    queue_veh=3,
                    queue_m=18.0,
                    occupancy=0.3,
                    mean_speed_mps=2.5,
                    arrival_rate_vps=0.2,
                    discharge_rate_vps=0.1,
                    storage_veh=10,
                    downstream_fill_ratio=0.2,
                    age_ms=8,
                    confidence=0.95,
                    valid=True,
                ),
            ),
            movements=(
                MovementStateV1(
                    movement_id="N_THR>S_OUT",
                    from_lane_group="N_THR",
                    to_lane_group="S_OUT",
                    turn_ratio=1.0,
                    receiver_fill_ratio=0.2,
                    age_ms=8,
                    confidence=0.9,
                    valid=True,
                ),
            ),
            neighbors=(
                NeighborStateV1(
                    node_id="QVET-NODE-002",
                    active_stage_id="STAGE_NS",
                    outgoing_platoon_size=4,
                    platoon_eta_s=6.0,
                    mean_speed_mps=11.0,
                    backpressure=0.2,
                    age_ms=10,
                    confidence=0.9,
                    valid=True,
                    authenticated=True,
                ),
            ),
            health=HealthStateV1(
                radars_online=4,
                radars_expected=4,
                sensor_packet_loss_ratio=0.0,
                clock_offset_us=10,
                clock_uncertainty_us=20,
                edge_cpu_pct=30.0,
                edge_temp_c=50.0,
                age_ms=5,
                confidence=1.0,
                valid=True,
                degraded=False,
            ),
            constraints_ref="sha256:plan",
        )
        proposal = ControlProposalV1(
            node_id="QVET-NODE-001",
            input_seq=12,
            proposal_seq=2,
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=0,
            confidence=0.92,
            valid=True,
            action="REQUEST_STAGE",
            target_stage_id="STAGE_EW",
            desired_hold_ms=5_000,
            horizon_ms=5_000,
            ttl_ms=1_000,
            policy_version="quantum-verse/1",
            reason_code="QUEUE_PRESSURE",
        )
        sync = CorridorSyncV1(
            node_id="QVET-NODE-001",
            seq=12,
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=8,
            confidence=0.94,
            valid=True,
            stage_id="STAGE_NS",
            stage_elapsed_ms=12_000,
            outgoing=(OutgoingPlatoonV1("SEG-1", 4, 6.0, 11.0),),
            receiver_backpressure=0.2,
            emergency=False,
            signature="signed",
        )
        plan = SignalPlanV1(
            intersection_id="INT-001",
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=0,
            confidence=1.0,
            valid=True,
            movements=(
                MovementV1("N_THR>S_OUT", "N_THR", "S_OUT"),
                MovementV1("E_THR>W_OUT", "E_THR", "W_OUT"),
            ),
            stages=(
                StageV1("STAGE_NS", ("N_THR>S_OUT",), 8_000, 45_000, 3_500, 1_500),
                StageV1("STAGE_EW", ("E_THR>W_OUT",), 8_000, 45_000, 3_500, 1_500),
            ),
            conflicts=(("N_THR>S_OUT", "E_THR>W_OUT"),),
            plan_hash="sha256:plan",
        )
        node_health = NodeHealthV1(
            node_id="QVET-NODE-001",
            ts_monotonic_ns=NOW_MONOTONIC_NS,
            ts_utc_ns=NOW_UTC_NS,
            age_ms=5,
            confidence=1.0,
            valid=True,
            sensors=(
                SensorHealthV1(
                    sensor_id="RADAR-NORTH-01",
                    ts_monotonic_ns=NOW_MONOTONIC_NS,
                    ts_utc_ns=NOW_UTC_NS,
                    age_ms=5,
                    confidence=1.0,
                    valid=True,
                    status="OK",
                ),
            ),
            edge_cpu_pct=30.0,
            edge_temp_c=50.0,
            clock_offset_us=10,
            clock_uncertainty_us=20,
            degraded=False,
        )

        contracts = (radar, track_frame, state, proposal, feedback(), sync, plan, node_health)
        for contract in contracts:
            encoded = contract.to_json()
            self.assertEqual(encoded, contract.to_json())
            self.assertTrue(encoded.startswith('{"'))
            restored = type(contract).from_json(encoded)
            self.assertEqual(restored, contract)

        schema_payloads = (
            ("qvet.radar_frame.v1.json", radar.to_dict()),
            ("qvet.track.v1.json", track.to_dict()),
            ("qvet.intersection_state.v1.json", state.to_dict()),
            ("qvet.control_proposal.v1.json", proposal.to_dict()),
            ("qvet.controller_feedback.v1.json", feedback().to_dict()),
            ("qvet.corridor_sync.v1.json", sync.to_dict()),
            ("qvet.signal_plan.v1.json", plan.to_dict()),
        )
        for filename, payload in schema_payloads:
            schema = json.loads((SCHEMA_DIR / filename).read_text(encoding="utf-8"))
            Draft202012Validator(schema).validate(payload)

    def test_json_schemas_accept_representative_contract_payloads(self) -> None:
        schema_files = (
            "qvet.radar_frame.v1.json",
            "qvet.track.v1.json",
            "qvet.intersection_state.v1.json",
            "qvet.control_proposal.v1.json",
            "qvet.controller_feedback.v1.json",
            "qvet.corridor_sync.v1.json",
            "qvet.signal_plan.v1.json",
        )
        for filename in schema_files:
            document = json.loads((SCHEMA_DIR / filename).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(document)

    def test_unknown_queue_requires_null_zero_confidence_and_invalid_state(self) -> None:
        unknown = LaneGroupStateV1(
            lane_group_id="N_THR",
            queue_veh=None,
            queue_m=None,
            occupancy=None,
            mean_speed_mps=None,
            arrival_rate_vps=None,
            discharge_rate_vps=None,
            storage_veh=20,
            downstream_fill_ratio=None,
            age_ms=50,
            confidence=0.0,
            valid=False,
        )
        self.assertIsNone(unknown.to_dict()["queue_veh"])
        with self.assertRaisesRegex(ValueError, "unknown lane state"):
            LaneGroupStateV1(
                lane_group_id="N_THR",
                queue_veh=None,
                queue_m=None,
                occupancy=None,
                mean_speed_mps=None,
                arrival_rate_vps=None,
                discharge_rate_vps=None,
                storage_veh=20,
                downstream_fill_ratio=None,
                age_ms=50,
                confidence=0.2,
                valid=False,
            )


if __name__ == "__main__":
    unittest.main()
