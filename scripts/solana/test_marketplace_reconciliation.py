"""Reserve and reconcile an isolated local-validator settlement."""

from __future__ import annotations

import argparse
import base64
import json
import time
from collections.abc import Sequence
from pathlib import Path

from solders.pubkey import Pubkey

from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.api.device_registry import PROGRAM_ID, read_device
from qvet_autonomy.contracts.device_admission import DeviceAdmission
from qvet_autonomy.workflow import (
    AutonomyWorkflowStore,
    HttpSolanaRpcTransport,
    ReconciliationPolicy,
    SettlementReconciler,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rpc-url", required=True)
    parser.add_argument("--signature")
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
    parser.add_argument("--workflow-database", required=True, type=Path)
    parser.add_argument("--device-account")
    parser.add_argument("--expected-genesis")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.rpc_url != "http://127.0.0.1:8899" or not args.workflow_database.is_file():
        raise ValueError(
            "local reconciliation requires the validator and its prepared workflow database"
        )
    output = reconcile(args)
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
    return 0


def reconcile(args: argparse.Namespace) -> dict[str, object]:
    database = args.workflow_database
    rpc = HttpSolanaRpcTransport(args.rpc_url, timeout_seconds=5.0)
    with AutonomyWorkflowStore(database) as store:
        snapshot = store.snapshot(args.campaign_id)
        quote = next(
            (
                item
                for item in snapshot.reward_quotes
                if item.reward_quote_id == args.quote_id
            ),
            None,
        )
        if quote is None:
            raise ValueError(
                "the reward quote was not issued from the prepared capture"
            )
        existing = next(
            (
                a
                for a in snapshot.settlement_attempts
                if a.reward_quote_id == quote.reward_quote_id
            ),
            None,
        )
        admission = existing.device_admission if existing is not None else None
        if args.device_account is not None and admission is None:
            if args.signature is not None:
                raise ValueError("device admission must be stored before submission")
            genesis = rpc.request("getGenesisHash", ())
            if not isinstance(genesis, str) or genesis != args.expected_genesis:
                raise ValueError("unexpected local validator genesis")
            raw = rpc.request(
                "getAccountInfo",
                (
                    args.device_account,
                    {
                        "commitment": "finalized",
                        "encoding": "base64",
                    },
                ),
            )
            current_slot = rpc.request("getSlot", ({"commitment": "finalized"},))
            if not isinstance(raw, dict) or not isinstance(raw.get("value"), dict):
                raise ValueError("registered device not finalized")
            current = raw["value"]
            observed_slot = raw["context"]["slot"]
            if (
                type(current_slot) is not int
                or type(observed_slot) is not int
                or not 0 <= current_slot - observed_slot <= 32
            ):
                raise ValueError("registry snapshot is not fresh")
            device = read_device(
                Pubkey.from_string(args.device_account),
                Pubkey.from_string(current["owner"]),
                base64.b64decode(current["data"][0], validate=True),
                finalized_slot=observed_slot,
            )
            fixture = json.loads(
                (database.parent / "signed-capture-evidence.json").read_bytes()
            )
            if fixture["source"] != "fixture":
                raise ValueError("isolated proof requires a test capture")
            signed = SignedCapture.model_validate(fixture["signed_capture"])
            tenant = signed.manifest.tenant_id
            manifest_sha256 = device.verify_capture(signed, tenant)
            admission = DeviceAdmission(
                genesis=genesis,
                registry_program=str(PROGRAM_ID),
                marketplace_program=args.program,
                campaign=args.campaign,
                campaign_id=args.campaign_id,
                claim=args.claim,
                mission_id=quote.mission_id,
                quote_id=quote.reward_quote_id,
                recipient=args.recipient,
                mint=args.mint,
                amount_atomic=quote.amount_atomic,
                expires_at_unix=quote.expires_at_ns // 1_000_000_000,
                tenant=tenant,
                manifest_sha256=manifest_sha256,
                dataset_sha256=fixture["value"]["dataset_sha256"],
                device=args.device_account,
                device_key=str(device.key),
                configuration=device.configuration.hex(),
                epoch=device.key_epoch,
                observed_slot=observed_slot,
            )
        store.begin_settlement(
            reward_quote_id=quote.reward_quote_id,
            settlement_id=quote.reward_quote_id,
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
            device_admission=admission,
        )
        if args.signature is None:
            return {
                "status": "RESERVED",
                "reward_quote_id": quote.reward_quote_id,
                "admission": None if admission is None else admission.model_dump(),
                "admission_sha256": None
                if admission is None
                else admission.digest().hex(),
            }
        store.record_settlement_submission(
            idempotency_key=quote.reward_quote_id,
            transaction_signature=args.signature,
        )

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
        # A confirmed transaction still needs a rooted slot on the isolated validator.
        deadline = time.monotonic() + 45.0
        while time.monotonic() < deadline:
            result = reconciler.reconcile_batch(now_ns=time.time_ns())
            for key in totals:
                totals[key] += getattr(result, key)
            attempt = next(
                item
                for item in recovered.snapshot(args.campaign_id).settlement_attempts
                if item.idempotency_key == quote.reward_quote_id
            )
            if attempt.status in ("FINALIZED", "FAILED"):
                break
            time.sleep(0.1)
        snapshot = recovered.snapshot(args.campaign_id)
        if attempt.status != "FINALIZED":
            events = recovered.settlement_events(attempt.idempotency_key)
            reason = (
                (events[-1].details.get("reason") if events else None)
                or attempt.failure_code
                or attempt.last_reconcile_error
                or "finalized evidence not observed"
            )
            raise RuntimeError(
                f"local settlement reconciliation ended in {attempt.status}: {reason}"
            )
        if not any(
            receipt.contribution_id == quote.contribution_id
            for receipt in snapshot.settlements
        ):
            raise RuntimeError(
                "finalized receipt does not match the capture contribution"
            )
        return {
            "execution_mode": "local-validator",
            "recovered_after_submission": True,
            "status": attempt.status,
            "transaction_signature": attempt.transaction_signature,
            "confirmation_slot": attempt.confirmation_slot,
            "settled_atomic": snapshot.campaign.settled_atomic,
            "reserved_atomic": snapshot.campaign.reserved_atomic,
            "receipt_count": len(snapshot.settlements),
            "capture_session_id": quote.session_id,
            "reward_quote_id": quote.reward_quote_id,
            "metrics": totals,
        }


if __name__ == "__main__":
    raise SystemExit(main())
