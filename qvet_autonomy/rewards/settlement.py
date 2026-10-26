"""Deterministic autonomy reward settlement receipts."""

from __future__ import annotations

import hashlib
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from qvet_autonomy.contracts._base import deterministic_id
from qvet_autonomy.contracts._validation import require_identifier, require_non_negative
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.contracts.settlement_receipt import SettlementReceiptV1
from qvet_autonomy.replay.channel_registry import load_schema_document

MOCK_USDC_MINT = "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU"
SETTLEMENT_SCHEMA_FILENAME = "qvet.settlement_receipt.v1.json"
_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def create_mock_settlement_receipt(
    *,
    quote: RewardQuoteV1,
    campaign_id: str,
    keypair_path: str,
    rpc_url: str,
    settled_at_ns: int | None = None,
) -> SettlementReceiptV1:
    require_identifier(campaign_id, "campaign_id")
    if not keypair_path.strip():
        raise ValueError("keypair path must not be empty")
    if not rpc_url.startswith("mock://"):
        raise ValueError("mock settlement requires a mock:// RPC URL")
    settlement_time_ns = (
        quote.created_at_ns if settled_at_ns is None else settled_at_ns
    )
    require_non_negative(settlement_time_ns, "settled_at_ns")
    if settlement_time_ns > quote.expires_at_ns:
        raise ValueError("reward quote has expired")
    identity = (
        f"qvet-marketplace:{campaign_id}:{quote.reward_quote_id}:{quote.amount_atomic}:"
        f"{quote.expires_at_ns}:{keypair_path}:{rpc_url}"
    ).encode("utf-8")
    digest = hashlib.sha256(identity).digest()
    signature = _base58_encode(hashlib.sha512(identity).digest())
    recipient = _base58_encode(hashlib.sha256(keypair_path.encode("utf-8")).digest())
    slot = 100_000 + int.from_bytes(digest[:4], "big") % 900_000
    settlement_id = deterministic_id(
        "qvet.settlement_receipt/1",
        {
            "campaign_id": campaign_id,
            "network": rpc_url,
            "reward_quote_id": quote.reward_quote_id,
        },
    )
    receipt = SettlementReceiptV1(
        settlement_id=settlement_id,
        contribution_id=quote.contribution_id,
        campaign_id=campaign_id,
        mission_id=quote.mission_id,
        recipient=recipient,
        mint=MOCK_USDC_MINT,
        amount_atomic=quote.amount_atomic,
        network=rpc_url,
        transaction_signature=signature,
        confirmation_status="CONFIRMED",
        submitted_at_ns=settlement_time_ns,
        confirmed_at_ns=settlement_time_ns,
        idempotency_key=quote.reward_quote_id,
        slot=slot,
    )
    _validate_receipt(receipt)
    return receipt


def write_settlement_receipt(
    receipt: SettlementReceiptV1, output_path: str | Path
) -> Path:
    _validate_receipt(receipt)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(receipt.to_json() + "\n", encoding="utf-8")
    return output


def _validate_receipt(receipt: SettlementReceiptV1) -> None:
    schema = load_schema_document(SETTLEMENT_SCHEMA_FILENAME)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(receipt.to_dict()),
        key=_validation_error_path,
    )
    if errors:
        location = ".".join(str(part) for part in errors[0].path)
        raise ValueError(
            "SettlementReceiptV1 schema validation failed at "
            f"{location or '<root>'}: {errors[0].message}"
        )


def _validation_error_path(error: ValidationError) -> tuple[str, ...]:
    return tuple(str(part) for part in error.path)


def _base58_encode(payload: bytes) -> str:
    zeroes = len(payload) - len(payload.lstrip(b"\x00"))
    value = int.from_bytes(payload, "big")
    encoded = ""
    while value > 0:
        value, remainder = divmod(value, 58)
        encoded = _BASE58_ALPHABET[remainder] + encoded
    return "1" * zeroes + encoded
