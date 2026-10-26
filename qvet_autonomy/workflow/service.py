"""End-to-end deterministic autonomy workflow orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from qvet_autonomy.contracts._base import JsonValue, canonical_json
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.demo.bundle import build_demo_bundle
from qvet_autonomy.replay.channel_registry import normalize_json_value

from .store import AutonomyWorkflowStore, WorkflowSnapshot


@dataclass(frozen=True, slots=True)
class WorkflowExecution:
    snapshot: WorkflowSnapshot
    bundle_payload_sha256: str
    session_id: str
    target_h3_cell: str
    settlement_replayed: bool

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema": "qvet.autonomy_workflow_execution/1",
            "schema_version": 1,
            "execution_mode": "deterministic_local",
            "source": {
                "bundle_payload_sha256": self.bundle_payload_sha256,
                "session_id": self.session_id,
                "target_h3_cell": self.target_h3_cell,
            },
            "settlement_replayed": self.settlement_replayed,
            "workflow": self.snapshot.to_dict(),
        }


def run_deterministic_workflow(
    *,
    input_path: str | Path,
    state_path: str | Path,
    keypair_path: str,
    rpc_url: str = "mock://localnet",
) -> WorkflowExecution:
    if not rpc_url.startswith("mock://"):
        raise ValueError("deterministic workflow requires a mock:// RPC URL")
    bundle = build_demo_bundle(input_path)
    market = _object(bundle.get("mission_and_reward"), "mission_and_reward")
    mission = MappingMissionV1.from_dict(_object(market.get("mission"), "mission"))
    quote = RewardQuoteV1.from_dict(
        _object(market.get("reward_quote"), "reward_quote")
    )
    if quote.mission_id != mission.mission_id:
        raise ValueError("reward quote does not belong to the workflow mission")

    with AutonomyWorkflowStore(state_path) as store:
        store.register_campaign(
            campaign_id=mission.campaign_id,
            budget_atomic=mission.budget_atomic,
            max_bounty_atomic=mission.max_bounty_atomic,
            created_at_ns=mission.created_at_ns,
            expires_at_ns=mission.valid_until_ns,
        )
        store.register_mission(mission)
        store.register_reward_quote(quote)
        settlement = store.settle_mock(
            reward_quote_id=quote.reward_quote_id,
            keypair_path=keypair_path,
            rpc_url=rpc_url,
            settled_at_ns=quote.created_at_ns,
        )
        snapshot = store.snapshot(mission.campaign_id)

    session = _object(bundle.get("session_metadata"), "session_metadata")
    target = _object(bundle.get("target_h3_cell"), "target_h3_cell")
    return WorkflowExecution(
        snapshot=snapshot,
        bundle_payload_sha256=_string(
            bundle.get("bundle_payload_sha256"), "bundle_payload_sha256"
        ),
        session_id=_string(session.get("session_id"), "session_id"),
        target_h3_cell=_string(target.get("index"), "target_h3_cell.index"),
        settlement_replayed=settlement.replayed,
    )


def write_workflow_execution(
    execution: WorkflowExecution, output_path: str | Path
) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(canonical_json(execution.to_dict()) + "\n", encoding="utf-8")
    return output


def _object(value: object, name: str) -> dict[str, object]:
    normalized = normalize_json_value(value)
    if not isinstance(normalized, dict):
        raise ValueError(f"{name} must be a JSON object")
    return normalized


def _string(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value
