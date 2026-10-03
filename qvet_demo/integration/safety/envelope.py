"""Deterministic safety validation between AI proposals and controllers."""

from __future__ import annotations

from qvet_demo.contracts.control_proposal import ControlProposalV1, ControllerCommandV1
from qvet_demo.contracts.controller_feedback import ControllerFeedbackV1
from qvet_demo.contracts.signal_plan import SignalPlanV1

EvaluationResult = tuple[bool, ControllerCommandV1 | None, str | None]


class SafetyEnvelope:
    def __init__(self, *, heartbeat_limit_ms: int = 250) -> None:
        if heartbeat_limit_ms <= 0:
            raise ValueError("heartbeat_limit_ms must be positive")
        self._heartbeat_limit_ns = heartbeat_limit_ms * 1_000_000
        self._last_heartbeat_ns: int | None = None

    def heartbeat(self, ts_monotonic_ns: int) -> None:
        if ts_monotonic_ns < 0:
            raise ValueError("heartbeat timestamp must be non-negative")
        self._last_heartbeat_ns = ts_monotonic_ns

    def evaluate_proposal(
        self,
        proposal: ControlProposalV1,
        current_feedback: ControllerFeedbackV1,
        signal_plan: SignalPlanV1,
        *,
        now_monotonic_ns: int,
    ) -> EvaluationResult:
        heartbeat_age = (
            None
            if self._last_heartbeat_ns is None
            else now_monotonic_ns - self._last_heartbeat_ns
        )
        if heartbeat_age is None or heartbeat_age < 0 or heartbeat_age > self._heartbeat_limit_ns:
            return False, None, "WATCHDOG_HEARTBEAT_STALE"
        proposal_age_ns = now_monotonic_ns - proposal.ts_monotonic_ns
        if proposal_age_ns < 0 or proposal_age_ns > proposal.ttl_ms * 1_000_000:
            return False, None, "PROPOSAL_EXPIRED"
        if not proposal.valid or not current_feedback.valid or not signal_plan.valid:
            return False, None, "INVALID_INPUT_CONTRACT"
        if current_feedback.age_ms > 250:
            return False, None, "CONTROLLER_FEEDBACK_STALE"
        for index, left in enumerate(current_feedback.green_movements):
            for right in current_feedback.green_movements[index + 1 :]:
                if signal_plan.movements_conflict(left, right):
                    return False, None, "OBSERVED_CONTROLLER_CONFLICT"
        if proposal.action == "RELEASE_CONTROL":
            return (
                True,
                ControllerCommandV1(
                    node_id=proposal.node_id,
                    ts_monotonic_ns=now_monotonic_ns,
                    ts_utc_ns=proposal.ts_utc_ns,
                    age_ms=0,
                    confidence=proposal.confidence,
                    valid=True,
                    action="RELEASE_CONTROL",
                    target_stage_id=None,
                    desired_hold_ms=0,
                    yellow_ms=0,
                    all_red_ms=0,
                ),
                None,
            )
        if proposal.target_stage_id is None:
            return False, None, "TARGET_STAGE_REQUIRED"
        try:
            current_stage = signal_plan.stage(current_feedback.active_stage_id)
            target_stage = signal_plan.stage(proposal.target_stage_id)
        except KeyError:
            return False, None, "UNKNOWN_STAGE"
        if signal_plan.stage_has_internal_conflict(target_stage.stage_id):
            return False, None, "TARGET_STAGE_CONFLICT"
        changing_stage = target_stage.stage_id != current_stage.stage_id
        if changing_stage and current_feedback.stage_elapsed_ms < current_stage.min_green_ms:
            return False, None, "MIN_GREEN_ACTIVE"
        if changing_stage and (
            current_feedback.pedestrian_walk or current_feedback.pedestrian_clearance
        ):
            return False, None, "PEDESTRIAN_CLEARANCE_ACTIVE"
        return (
            True,
            ControllerCommandV1(
                node_id=proposal.node_id,
                ts_monotonic_ns=now_monotonic_ns,
                ts_utc_ns=proposal.ts_utc_ns,
                age_ms=0,
                confidence=proposal.confidence,
                valid=True,
                action="TRANSITION_STAGE" if changing_stage else "HOLD_STAGE",
                target_stage_id=target_stage.stage_id,
                desired_hold_ms=min(proposal.desired_hold_ms, target_stage.max_green_ms),
                yellow_ms=current_stage.yellow_ms if changing_stage else 0,
                all_red_ms=current_stage.all_red_ms if changing_stage else 0,
            ),
            None,
        )
