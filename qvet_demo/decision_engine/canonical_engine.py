"""Canonical production boundary for Quantum Verse advisory decisions."""

from __future__ import annotations

from qvet_demo.contracts.control_proposal import ControlProposalV1
from qvet_demo.contracts.intersection_state import IntersectionStateV1

class QuantumVerseCanonicalEngine:
    def __init__(self, node_id: str, *, policy_version: str = "quantum-verse/1") -> None:
        self._node_id = node_id
        self._policy_version = policy_version
        self._proposal_seq = 0

    def propose(self, state: IntersectionStateV1) -> ControlProposalV1:
        if not state.valid:
            raise ValueError("Quantum Verse requires a valid IntersectionStateV1")
        known_lanes = {
            lane.lane_group_id: lane
            for lane in state.lane_groups
            if lane.valid and lane.queue_veh is not None
        }
        if not known_lanes:
            raise ValueError("intersection state has no valid lane observations")
        phase = state.controller.active_stage_id
        self._proposal_seq += 1
        return ControlProposalV1(
            node_id=self._node_id,
            input_seq=state.seq,
            proposal_seq=self._proposal_seq,
            ts_monotonic_ns=state.ts_monotonic_ns,
            ts_utc_ns=state.ts_utc_ns,
            age_ms=0,
            confidence=state.confidence,
            valid=True,
            action="HOLD_STAGE",
            target_stage_id=phase,
            desired_hold_ms=1_000,
            horizon_ms=5_000,
            ttl_ms=1_000,
            policy_version=self._policy_version,
            reason_code="CANONICAL_STATE_HOLD",
        )
