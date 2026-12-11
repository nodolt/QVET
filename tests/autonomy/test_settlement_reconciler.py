from __future__ import annotations

import base64
import hashlib
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.missions.manager import generate_mapping_mission
from qvet_autonomy.rewards.quoter import quote_reward
from qvet_autonomy.workflow import AutonomyWorkflowStore
from qvet_autonomy.workflow.reconciliation import (
    ReconciliationPolicy,
    SettlementReconciler,
)

PROGRAM = "E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR"
CONFIG = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
CAMPAIGN = "Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb"
VAULT = "4Nd1m2qR8MTTqRZvMDoLeS5ar5GZ3JpQfW7hVDfx9HrU"
MINT = "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
RECIPIENT = "9xQeWvG816bUx9EPfG9tYdEZsN9NggcGfmwMZCzH8z9v"
CONTRIBUTOR_TOKEN = "7XSJm4ZtQF2Fv9XoUqV5Yz2rGkC8eA3pNwL6bH1dT9sM"
TREASURY_TOKEN = "Vote111111111111111111111111111111111111111"
CLAIM = "8qbHbw2BbbTHBW1sbeqakYXV5qNhXL1uGQVD6VgQ7V6E"
SIGNER = "H3MHL9XuSuWrxsCHN9mPuPm2wBzMkzroM9oypEQqzYx5"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
SIGNATURE = "3" * 88
QUOTE_ID = "12360c3efaccb0e0c83df94eed103b62"
CONFIRMED_AT_NS = 1_800_000_001_000_000_000


class RpcTransport(Protocol):
    def request(self, method: str, params: Sequence[object]) -> object: ...


class SequenceRpc:
    def __init__(self, responses: Sequence[object]) -> None:
        self._responses = list(responses)
        self.calls: list[str] = []

    def request(self, method: str, params: Sequence[object]) -> object:
        del params
        self.calls.append(method)
        if not self._responses:
            raise AssertionError(f"unexpected RPC request: {method}")
        response = self._responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


class SettlementReconcilerTests(unittest.TestCase):
    def test_finalizes_against_second_precision_block_time(self) -> None:
        submitted_at_ns = CONFIRMED_AT_NS + 250_000_000
        with (
            tempfile.TemporaryDirectory() as directory,
            _seed_store(
                Path(directory) / "workflow.sqlite3", submitted_at_ns=submitted_at_ns
            ) as store,
        ):
            result = _reconciler(
                store, SequenceRpc(_finalized_responses())
            ).reconcile_batch(
                now_ns=submitted_at_ns + 1,
            )
            snapshot = store.snapshot("campaign-001")
        self.assertEqual(result.finalized, 1)
        self.assertEqual(snapshot.settlements[0].confirmed_at_ns, submitted_at_ns + 1)

    def test_lagging_block_estimate_does_not_override_finalized_evidence(self) -> None:
        submitted_at_ns = CONFIRMED_AT_NS + 1_000_000_000
        with (
            tempfile.TemporaryDirectory() as directory,
            _seed_store(
                Path(directory) / "workflow.sqlite3", submitted_at_ns=submitted_at_ns
            ) as store,
        ):
            result = _reconciler(
                store, SequenceRpc(_finalized_responses())
            ).reconcile_batch(
                now_ns=submitted_at_ns + 1,
            )
            snapshot = store.snapshot("campaign-001")
            event = store.settlement_events(QUOTE_ID)[-1]
        self.assertEqual(result.finalized, 1)
        self.assertEqual(snapshot.campaign.reserved_atomic, 0)
        self.assertEqual(snapshot.campaign.settled_atomic, 2_500_000)
        self.assertEqual(snapshot.settlements[0].confirmed_at_ns, submitted_at_ns + 1)
        self.assertEqual(event.event_type, "RECONCILIATION_FINALIZED")
        self.assertEqual(
            event.details["chain_block_time_seconds"],
            CONFIRMED_AT_NS // 1_000_000_000,
        )

    def test_resumes_confirmation_without_rewriting_observation_time(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            _seed_store(Path(directory) / "workflow.sqlite3") as store,
        ):
            store.confirm_settlement(
                idempotency_key=QUOTE_ID,
                transaction_signature=SIGNATURE,
                confirmation_slot=123,
                confirmed_at_ns=CONFIRMED_AT_NS + 1,
            )
            result = _reconciler(
                store, SequenceRpc(_finalized_responses())
            ).reconcile_batch(
                now_ns=CONFIRMED_AT_NS + 2,
            )
            snapshot = store.snapshot("campaign-001")
        self.assertEqual(result.finalized, 1)
        self.assertEqual(snapshot.settlements[0].confirmed_at_ns, CONFIRMED_AT_NS + 1)

    def test_finalizes_verified_transaction_and_durable_accounting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            rpc = SequenceRpc(_finalized_responses())
            reconciler = _reconciler(store, rpc)

            result = reconciler.reconcile_batch(now_ns=CONFIRMED_AT_NS + 1)
            snapshot = store.snapshot("campaign-001")
            store.close()

        self.assertEqual(result.scanned, 1)
        self.assertEqual(result.finalized, 1)
        self.assertEqual(result.pending, 0)
        self.assertEqual(result.failed, 0)
        self.assertEqual(snapshot.campaign.settled_atomic, 2_500_000)
        self.assertEqual(snapshot.campaign.reserved_atomic, 0)
        self.assertEqual(snapshot.settlement_attempts[0].status, "FINALIZED")
        self.assertEqual(
            snapshot.settlements[0].transaction_signature,
            SIGNATURE,
        )
        self.assertEqual(
            rpc.calls,
            ["getSignatureStatuses", "getTransaction", "getMultipleAccounts"],
        )

    def test_finalized_reward_survives_later_pause_and_rotation(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            _seed_store(Path(directory) / "workflow.sqlite3") as store,
        ):
            rpc = SequenceRpc(_finalized_responses(rotated_and_paused=True))
            result = _reconciler(store, rpc).reconcile_batch(now_ns=CONFIRMED_AT_NS + 1)
            self.assertEqual(result.finalized, 1)
            self.assertEqual(
                store.snapshot("campaign-001").campaign.settled_atomic, 2_500_000
            )

    def test_accepts_documented_optional_token_balance_metadata_omission(
        self,
    ) -> None:
        responses = _finalized_responses()
        transaction = responses[1]
        self.assertIsInstance(transaction, dict)
        assert isinstance(transaction, dict)
        metadata = transaction.get("meta")
        self.assertIsInstance(metadata, dict)
        assert isinstance(metadata, dict)
        for key in ("preTokenBalances", "postTokenBalances"):
            balances = metadata.get(key)
            self.assertIsInstance(balances, list)
            assert isinstance(balances, list)
            for balance in balances:
                self.assertIsInstance(balance, dict)
                assert isinstance(balance, dict)
                balance.pop("owner")
                balance.pop("programId")

        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            result = _reconciler(store, SequenceRpc(responses)).reconcile_batch(
                now_ns=CONFIRMED_AT_NS + 1
            )
            attempt = store.snapshot("campaign-001").settlement_attempts[0]
            store.close()

        self.assertEqual(result.finalized, 1)
        self.assertEqual(attempt.status, "FINALIZED")

    def test_unknown_signature_stays_pending_with_bounded_backoff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            rpc = SequenceRpc([{"context": {"slot": 50}, "value": [None]}])
            reconciler = _reconciler(store, rpc)

            first = reconciler.reconcile_batch(now_ns=CONFIRMED_AT_NS + 1)
            immediate = reconciler.reconcile_batch(now_ns=CONFIRMED_AT_NS + 2)
            attempt = store.snapshot("campaign-001").settlement_attempts[0]
            store.close()

        self.assertEqual(first.pending, 1)
        self.assertEqual(first.rpc_errors, 0)
        self.assertEqual(immediate.scanned, 0)
        self.assertEqual(attempt.status, "SUBMITTED")
        self.assertEqual(attempt.reconcile_attempts, 1)
        self.assertGreater(attempt.next_reconcile_at_ns or 0, CONFIRMED_AT_NS + 2)

    def test_rpc_timeout_stays_pending_and_records_operational_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            rpc = SequenceRpc([TimeoutError("RPC deadline exceeded")])
            reconciler = _reconciler(store, rpc)

            result = reconciler.reconcile_batch(now_ns=CONFIRMED_AT_NS + 1)
            attempt = store.snapshot("campaign-001").settlement_attempts[0]
            events = store.settlement_events(attempt.idempotency_key)
            store.close()

        self.assertEqual(result.pending, 1)
        self.assertEqual(result.rpc_errors, 1)
        self.assertEqual(attempt.status, "SUBMITTED")
        self.assertEqual(attempt.last_reconcile_error, "RPC_UNAVAILABLE")
        self.assertEqual(events[-1].event_type, "RECONCILIATION_RETRY_SCHEDULED")

    def test_delayed_finality_resumes_after_restart(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.sqlite3"
            store = _seed_store(path)
            pending_rpc = SequenceRpc(
                [
                    {
                        "context": {"slot": 80},
                        "value": [
                            {
                                "slot": 79,
                                "confirmations": 1,
                                "err": None,
                                "confirmationStatus": "confirmed",
                            }
                        ],
                    }
                ]
            )
            first = _reconciler(store, pending_rpc).reconcile_batch(
                now_ns=CONFIRMED_AT_NS + 1
            )
            due_at = (
                store.snapshot("campaign-001")
                .settlement_attempts[0]
                .next_reconcile_at_ns
            )
            store.close()

            reopened = AutonomyWorkflowStore(path)
            final = _reconciler(
                reopened, SequenceRpc(_finalized_responses())
            ).reconcile_batch(now_ns=(due_at or 0) + 1)
            attempt = reopened.snapshot("campaign-001").settlement_attempts[0]
            reopened.close()

        self.assertEqual(first.pending, 1)
        self.assertEqual(final.finalized, 1)
        self.assertEqual(attempt.status, "FINALIZED")

    def test_finalized_execution_error_fails_once_and_releases_budget(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            rpc = SequenceRpc(
                [
                    {
                        "context": {"slot": 123},
                        "value": [
                            {
                                "slot": 123,
                                "confirmations": None,
                                "err": {"InstructionError": [0, "Custom"]},
                                "confirmationStatus": "finalized",
                            }
                        ],
                    }
                ]
            )

            result = _reconciler(store, rpc).reconcile_batch(now_ns=CONFIRMED_AT_NS + 1)
            snapshot = store.snapshot("campaign-001")
            store.close()

        self.assertEqual(result.failed, 1)
        self.assertEqual(snapshot.settlement_attempts[0].status, "FAILED")
        self.assertEqual(
            snapshot.settlement_attempts[0].failure_code,
            "TRANSACTION_EXECUTION_FAILED",
        )
        self.assertEqual(snapshot.campaign.reserved_atomic, 0)
        self.assertEqual(snapshot.campaign.settled_atomic, 0)

    def test_finalized_status_without_transaction_holds_reservation_after_restart(
        self,
    ) -> None:
        responses = _finalized_responses()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.sqlite3"
            store = _seed_store(path)
            try:
                lagging = SequenceRpc([responses[0], None])
                first = _reconciler(store, lagging).reconcile_batch(
                    now_ns=CONFIRMED_AT_NS + 1
                )
                snapshot = store.snapshot("campaign-001")
            finally:
                store.close()
            attempt = snapshot.settlement_attempts[0]
            self.assertEqual(lagging.calls, ["getSignatureStatuses", "getTransaction"])
            self.assertEqual((first.finalized, first.failed, first.pending), (0, 0, 1))
            self.assertEqual(attempt.status, "SUBMITTED")
            self.assertEqual(attempt.transaction_signature, SIGNATURE)
            self.assertEqual(attempt.last_reconcile_error, "TRANSACTION_NOT_AVAILABLE")
            self.assertEqual(snapshot.campaign.reserved_atomic, 2_500_000)
            self.assertEqual(snapshot.campaign.settled_atomic, 0)
            self.assertEqual(snapshot.settlements, ())
            due = attempt.next_reconcile_at_ns
            assert due is not None

            reopened = AutonomyWorkflowStore(path)
            try:
                self.assertEqual(reopened.snapshot("campaign-001"), snapshot)
                rpc = SequenceRpc(responses)
                worker = _reconciler(reopened, rpc, worker_id="worker-b")
                self.assertEqual(worker.reconcile_batch(now_ns=due).finalized, 1)
                self.assertEqual(worker.reconcile_batch(now_ns=due + 1).scanned, 0)
                final = reopened.snapshot("campaign-001")
            finally:
                reopened.close()
        self.assertEqual(
            rpc.calls, ["getSignatureStatuses", "getTransaction", "getMultipleAccounts"]
        )
        self.assertEqual(final.campaign.reserved_atomic, 0)
        self.assertEqual(final.campaign.settled_atomic, 2_500_000)
        self.assertEqual(len(final.settlements), 1)
        self.assertEqual(final.settlements[0].transaction_signature, SIGNATURE)
        self.assertEqual(final.settlements[0].slot, 123)
        self.assertEqual(final.settlement_attempts[0].claim_address, CLAIM)

    def test_conflicting_finalized_payout_never_updates_accounting(self) -> None:
        responses = _finalized_responses(contributor_post=2_449_999)
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")

            result = _reconciler(store, SequenceRpc(responses)).reconcile_batch(
                now_ns=CONFIRMED_AT_NS + 1
            )
            snapshot = store.snapshot("campaign-001")
            events = store.settlement_events(QUOTE_ID)
            store.close()

        self.assertEqual(result.failed, 1)
        self.assertEqual(
            snapshot.settlement_attempts[0].failure_code,
            "ON_CHAIN_EVIDENCE_CONFLICT",
        )
        self.assertEqual(snapshot.campaign.settled_atomic, 0)
        self.assertEqual(snapshot.settlements, ())
        self.assertEqual(events[-1].event_type, "RECONCILIATION_FAILED")
        self.assertEqual(
            events[-1].details["reason"],
            "token balance deltas differ from reward accounting",
        )

    def test_active_lease_prevents_duplicate_worker_processing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = _seed_store(Path(directory) / "workflow.sqlite3")
            leased = store.lease_pending_settlements(
                worker_id="worker-a",
                now_ns=CONFIRMED_AT_NS,
                lease_duration_ns=30_000_000_000,
                limit=10,
            )
            rpc = SequenceRpc(_finalized_responses())

            result = _reconciler(store, rpc, worker_id="worker-b").reconcile_batch(
                now_ns=CONFIRMED_AT_NS + 1
            )
            store.close()

        self.assertEqual(len(leased), 1)
        self.assertEqual(result.scanned, 0)
        self.assertEqual(rpc.calls, [])


def _reconciler(
    store: AutonomyWorkflowStore,
    rpc: RpcTransport,
    *,
    worker_id: str = "worker-a",
) -> SettlementReconciler:
    return SettlementReconciler(
        store=store,
        rpc=rpc,
        worker_id=worker_id,
        policy=ReconciliationPolicy(
            batch_size=10,
            lease_duration_ns=30_000_000_000,
            initial_backoff_ns=1_000_000_000,
            maximum_backoff_ns=8_000_000_000,
        ),
    )


def _seed_store(
    path: Path, *, submitted_at_ns: int | None = None
) -> AutonomyWorkflowStore:
    mission = _mission()
    quote = _quote(mission)
    store = AutonomyWorkflowStore(path)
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
        settlement_id="settlement-001",
        idempotency_key=quote.reward_quote_id,
        network="localnet",
        program_address=PROGRAM,
        marketplace_config_address=CONFIG,
        campaign_address=CAMPAIGN,
        campaign_vault_address=VAULT,
        claim_address=CLAIM,
        recipient=RECIPIENT,
        contributor_token_account=CONTRIBUTOR_TOKEN,
        treasury_token_account=TREASURY_TOKEN,
        mint=MINT,
        submitted_at_ns=mission.valid_from_ns + 1
        if submitted_at_ns is None
        else submitted_at_ns,
    )
    store.record_settlement_submission(
        idempotency_key=quote.reward_quote_id,
        transaction_signature=SIGNATURE,
    )
    return store


def _finalized_responses(
    *,
    contributor_post: int = 2_450_000,
    rotated_and_paused: bool = False,
) -> list[object]:
    return [
        {
            "context": {"slot": 123},
            "value": [
                {
                    "slot": 123,
                    "confirmations": None,
                    "err": None,
                    "confirmationStatus": "finalized",
                }
            ],
        },
        _transaction(contributor_post=contributor_post),
        {
            "context": {"slot": 123},
            "value": [
                _account(
                    PROGRAM,
                    _marketplace_config_data(rotated_and_paused=rotated_and_paused),
                ),
                _account(PROGRAM, _campaign_data()),
                _account(PROGRAM, _claim_data()),
            ],
        },
    ]


def _transaction(*, contributor_post: int) -> object:
    accounts = [
        SIGNER,
        CONFIG,
        CAMPAIGN,
        VAULT,
        MINT,
        RECIPIENT,
        CONTRIBUTOR_TOKEN,
        TREASURY_TOKEN,
        CLAIM,
        TOKEN_PROGRAM,
        SYSTEM_PROGRAM,
        PROGRAM,
    ]
    instruction = (
        _anchor_discriminator("global", "settle_reward")
        + _borsh_string(QUOTE_ID)
        + (2_500_000).to_bytes(8, "little")
        + (1_800_086_400).to_bytes(8, "little", signed=True)
    )
    return {
        "slot": 123,
        "blockTime": 1_800_000_001,
        "meta": {
            "err": None,
            "fee": 5_000,
            "preBalances": [0] * len(accounts),
            "postBalances": [0] * len(accounts),
            "preTokenBalances": [
                _token_balance(3, CAMPAIGN, 10_000_000),
                _token_balance(6, RECIPIENT, 0),
                _token_balance(7, CONFIG, 0),
            ],
            "postTokenBalances": [
                _token_balance(3, CAMPAIGN, 7_500_000),
                _token_balance(6, RECIPIENT, contributor_post),
                _token_balance(7, CONFIG, 50_000),
            ],
            "loadedAddresses": {"writable": [], "readonly": []},
        },
        "transaction": {
            "signatures": [SIGNATURE],
            "message": {
                "accountKeys": accounts,
                "header": {
                    "numRequiredSignatures": 1,
                    "numReadonlySignedAccounts": 0,
                    "numReadonlyUnsignedAccounts": 4,
                },
                "recentBlockhash": "11111111111111111111111111111111",
                "instructions": [
                    {
                        "programIdIndex": 11,
                        "accounts": [1, 2, 3, 4, 5, 6, 7, 8, 0, 9, 10],
                        "data": _base58_encode(instruction),
                        "stackHeight": 1,
                    }
                ],
            },
        },
        "version": 0,
    }


def _token_balance(account_index: int, owner: str, amount: int) -> object:
    return {
        "accountIndex": account_index,
        "mint": MINT,
        "owner": owner,
        "programId": TOKEN_PROGRAM,
        "uiTokenAmount": {
            "amount": str(amount),
            "decimals": 6,
            "uiAmount": amount / 1_000_000,
            "uiAmountString": f"{amount / 1_000_000:.6f}",
        },
    }


def _account(owner: str, payload: bytes) -> object:
    return {
        "data": [base64.b64encode(payload).decode("ascii"), "base64"],
        "executable": False,
        "lamports": 1_000_000,
        "owner": owner,
        "rentEpoch": 0,
        "space": len(payload),
    }


def _marketplace_config_data(*, rotated_and_paused: bool = False) -> bytes:
    return b"".join(
        (
            _anchor_discriminator("account", "MarketplaceConfig"),
            _base58_decode(SIGNER),
            _base58_decode(RECIPIENT if rotated_and_paused else SIGNER),
            _base58_decode(MINT),
            _base58_decode(TREASURY_TOKEN),
            (200).to_bytes(2, "little"),
            bytes([rotated_and_paused]),
            b"\xff",
        )
    )


def _campaign_data() -> bytes:
    payload = b"".join(
        (
            _anchor_discriminator("account", "Campaign"),
            _base58_decode(SIGNER),
            _base58_decode(MINT),
            _base58_decode(VAULT),
            (10_000_000).to_bytes(8, "little"),
            (7_500_000).to_bytes(8, "little"),
            (2_500_000).to_bytes(8, "little"),
            (1_800_086_400).to_bytes(8, "little", signed=True),
            b"\x00",
            b"\xff",
            _borsh_string("campaign-001"),
        )
    )
    return payload.ljust(174, b"\x00")


def _claim_data() -> bytes:
    payload = b"".join(
        (
            _anchor_discriminator("account", "RewardClaim"),
            _base58_decode(RECIPIENT),
            (2_500_000).to_bytes(8, "little"),
            (1_800_000_001).to_bytes(8, "little", signed=True),
            b"\xff",
            _borsh_string(QUOTE_ID),
        )
    )
    return payload.ljust(93, b"\x00")


def _anchor_discriminator(namespace: str, name: str) -> bytes:
    return hashlib.sha256(f"{namespace}:{name}".encode()).digest()[:8]


def _borsh_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    return len(encoded).to_bytes(4, "little") + encoded


def _base58_encode(payload: bytes) -> str:
    zeroes = len(payload) - len(payload.lstrip(b"\x00"))
    value = int.from_bytes(payload, "big")
    encoded = ""
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    while value:
        value, remainder = divmod(value, 58)
        encoded = alphabet[remainder] + encoded
    return "1" * zeroes + encoded


def _base58_decode(value: str) -> bytes:
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    decoded = 0
    for character in value:
        decoded = decoded * 58 + alphabet.index(character)
    zeroes = len(value) - len(value.lstrip("1"))
    payload = decoded.to_bytes((decoded.bit_length() + 7) // 8, "big")
    result = b"\x00" * zeroes + payload
    if len(result) != 32:
        raise AssertionError(f"test address is not 32 bytes: {value}")
    return result


def _mission() -> MappingMissionV1:
    return generate_mapping_mission(
        campaign_id="campaign-001",
        target_cells=("8928308280fffff",),
        valid_from_ns=1_800_000_000_000_000_000,
        valid_until_ns=1_800_086_400_000_000_000,
        minimum_quality=0.8,
        budget_atomic=10_000_000,
        max_bounty_atomic=2_500_000,
        created_at_ns=1_799_999_000_000_000_000,
    )


def _quote(mission: MappingMissionV1) -> RewardQuoteV1:
    return quote_reward(
        mission=mission,
        session_id="session-001",
        chunk_ids=("chunk-001", "chunk-002"),
        coverage_score=1.0,
        quality_score=0.9,
        freshness_multiplier=1.25,
        base_bounty_atomic=mission.max_bounty_atomic,
        created_at_ns=mission.valid_from_ns + 1,
    )


if __name__ == "__main__":
    unittest.main()
