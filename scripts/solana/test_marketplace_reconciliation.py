"""Exercise durable reconciliation against an already executed local settlement."""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.workflow import (
    AutonomyWorkflowStore,
    HttpSolanaRpcTransport,
    ReconciliationPolicy,
    SettlementReconciler,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rpc-url", required=True)
    parser.add_argument("--signature", required=True)
    parser.add_argument("--program", required=True)
    parser.add_argument("--marketplace-config", required=True)
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--campaign-vault", required=True)
    parser.add_argument("--claim", required=True)
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--contributor-token", required=True)
    parser.add_argument("--treasury-token", required=True)
    parser.add_argument("--mint", required=True)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--quote-id", required=True)
    parser.add_argument("--amount-atomic", required=True, type=int)
    parser.add_argument("--budget-atomic", required=True, type=int)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    now_ns = time.time_ns()
    mission = MappingMissionV1(
        mission_id="local-validator-mission",
        campaign_id=args.campaign_id,
        target_h3_cells=("8928308280fffff",),
        valid_from_ns=now_ns - 60_000_000_000,
        valid_until_ns=now_ns + 600_000_000_000,
        minimum_quality=0.8,
        currency="USDC",
        budget_atomic=args.budget_atomic,
        max_bounty_atomic=args.amount_atomic,
        status="OPEN",
        created_at_ns=now_ns - 120_000_000_000,
    )
    quote = RewardQuoteV1(
        reward_quote_id=args.quote_id,
        contribution_id="local-validator-contribution",
        mission_id=mission.mission_id,
        session_id="local-validator-session",
        chunk_ids=("local-validator-chunk",),
        currency="USDC",
        coverage_score=1.0,
        freshness_multiplier=1.0,
        quality_score=1.0,
        amount_atomic=args.amount_atomic,
        pricing_version="local-validator/1",
        created_at_ns=now_ns - 30_000_000_000,
        expires_at_ns=mission.valid_until_ns,
    )
    with tempfile.TemporaryDirectory(prefix="qvet-reconciliation-") as directory:
        database = Path(directory) / "workflow.sqlite3"
        with AutonomyWorkflowStore(database) as store:
            store.register_campaign(
                campaign_id=mission.campaign_id,
                budget_atomic=mission.budget_atomic,
                max_bounty_atomic=mission.max_bounty_atomic,
                created_at_ns=mission.created_at_ns,
                expires_at_ns=mission.valid_until_ns,
            )
            store.register_mission(mission)
            store.register_reward_quote(quote)
            store.begin_settlement(
                reward_quote_id=quote.reward_quote_id,
                settlement_id="local-validator-settlement",
                idempotency_key=quote.reward_quote_id,
                network="localnet",
                program_address=args.program,
                marketplace_config_address=args.marketplace_config,
                campaign_address=args.campaign,
                campaign_vault_address=args.campaign_vault,
                claim_address=args.claim,
                recipient=args.recipient,
                contributor_token_account=args.contributor_token,
                treasury_token_account=args.treasury_token,
                mint=args.mint,
                submitted_at_ns=quote.created_at_ns,
            )
            store.record_settlement_submission(
                idempotency_key=quote.reward_quote_id,
                transaction_signature=args.signature,
            )

        rpc = HttpSolanaRpcTransport(args.rpc_url, timeout_seconds=5.0)
        totals = {
            "scanned": 0,
            "finalized": 0,
            "pending": 0,
            "failed": 0,
            "rpc_errors": 0,
        }
        with AutonomyWorkflowStore(database) as recovered:
            reconciler = SettlementReconciler(
                store=recovered,
                rpc=rpc,
                worker_id="local-validator-reconciler",
                policy=ReconciliationPolicy(
                    batch_size=1,
                    lease_duration_ns=5_000_000_000,
                    initial_backoff_ns=50_000_000,
                    maximum_backoff_ns=250_000_000,
                ),
            )
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                result = reconciler.reconcile_batch(now_ns=time.time_ns())
                for key in totals:
                    totals[key] += getattr(result, key)
                attempt = recovered.snapshot(mission.campaign_id).settlement_attempts[0]
                if attempt.status in ("FINALIZED", "FAILED"):
                    break
                time.sleep(0.1)
            snapshot = recovered.snapshot(mission.campaign_id)
            attempt = snapshot.settlement_attempts[0]
            if attempt.status != "FINALIZED":
                events = recovered.settlement_events(attempt.idempotency_key)
                reason = (
                    events[-1].details.get("reason")
                    if events
                    else attempt.failure_code or attempt.last_reconcile_error
                )
                raise RuntimeError(
                    "local settlement reconciliation ended in "
                    f"{attempt.status}: {reason}"
                )
            output = {
                "execution_mode": "local-validator",
                "recovered_after_submission": True,
                "status": attempt.status,
                "transaction_signature": attempt.transaction_signature,
                "confirmation_slot": attempt.confirmation_slot,
                "settled_atomic": snapshot.campaign.settled_atomic,
                "reserved_atomic": snapshot.campaign.reserved_atomic,
                "receipt_count": len(snapshot.settlements),
                "metrics": totals,
            }
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
