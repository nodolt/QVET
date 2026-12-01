"""Authenticated, restart-safe reconciliation for Solana reward settlements."""

from __future__ import annotations

import base64
import binascii
import hashlib
import http.client
import json
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.contracts.settlement_receipt import SettlementReceiptV1
from qvet_autonomy.workflow.store import AutonomyWorkflowStore, SettlementAttempt

TOKEN_PROGRAM_ADDRESS = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SYSTEM_PROGRAM_ADDRESS = "11111111111111111111111111111111"
_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASIS_POINT_SCALE = 10_000


class SolanaRpcTransport(Protocol):
    def request(self, method: str, params: Sequence[object]) -> object: ...


@dataclass(frozen=True, slots=True)
class ReconciliationPolicy:
    batch_size: int = 50
    lease_duration_ns: int = 30_000_000_000
    initial_backoff_ns: int = 1_000_000_000
    maximum_backoff_ns: int = 60_000_000_000

    def __post_init__(self) -> None:
        if self.batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if self.lease_duration_ns <= 0:
            raise ValueError("lease_duration_ns must be positive")
        if self.initial_backoff_ns <= 0:
            raise ValueError("initial_backoff_ns must be positive")
        if self.maximum_backoff_ns < self.initial_backoff_ns:
            raise ValueError("maximum_backoff_ns must not be below initial_backoff_ns")


@dataclass(frozen=True, slots=True)
class ReconciliationBatchResult:
    scanned: int
    finalized: int
    pending: int
    failed: int
    rpc_errors: int


@dataclass(frozen=True, slots=True)
class _MarketplaceConfigState:
    allowed_mint: str
    treasury_token_account: str
    fee_bps: int


@dataclass(frozen=True, slots=True)
class _TransactionEvidence:
    slot: int
    block_time_seconds: int | None
    account_keys: tuple[str, ...]
    signer_keys: tuple[str, ...]
    instructions: tuple[Mapping[str, object], ...]
    pre_token_balances: tuple[Mapping[str, object], ...]
    post_token_balances: tuple[Mapping[str, object], ...]


class HttpSolanaRpcTransport:
    """Small JSON-RPC transport for a configured Solana HTTP endpoint."""

    def __init__(
        self,
        endpoint: str,
        *,
        timeout_seconds: float = 10.0,
        loopback_only: bool = False,
    ) -> None:
        parsed = urlparse(endpoint)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Solana RPC endpoint must be an HTTP URL")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if loopback_only and (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.params
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("expected a literal loopback HTTP endpoint")
        self._endpoint = endpoint
        self._loopback_port = (parsed.port or 80) if loopback_only else None
        self._timeout_seconds = timeout_seconds
        self._request_id = 0

    def request(self, method: str, params: Sequence[object]) -> object:
        if not method:
            raise ValueError("RPC method must not be empty")
        self._request_id += 1
        request_id = self._request_id
        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": list(params),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        try:
            if self._loopback_port is not None:
                connection = http.client.HTTPConnection(
                    "127.0.0.1",
                    self._loopback_port,
                    timeout=self._timeout_seconds,
                )
                try:
                    connection.request("POST", "/", body=payload, headers=headers)
                    response = connection.getresponse()
                    if response.status != 200:
                        raise _RpcUnavailable(
                            "loopback validator returned a non-success status"
                        )
                    response_payload = response.read(65537)
                    if len(response_payload) > 65536:
                        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
                finally:
                    connection.close()
            else:
                request = urllib.request.Request(
                    self._endpoint, data=payload, headers=headers, method="POST"
                )
                with urllib.request.urlopen(
                    request, timeout=self._timeout_seconds
                ) as response:
                    response_payload = response.read()
        except (OSError, http.client.HTTPException) as error:
            raise _RpcUnavailable("Solana RPC request failed") from error
        try:
            decoded: object = json.loads(response_payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE") from error
        envelope = _mapping(decoded, "JSON-RPC response")
        if envelope.get("jsonrpc") != "2.0" or envelope.get("id") != request_id:
            raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
        rpc_error = envelope.get("error")
        if rpc_error is not None:
            raise _RpcUnavailable("Solana RPC returned an error")
        if "result" not in envelope:
            raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
        return envelope["result"]


class SettlementReconciler:
    def __init__(
        self,
        *,
        store: AutonomyWorkflowStore,
        rpc: SolanaRpcTransport,
        worker_id: str,
        policy: ReconciliationPolicy | None = None,
    ) -> None:
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty")
        self._store = store
        self._rpc = rpc
        self._worker_id = worker_id
        self._policy = policy or ReconciliationPolicy()

    def reconcile_batch(self, *, now_ns: int) -> ReconciliationBatchResult:
        attempts = self._store.lease_pending_settlements(
            worker_id=self._worker_id,
            now_ns=now_ns,
            lease_duration_ns=self._policy.lease_duration_ns,
            limit=self._policy.batch_size,
        )
        finalized = 0
        pending = 0
        failed = 0
        rpc_errors = 0
        for attempt in attempts:
            try:
                outcome = self._reconcile_attempt(attempt=attempt, now_ns=now_ns)
            except (_RpcUnavailable, TimeoutError, OSError):
                self._schedule_retry(
                    attempt=attempt,
                    now_ns=now_ns,
                    error_code="RPC_UNAVAILABLE",
                )
                pending += 1
                rpc_errors += 1
                continue
            except _RpcEvidenceUnavailable as error:
                self._schedule_retry(
                    attempt=attempt,
                    now_ns=now_ns,
                    error_code=error.code,
                )
                pending += 1
                rpc_errors += 1
                continue
            except _EvidenceConflict as error:
                self._store.fail_settlement(
                    idempotency_key=attempt.idempotency_key,
                    failure_code="ON_CHAIN_EVIDENCE_CONFLICT",
                    failed_at_ns=now_ns,
                    failure_details={"reason": str(error)},
                )
                failed += 1
                continue
            if outcome == "FINALIZED":
                finalized += 1
            elif outcome == "FAILED":
                failed += 1
            else:
                pending += 1
        return ReconciliationBatchResult(
            scanned=len(attempts),
            finalized=finalized,
            pending=pending,
            failed=failed,
            rpc_errors=rpc_errors,
        )

    def _reconcile_attempt(self, *, attempt: SettlementAttempt, now_ns: int) -> str:
        signature = attempt.transaction_signature
        if signature is None:
            self._schedule_retry(
                attempt=attempt,
                now_ns=now_ns,
                error_code="SIGNATURE_NOT_RECORDED",
            )
            return "PENDING"
        status_result = self._rpc.request(
            "getSignatureStatuses",
            ([signature], {"searchTransactionHistory": True}),
        )
        status = _signature_status(status_result)
        if status is None or status.get("confirmationStatus") != "finalized":
            self._schedule_retry(attempt=attempt, now_ns=now_ns, error_code=None)
            return "PENDING"
        if status.get("err") is not None:
            self._store.fail_settlement(
                idempotency_key=attempt.idempotency_key,
                failure_code="TRANSACTION_EXECUTION_FAILED",
                failed_at_ns=now_ns,
                failure_details={
                    "reason": "finalized transaction status reports an execution error"
                },
            )
            return "FAILED"
        status_slot = _non_negative_int(status.get("slot"), "signature status slot")
        transaction_result = self._rpc.request(
            "getTransaction",
            (
                signature,
                {
                    "commitment": "finalized",
                    "encoding": "json",
                    "maxSupportedTransactionVersion": 0,
                },
            ),
        )
        if transaction_result is None:
            raise _RpcEvidenceUnavailable("TRANSACTION_NOT_AVAILABLE")
        evidence = _transaction_evidence(transaction_result, signature)
        if evidence.slot != status_slot:
            raise _EvidenceConflict("transaction slot differs from signature status")
        addresses = _required_addresses(attempt)
        if (
            attempt.device_admission is not None
            and self._rpc.request("getGenesisHash", ())
            != attempt.device_admission.genesis
        ):
            raise _EvidenceConflict("settlement RPC is not the admitted genesis")
        account_result = self._rpc.request(
            "getMultipleAccounts",
            (
                [addresses.config, addresses.campaign, addresses.claim],
                {
                    "commitment": "finalized",
                    "encoding": "base64",
                    "minContextSlot": evidence.slot,
                },
            ),
        )
        quote, mission = self._store.settlement_lineage(attempt.idempotency_key)
        config = _verify_program_accounts(
            account_result=account_result,
            attempt=attempt,
            transaction_slot=evidence.slot,
            quote=quote,
            campaign_id=mission.campaign_id,
        )
        _verify_transaction(
            evidence=evidence,
            attempt=attempt,
            quote=quote,
            campaign_id=mission.campaign_id,
            config=config,
        )
        # Finality comes from the verified slot and program evidence, not the estimated block time.
        confirmed_at_ns = (
            now_ns if attempt.confirmed_at_ns is None else attempt.confirmed_at_ns
        )
        if now_ns < max(attempt.submitted_at_ns, confirmed_at_ns):
            raise _RpcEvidenceUnavailable("RECONCILIATION_CLOCK_REGRESSION")
        self._store.confirm_settlement(
            idempotency_key=attempt.idempotency_key,
            transaction_signature=signature,
            confirmation_slot=evidence.slot,
            confirmed_at_ns=confirmed_at_ns,
        )
        receipt = SettlementReceiptV1(
            settlement_id=attempt.settlement_id,
            contribution_id=quote.contribution_id,
            campaign_id=mission.campaign_id,
            mission_id=quote.mission_id,
            recipient=attempt.recipient,
            mint=attempt.mint,
            amount_atomic=quote.amount_atomic,
            network=attempt.network,
            transaction_signature=signature,
            confirmation_status="CONFIRMED",
            submitted_at_ns=attempt.submitted_at_ns,
            confirmed_at_ns=confirmed_at_ns,
            idempotency_key=attempt.idempotency_key,
            slot=evidence.slot,
        )
        self._store.finalize_settlement(
            receipt=receipt,
            finalized_at_ns=now_ns,
            chain_block_time_seconds=evidence.block_time_seconds,
        )
        return "FINALIZED"

    def _schedule_retry(
        self,
        *,
        attempt: SettlementAttempt,
        now_ns: int,
        error_code: str | None,
    ) -> None:
        exponent = min(attempt.reconcile_attempts, 62)
        delay = min(
            self._policy.initial_backoff_ns * (2**exponent),
            self._policy.maximum_backoff_ns,
        )
        self._store.record_reconciliation_retry(
            idempotency_key=attempt.idempotency_key,
            worker_id=self._worker_id,
            reconciled_at_ns=now_ns,
            next_reconcile_at_ns=now_ns + delay,
            error_code=error_code,
        )


@dataclass(frozen=True, slots=True)
class _RequiredAddresses:
    program: str
    config: str
    campaign: str
    vault: str
    claim: str
    contributor_token: str
    treasury_token: str


def _required_addresses(attempt: SettlementAttempt) -> _RequiredAddresses:
    values = (
        (attempt.program_address, "program address"),
        (attempt.marketplace_config_address, "marketplace config address"),
        (attempt.campaign_address, "campaign address"),
        (attempt.campaign_vault_address, "campaign vault address"),
        (attempt.claim_address, "claim address"),
        (attempt.contributor_token_account, "contributor token account"),
        (attempt.treasury_token_account, "treasury token account"),
    )
    missing = [name for value, name in values if value is None]
    if missing:
        raise _EvidenceConflict(f"missing settlement binding: {', '.join(missing)}")
    return _RequiredAddresses(
        program=attempt.program_address or "",
        config=attempt.marketplace_config_address or "",
        campaign=attempt.campaign_address or "",
        vault=attempt.campaign_vault_address or "",
        claim=attempt.claim_address or "",
        contributor_token=attempt.contributor_token_account or "",
        treasury_token=attempt.treasury_token_account or "",
    )


def _signature_status(result: object) -> Mapping[str, object] | None:
    response = _mapping(result, "getSignatureStatuses result")
    values = _sequence(response.get("value"), "signature statuses")
    if len(values) != 1:
        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
    status = values[0]
    if status is None:
        return None
    return _mapping(status, "signature status")


def _transaction_evidence(result: object, signature: str) -> _TransactionEvidence:
    response = _mapping(result, "getTransaction result")
    slot = _non_negative_int(response.get("slot"), "transaction slot")
    raw_block_time = response.get("blockTime")
    block_time = (
        None
        if raw_block_time is None
        else _non_negative_int(raw_block_time, "transaction block time")
    )
    transaction = _mapping(response.get("transaction"), "transaction")
    signatures = _sequence(transaction.get("signatures"), "transaction signatures")
    if not signatures or signatures[0] != signature:
        raise _EvidenceConflict("transaction signature does not match submission")
    message = _mapping(transaction.get("message"), "transaction message")
    static_keys = tuple(
        _string(item, "transaction account key")
        for item in _sequence(message.get("accountKeys"), "transaction account keys")
    )
    metadata = _mapping(response.get("meta"), "transaction metadata")
    if metadata.get("err") is not None:
        raise _EvidenceConflict("transaction metadata reports execution failure")
    loaded = _mapping(metadata.get("loadedAddresses"), "loaded addresses")
    loaded_writable = tuple(
        _string(item, "loaded writable address")
        for item in _sequence(loaded.get("writable"), "loaded writable addresses")
    )
    loaded_readonly = tuple(
        _string(item, "loaded readonly address")
        for item in _sequence(loaded.get("readonly"), "loaded readonly addresses")
    )
    account_keys = static_keys + loaded_writable + loaded_readonly
    header = _mapping(message.get("header"), "transaction message header")
    signer_count = _non_negative_int(
        header.get("numRequiredSignatures"), "transaction signer count"
    )
    if not 1 <= signer_count <= len(static_keys) or signer_count != len(signatures):
        raise _EvidenceConflict(
            "transaction signer count differs from the signed message"
        )
    instructions = _sequence(message.get("instructions"), "transaction instructions")
    parsed_instructions: list[Mapping[str, object]] = []
    for raw_instruction in instructions:
        instruction = _mapping(raw_instruction, "transaction instruction")
        program_index = _non_negative_int(
            instruction.get("programIdIndex"), "program ID index"
        )
        if program_index >= len(account_keys):
            raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
        parsed_instructions.append(instruction)
    if not parsed_instructions:
        raise _EvidenceConflict("transaction has no instructions")
    return _TransactionEvidence(
        slot=slot,
        block_time_seconds=block_time,
        account_keys=account_keys,
        signer_keys=static_keys[:signer_count],
        instructions=tuple(parsed_instructions),
        pre_token_balances=tuple(
            _mapping(item, "pre token balance")
            for item in _sequence(
                metadata.get("preTokenBalances"), "pre token balances"
            )
        ),
        post_token_balances=tuple(
            _mapping(item, "post token balance")
            for item in _sequence(
                metadata.get("postTokenBalances"), "post token balances"
            )
        ),
    )


def _verify_program_accounts(
    *,
    account_result: object,
    attempt: SettlementAttempt,
    transaction_slot: int,
    quote: RewardQuoteV1,
    campaign_id: str,
) -> _MarketplaceConfigState:
    addresses = _required_addresses(attempt)
    response = _mapping(account_result, "getMultipleAccounts result")
    context = _mapping(response.get("context"), "account response context")
    context_slot = _non_negative_int(context.get("slot"), "account context slot")
    if context_slot < transaction_slot:
        raise _RpcEvidenceUnavailable("STALE_ACCOUNT_RESPONSE")
    accounts = _sequence(response.get("value"), "program accounts")
    if len(accounts) != 3 or any(account is None for account in accounts):
        raise _RpcEvidenceUnavailable("PROGRAM_ACCOUNT_NOT_AVAILABLE")
    config_reader = _anchor_account_reader(
        accounts[0], addresses.program, "MarketplaceConfig"
    )
    config_reader.pubkey("admin")
    config_reader.pubkey("settlement authority")
    allowed_mint = config_reader.pubkey("allowed mint")
    treasury_token = config_reader.pubkey("treasury token account")
    fee_bps = config_reader.u16("fee basis points")
    config_reader.boolean("marketplace pause state")
    config_reader.u8("marketplace bump")
    config_reader.finish("MarketplaceConfig", allow_zero_padding=True)
    config = _MarketplaceConfigState(
        allowed_mint=allowed_mint,
        treasury_token_account=treasury_token,
        fee_bps=fee_bps,
    )
    if (
        config.allowed_mint != attempt.mint
        or config.treasury_token_account != addresses.treasury_token
        or config.fee_bps > 1_000
    ):
        raise _EvidenceConflict("marketplace configuration differs from settlement")

    campaign_reader = _anchor_account_reader(accounts[1], addresses.program, "Campaign")
    campaign_reader.pubkey("campaign sponsor")
    campaign_mint = campaign_reader.pubkey("campaign mint")
    campaign_vault = campaign_reader.pubkey("campaign vault")
    budget = campaign_reader.u64("campaign budget")
    remaining = campaign_reader.u64("campaign remaining budget")
    maximum_bounty = campaign_reader.u64("campaign maximum bounty")
    campaign_reader.i64("campaign expiration")
    campaign_reader.u8("campaign status")
    campaign_reader.u8("campaign bump")
    decoded_campaign_id = campaign_reader.string("campaign ID")
    campaign_reader.finish("Campaign", allow_zero_padding=True)
    if (
        campaign_mint != attempt.mint
        or campaign_vault != addresses.vault
        or remaining > budget
        or maximum_bounty > budget
    ):
        raise _EvidenceConflict("campaign account differs from settlement")

    claim_reader = _anchor_account_reader(accounts[2], addresses.program, "RewardClaim")
    contributor = claim_reader.pubkey("claim contributor")
    amount = claim_reader.u64("claim amount")
    claim_reader.i64("claim settlement time")
    claim_reader.u8("claim bump")
    quote_id = claim_reader.string("claim quote ID")
    claim_reader.finish("RewardClaim", allow_zero_padding=True)
    if (
        contributor != attempt.recipient
        or quote_id != quote.reward_quote_id
        or amount != quote.amount_atomic
    ):
        raise _EvidenceConflict("reward claim differs from settlement")
    if decoded_campaign_id != campaign_id:
        raise _EvidenceConflict("campaign account differs from settlement")
    return config


def _verify_transaction(
    *,
    evidence: _TransactionEvidence,
    attempt: SettlementAttempt,
    quote: RewardQuoteV1,
    campaign_id: str,
    config: _MarketplaceConfigState,
) -> None:
    addresses = _required_addresses(attempt)
    if not evidence.account_keys:
        raise _EvidenceConflict("transaction account list is empty")
    instruction_accounts, instruction_data = _locate_marketplace_instruction(
        evidence=evidence,
        program_address=addresses.program,
    )
    admission = attempt.device_admission
    if (
        len(instruction_accounts) != (12 if admission is not None else 11)
        or instruction_accounts[8] not in evidence.signer_keys
    ):
        raise _EvidenceConflict(
            "marketplace transaction did not sign for the settlement authority"
        )
    # The successful instruction validated its authority at execution. A later
    # pause or rotation does not change that finalized transaction.
    expected_accounts: tuple[str, ...] = (
        addresses.config,
        addresses.campaign,
        addresses.vault,
        attempt.mint,
        attempt.recipient,
        addresses.contributor_token,
        addresses.treasury_token,
        addresses.claim,
        instruction_accounts[8],
        TOKEN_PROGRAM_ADDRESS,
        SYSTEM_PROGRAM_ADDRESS,
    )
    if admission is not None:
        expected_accounts += (admission.device,)
    if instruction_accounts != expected_accounts:
        raise _EvidenceConflict(
            "marketplace instruction accounts differ from settlement"
        )
    reader = _BorshReader(instruction_data)
    discriminator = reader.bytes(8, "settle_reward discriminator")
    instruction_name = (
        "settle_device_reward" if admission is not None else "settle_reward"
    )
    if discriminator != _anchor_discriminator("global", instruction_name):
        raise _EvidenceConflict("marketplace instruction discriminator is invalid")
    quote_id = reader.string("settle_reward quote ID")
    amount = reader.u64("settle_reward amount")
    expires = reader.i64("settle_reward expiration")
    if admission is not None and (
        expires != admission.expires_at_unix
        or evidence.slot < admission.observed_slot
        or reader.u32("device epoch") != admission.epoch
        or reader.bytes(32, "device configuration").hex() != admission.configuration
        or reader.pubkey("device signing key") != admission.device_key
        or reader.bytes(32, "admission digest") != admission.digest()
    ):
        raise _EvidenceConflict("marketplace execution differs from device admission")
    reader.finish("settle_reward instruction")
    if quote_id != quote.reward_quote_id or amount != quote.amount_atomic:
        raise _EvidenceConflict("marketplace instruction reward differs from quote")

    fee = _calculate_fee(quote.amount_atomic, config.fee_bps)
    payout = quote.amount_atomic - fee
    vault_delta = _token_delta(
        evidence=evidence,
        account_keys=evidence.account_keys,
        address=addresses.vault,
        mint=attempt.mint,
        expected_owner=addresses.campaign,
    )
    contributor_delta = _token_delta(
        evidence=evidence,
        account_keys=evidence.account_keys,
        address=addresses.contributor_token,
        mint=attempt.mint,
        expected_owner=attempt.recipient,
    )
    treasury_delta = _token_delta(
        evidence=evidence,
        account_keys=evidence.account_keys,
        address=addresses.treasury_token,
        mint=attempt.mint,
        expected_owner=None,
    )
    if (
        vault_delta != -quote.amount_atomic
        or contributor_delta != payout
        or treasury_delta != fee
    ):
        raise _EvidenceConflict("token balance deltas differ from reward accounting")
    if not campaign_id:
        raise _EvidenceConflict("reward has no campaign lineage")


def _locate_marketplace_instruction(
    *, evidence: _TransactionEvidence, program_address: str
) -> tuple[tuple[str, ...], bytes]:
    matches: list[Mapping[str, object]] = []
    for instruction in evidence.instructions:
        program_index = _non_negative_int(
            instruction.get("programIdIndex"), "program ID index"
        )
        if evidence.account_keys[program_index] == program_address:
            matches.append(instruction)
    if len(matches) != 1:
        raise _EvidenceConflict(
            "transaction must contain exactly one marketplace instruction"
        )
    account_indexes = _sequence(
        matches[0].get("accounts"), "marketplace instruction accounts"
    )
    resolved: list[str] = []
    for raw_index in account_indexes:
        index = _non_negative_int(raw_index, "instruction account index")
        if index >= len(evidence.account_keys):
            raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
        resolved.append(evidence.account_keys[index])
    encoded_data = _string(matches[0].get("data"), "marketplace instruction data")
    return tuple(resolved), _base58_decode(encoded_data)


def _token_delta(
    *,
    evidence: _TransactionEvidence,
    account_keys: tuple[str, ...],
    address: str,
    mint: str,
    expected_owner: str | None,
) -> int:
    try:
        account_index = account_keys.index(address)
    except ValueError as error:
        raise _EvidenceConflict("token account is absent from transaction") from error
    before = _token_amount(
        evidence.pre_token_balances,
        account_index=account_index,
        mint=mint,
        expected_owner=expected_owner,
    )
    after = _token_amount(
        evidence.post_token_balances,
        account_index=account_index,
        mint=mint,
        expected_owner=expected_owner,
    )
    return after - before


def _token_amount(
    balances: tuple[Mapping[str, object], ...],
    *,
    account_index: int,
    mint: str,
    expected_owner: str | None,
) -> int:
    matching = [
        balance for balance in balances if balance.get("accountIndex") == account_index
    ]
    if len(matching) != 1:
        raise _EvidenceConflict("transaction token balance is missing or duplicated")
    balance = matching[0]
    if balance.get("mint") != mint:
        raise _EvidenceConflict("transaction token balance mint is invalid")
    program_id = balance.get("programId")
    if program_id is not None and program_id != TOKEN_PROGRAM_ADDRESS:
        raise _EvidenceConflict("transaction token balance program is invalid")
    owner = balance.get("owner")
    if expected_owner is not None and owner is not None and owner != expected_owner:
        raise _EvidenceConflict("transaction token account authority is invalid")
    token_amount = _mapping(balance.get("uiTokenAmount"), "token amount")
    amount = token_amount.get("amount")
    decimals = token_amount.get("decimals")
    if not isinstance(amount, str) or not amount.isdigit() or decimals != 6:
        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
    return int(amount)


def _calculate_fee(amount_atomic: int, fee_bps: int) -> int:
    return (amount_atomic // _BASIS_POINT_SCALE) * fee_bps + (
        (amount_atomic % _BASIS_POINT_SCALE) * fee_bps
    ) // _BASIS_POINT_SCALE


def _anchor_account_reader(
    raw_account: object, expected_owner: str, account_name: str
) -> _BorshReader:
    account = _mapping(raw_account, f"{account_name} account")
    if account.get("owner") != expected_owner or account.get("executable") is not False:
        raise _EvidenceConflict(f"{account_name} account owner is invalid")
    data = _sequence(account.get("data"), f"{account_name} account data")
    if len(data) != 2 or data[1] != "base64" or not isinstance(data[0], str):
        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE")
    try:
        payload = base64.b64decode(data[0], validate=True)
    except (ValueError, binascii.Error) as error:
        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE") from error
    reader = _BorshReader(payload)
    discriminator = reader.bytes(8, f"{account_name} discriminator")
    if discriminator != _anchor_discriminator("account", account_name):
        raise _EvidenceConflict(f"{account_name} discriminator is invalid")
    return reader


class _BorshReader:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self._offset = 0

    def bytes(self, length: int, name: str) -> bytes:
        end = self._offset + length
        if length < 0 or end > len(self._payload):
            raise _RpcEvidenceUnavailable(f"RPC_INVALID_RESPONSE:{name}")
        value = self._payload[self._offset : end]
        self._offset = end
        return value

    def u8(self, name: str) -> int:
        return int.from_bytes(self.bytes(1, name), "little")

    def u16(self, name: str) -> int:
        return int.from_bytes(self.bytes(2, name), "little")

    def u32(self, name: str) -> int:
        return int.from_bytes(self.bytes(4, name), "little")

    def u64(self, name: str) -> int:
        return int.from_bytes(self.bytes(8, name), "little")

    def i64(self, name: str) -> int:
        return int.from_bytes(self.bytes(8, name), "little", signed=True)

    def boolean(self, name: str) -> bool:
        value = self.u8(name)
        if value not in (0, 1):
            raise _EvidenceConflict(f"{name} is not a Borsh boolean")
        return value == 1

    def pubkey(self, name: str) -> str:
        return _base58_encode(self.bytes(32, name))

    def string(self, name: str) -> str:
        length = self.u32(f"{name} length")
        if length > 32:
            raise _EvidenceConflict(f"{name} exceeds the on-chain identifier limit")
        try:
            return self.bytes(length, name).decode("utf-8")
        except UnicodeDecodeError as error:
            raise _EvidenceConflict(f"{name} is not valid UTF-8") from error

    def finish(self, name: str, *, allow_zero_padding: bool = False) -> None:
        trailing = self._payload[self._offset :]
        if not trailing:
            return
        if allow_zero_padding and not trailing.strip(b"\x00"):
            self._offset = len(self._payload)
            return
        raise _EvidenceConflict(f"{name} has invalid trailing data")


def _anchor_discriminator(namespace: str, name: str) -> bytes:
    return hashlib.sha256(f"{namespace}:{name}".encode()).digest()[:8]


def _base58_encode(payload: bytes) -> str:
    zeroes = len(payload) - len(payload.lstrip(b"\x00"))
    value = int.from_bytes(payload, "big")
    encoded = ""
    while value:
        value, remainder = divmod(value, 58)
        encoded = _BASE58_ALPHABET[remainder] + encoded
    return "1" * zeroes + encoded


def _base58_decode(value: str) -> bytes:
    decoded = 0
    try:
        for character in value:
            decoded = decoded * 58 + _BASE58_ALPHABET.index(character)
    except ValueError as error:
        raise _RpcEvidenceUnavailable("RPC_INVALID_RESPONSE") from error
    zeroes = len(value) - len(value.lstrip("1"))
    payload = decoded.to_bytes((decoded.bit_length() + 7) // 8, "big")
    return b"\x00" * zeroes + payload


def _mapping(value: object, name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or not all(isinstance(key, str) for key in value):
        raise _RpcEvidenceUnavailable(f"RPC_INVALID_RESPONSE:{name}")
    return value


def _sequence(value: object, name: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise _RpcEvidenceUnavailable(f"RPC_INVALID_RESPONSE:{name}")
    return value


def _string(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise _RpcEvidenceUnavailable(f"RPC_INVALID_RESPONSE:{name}")
    return value


def _non_negative_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _RpcEvidenceUnavailable(f"RPC_INVALID_RESPONSE:{name}")
    return value


class _RpcUnavailable(RuntimeError):
    pass


class _RpcEvidenceUnavailable(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code.split(":", 1)[0]


class _EvidenceConflict(RuntimeError):
    pass
