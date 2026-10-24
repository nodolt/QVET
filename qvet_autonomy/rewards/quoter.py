"""Deterministic off-chain contributor reward quoting in atomic USDC units."""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from qvet_autonomy.contracts._base import deterministic_id
from qvet_autonomy.contracts._validation import (
    require_confidence,
    require_identifier,
    require_positive_atomic,
)
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.replay.channel_registry import (
    load_schema_document,
    normalize_json_value,
)

PRICING_VERSION = "reward/1.0.0"
QUOTE_LIFETIME_NS = 3_600_000_000_000
REWARD_SCHEMA_FILENAME = "qvet.reward_quote.v1.json"


def quote_reward(
    *,
    mission: MappingMissionV1,
    session_id: str,
    chunk_ids: tuple[str, ...],
    coverage_score: float,
    quality_score: float,
    freshness_multiplier: float,
    base_bounty_atomic: int,
    created_at_ns: int,
) -> RewardQuoteV1:
    require_identifier(session_id, "session_id")
    if not chunk_ids or len(set(chunk_ids)) != len(chunk_ids):
        raise ValueError("chunk_ids must be non-empty and unique")
    for chunk_id in chunk_ids:
        require_identifier(chunk_id, "chunk_id")
    require_confidence(coverage_score, "coverage_score")
    require_confidence(quality_score, "quality_score")
    if not 0.5 <= freshness_multiplier <= 2.0:
        raise ValueError("freshness_multiplier must be within [0.5, 2.0]")
    base_amount = require_positive_atomic(base_bounty_atomic, "base_bounty_atomic")
    if mission.status != "OPEN":
        raise ValueError("reward quotes require an open mission")
    if not mission.valid_from_ns <= created_at_ns < mission.valid_until_ns:
        raise ValueError("reward quote time must be inside the mission window")
    if quality_score < mission.minimum_quality:
        raise ValueError("contribution does not meet mission minimum quality")
    raw_amount = _atomic_product(
        base_amount,
        coverage_score,
        quality_score,
        freshness_multiplier,
    )
    amount_atomic = min(mission.max_bounty_atomic, max(0, raw_amount))
    if amount_atomic == 0:
        raise ValueError("reward factors must produce a positive atomic amount")
    contribution_id = deterministic_id(
        "qvet.contribution/1",
        {"chunk_ids": list(chunk_ids), "session_id": session_id},
    )
    expires_at_ns = min(
        mission.valid_until_ns, created_at_ns + QUOTE_LIFETIME_NS
    )
    reward_quote_id = deterministic_id(
        "qvet.reward_quote/1",
        {
            "amount_atomic": amount_atomic,
            "contribution_id": contribution_id,
            "coverage_score": coverage_score,
            "created_at_ns": created_at_ns,
            "expires_at_ns": expires_at_ns,
            "freshness_multiplier": freshness_multiplier,
            "mission_id": mission.mission_id,
            "pricing_version": PRICING_VERSION,
            "quality_score": quality_score,
        },
    )
    quote = RewardQuoteV1(
        reward_quote_id=reward_quote_id,
        contribution_id=contribution_id,
        mission_id=mission.mission_id,
        session_id=session_id,
        chunk_ids=chunk_ids,
        currency="USDC",
        coverage_score=coverage_score,
        freshness_multiplier=freshness_multiplier,
        quality_score=quality_score,
        amount_atomic=amount_atomic,
        pricing_version=PRICING_VERSION,
        created_at_ns=created_at_ns,
        expires_at_ns=expires_at_ns,
    )
    _validate_reward_schema(quote)
    return quote


def write_reward_quote(quote: RewardQuoteV1, output_path: str | Path) -> Path:
    _validate_reward_schema(quote)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(quote.to_json() + "\n", encoding="utf-8")
    return output


def load_reward_quote(input_path: str | Path) -> RewardQuoteV1:
    path = Path(input_path)
    if not path.is_file():
        raise ValueError(f"reward quote does not exist: {path}")
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    payload = normalize_json_value(raw)
    if not isinstance(payload, dict):
        raise ValueError("reward quote must contain a JSON object")
    errors = sorted(
        _reward_validator().iter_errors(payload), key=_validation_error_path
    )
    if errors:
        location = ".".join(str(part) for part in errors[0].path)
        raise ValueError(
            f"RewardQuoteV1 schema validation failed at {location or '<root>'}: "
            f"{errors[0].message}"
        )
    return RewardQuoteV1.from_dict(payload)


def _atomic_product(
    base_bounty_atomic: int,
    coverage_score: float,
    quality_score: float,
    freshness_multiplier: float,
) -> int:
    amount = (
        Decimal(base_bounty_atomic)
        * Decimal(str(coverage_score))
        * Decimal(str(quality_score))
        * Decimal(str(freshness_multiplier))
    )
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_EVEN))


def _validate_reward_schema(quote: RewardQuoteV1) -> None:
    errors = sorted(
        _reward_validator().iter_errors(quote.to_dict()),
        key=_validation_error_path,
    )
    if errors:
        location = ".".join(str(part) for part in errors[0].path)
        raise ValueError(
            f"RewardQuoteV1 schema validation failed at {location or '<root>'}: "
            f"{errors[0].message}"
        )


def _reward_validator() -> Draft202012Validator:
    return Draft202012Validator(load_schema_document(REWARD_SCHEMA_FILENAME))


def _validation_error_path(error: ValidationError) -> tuple[str, ...]:
    return tuple(str(part) for part in error.path)
