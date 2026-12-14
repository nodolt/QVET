"""Verify archived capture signatures and marginal reward arithmetic offline."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.transaction import VersionedTransaction

from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.api.device_registry import PROGRAM_ID, device_pda
from qvet_autonomy.collection.health import HEALTH_POLICY
from qvet_autonomy.contracts._base import JsonValue, canonical_json, deterministic_id
from qvet_autonomy.contracts._validation import require_positive_atomic
from qvet_autonomy.contracts.device_admission import DeviceAdmission
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.rewards.capture_value import (
    BPS,
    MIN_GAIN_BPS,
    POLICY,
    CellValue,
    price_atomic,
)
from scripts.corridor_consumer import PinnedRelease, compare_releases

_MAX_EVIDENCE_BYTES = 256 * 1024
_MARKETPLACE = Pubkey.from_string("E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR")


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("evidence file exceeds its size limit")
    return data


def _object(value: JsonValue) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError("expected an evidence object")
    return value


def _load(path: Path) -> dict[str, JsonValue]:
    return _object(normalize_json_value(json.loads(_read(path, _MAX_EVIDENCE_BYTES))))


def _integer(value: JsonValue) -> int:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        return int(value)
    raise ValueError("expected a nonnegative evidence integer")


def _verify_device_intent(
    local: dict[str, JsonValue],
    signed: SignedCapture,
    quote: RewardQuoteV1,
    dataset_sha: str,
) -> None:
    intent = DeviceAdmission.model_validate(local["admission"])
    manifest = signed.manifest
    device_id = manifest.device_id
    if not re.fullmatch(r"sr-[a-f0-9]{64}", device_id):
        raise ValueError("capture has no registered opaque device identity")
    pda, _ = device_pda(bytes.fromhex(device_id[3:]))
    if (
        intent.registry_program != str(PROGRAM_ID)
        or intent.marketplace_program != str(_MARKETPLACE)
        or intent.device != str(pda)
        or intent.tenant != manifest.tenant_id
        or intent.epoch != manifest.key_epoch
        or f"sha256:{intent.configuration}" != manifest.sensor_config_hash
        or intent.manifest_sha256 != signed.sha256
        or intent.dataset_sha256 != dataset_sha
        or intent.quote_id != quote.reward_quote_id
        or intent.mission_id != quote.mission_id
        or intent.campaign_id != local["campaign_id"]
        or intent.campaign != local["campaign_address"]
        or intent.claim != local["claim_address"]
        or intent.recipient != local["recipient"]
        or intent.amount_atomic != quote.amount_atomic
        or intent.expires_at_unix != quote.expires_at_ns // 10**9
        or intent.digest().hex() != local["admission_sha256"]
    ):
        raise ValueError("device admission does not match capture and quote")
    wire = local["signed_transaction_base64"]
    if not isinstance(wire, str) or len(wire) > 1644:
        raise ValueError("invalid archived Solana transaction")
    transaction = VersionedTransaction.from_bytes(base64.b64decode(wire, validate=True))
    transaction.verify_and_hash_message()
    message = transaction.message
    if (
        not isinstance(message, MessageV0)
        or message.address_table_lookups
        or str(transaction.signatures[0]) != local["transaction_signature"]
        or len(message.instructions) != 1
    ):
        raise ValueError("ambiguous archived settlement transaction")
    ix = message.instructions[0]
    keys = message.account_keys
    accounts = [str(keys[i]) for i in ix.accounts]
    quote_id = intent.quote_id.encode()
    expected = (
        hashlib.sha256(b"global:settle_device_reward").digest()[:8]
        + struct.pack("<I", len(quote_id))
        + quote_id
        + struct.pack(
            "<QqI", intent.amount_atomic, intent.expires_at_unix, intent.epoch
        )
        + bytes.fromhex(intent.configuration)
        + bytes(Pubkey.from_string(intent.device_key))
        + intent.digest()
    )
    if (
        keys[ix.program_id_index] != _MARKETPLACE
        or ix.data != expected
        or len(accounts) != 12
        or accounts[1] != intent.campaign
        or accounts[3] != intent.mint
        or accounts[4] != intent.recipient
        or accounts[7] != intent.claim
        or accounts[11] != intent.device
        or ix.accounts[8] >= message.header.num_required_signatures
    ):
        raise ValueError("signed settlement transaction does not bind device admission")


@dataclass(frozen=True, slots=True)
class _CheckedReward:
    quote: RewardQuoteV1
    dataset_sha256: str
    cells: dict[str, CellValue]
    bounty: int
    target_count: int
    tenant: str


def _verify_reward(
    proof: dict[str, JsonValue],
    signed: SignedCapture,
    source: JsonValue,
    prior: _CheckedReward | None = None,
) -> _CheckedReward:
    """Reproduce each quote and link revisit credits to the first paid cells."""
    raw_quote = _object(proof["quote"])
    quote = RewardQuoteV1.from_dict(raw_quote)
    value = _object(proof["value"])
    target_count = _integer(value["target_cell_count"])
    bounty = require_positive_atomic(value["max_bounty_atomic"], "max_bounty_atomic")
    if prior is not None and (
        prior.tenant != signed.manifest.tenant_id
        or prior.quote.mission_id != quote.mission_id
        or prior.quote.session_id == quote.session_id
        or prior.bounty != bounty
        or prior.target_count != target_count
        or prior.quote.created_at_ns > quote.created_at_ns
    ):
        raise ValueError("refresh does not match the prior mission or acquisition")
    evidence = value["cells"]
    if not isinstance(evidence, list):
        raise TypeError("invalid signed capture reward cells")
    cells: dict[str, CellValue] = {}
    for record in evidence:
        row = _object(record)
        observed = _integer(row["observed_at_ns"])
        previous_time = row["previous_at_ns"]
        cell = CellValue(
            str(row["h3_cell"]),
            observed,
            _integer(row["quality_bps"]),
            None if previous_time is None else _integer(previous_time),
            _integer(row["previous_quality_bps"]),
        )
        if prior is not None:
            baseline = prior.cells.get(cell.h3_cell)
            if (
                baseline is None
                or cell.previous_at_ns != baseline.observed_at_ns
                or cell.previous_quality_bps != baseline.quality_bps
            ):
                raise ValueError("refresh cell does not match prior paid coverage")
        if (
            observed != int(signed.manifest.observation_from_ns)
            or not cell.h3_cell.strip()
            or cell.h3_cell in cells
            or (previous_time is None and cell.previous_quality_bps != 0)
            or max(cell.quality_bps, cell.previous_quality_bps) > BPS
            or cell.gain_bps < MIN_GAIN_BPS
            or row != cell.to_evidence()
        ):
            raise ValueError("capture cell does not reproduce its marginal value")
        cells[cell.h3_cell] = cell
    if not 0 < len(cells) <= target_count:
        raise ValueError("invalid rewarded cell count")
    chunks = tuple(item.chunk_id for item in signed.manifest.chunks)
    contribution = deterministic_id(
        "qvet.contribution/1",
        {"session_id": signed.manifest.session_id, "chunk_ids": list(chunks)},
    )
    digest = value["dataset_sha256"]
    if (
        not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        or value["policy"] != POLICY
        or quote.pricing_version != POLICY
        or value["capture_source"] != source
        or value["mission_id"] != quote.mission_id
        or value["session_id"] != signed.manifest.session_id
        or quote.session_id != signed.manifest.session_id
        or quote.chunk_ids != chunks
        or quote.contribution_id != contribution
        or quote.coverage_score != len(cells) / target_count
        or quote.quality_score
        != sum(c.quality_bps for c in cells.values()) / (BPS * len(cells))
        or quote.freshness_multiplier != 1.0
        or canonical_json(raw_quote) != quote.to_json()
        or value["created_at_ns"] != str(quote.created_at_ns)
        or value["expires_at_ns"] != str(quote.expires_at_ns)
        or value["capture_manifest_sha256"] != signed.sha256
        or require_positive_atomic(value["amount_atomic"], "amount_atomic")
        != quote.amount_atomic
        or quote.amount_atomic
        != price_atomic(bounty, target_count, tuple(cells.values()))
        or quote.reward_quote_id
        != deterministic_id("qvet.capture_reward_quote/1", value)
    ):
        raise ValueError("capture, dataset commitment, and quote do not agree")
    return _CheckedReward(
        quote, digest, cells, bounty, target_count, signed.manifest.tenant_id
    )


def verify(
    directory: Path,
    *,
    public_key: str | None,
    dataset: Path | None,
    refresh_dataset: Path | None = None,
) -> dict[str, JsonValue]:
    proof = _load(directory / "signed-capture-evidence.json")
    if proof.get("schema") != "qvet.signed_capture_evidence/1":
        raise ValueError("unsupported capture evidence schema")
    signed = SignedCapture.model_validate(proof["signed_capture"])
    key = proof["device_public_key"]
    if not isinstance(key, str) or (public_key is not None and key != public_key):
        raise ValueError("capture key does not match the expected enrollment")
    signed.verify(key)
    reward = _verify_reward(proof, signed, proof["source"])
    quote, digest = reward.quote, reward.dataset_sha256
    value = _object(proof["value"])
    if (
        dataset is not None
        and hashlib.sha256(_read(dataset, 32 * 1024 * 1024)).hexdigest() != digest
    ):
        raise ValueError("capture dataset digest does not match the evidence")

    settlement = directory / "local-validator-evidence.json"
    result: dict[str, JsonValue] = {
        "reward_quote_id": quote.reward_quote_id,
        "amount_atomic": quote.amount_atomic,
        "dataset_sha256": digest,
        "capture_manifest_sha256": signed.sha256,
        "device_key": "matched_expected"
        if public_key is not None
        else "supplied_by_archive",
        "dataset": "bytes_verified" if dataset is not None else "commitment_only",
        "settlement": "not_supplied",
    }
    if "fixture_coverage_sha256" in value:
        exact = _read(directory / "fixture-coverage-proof.json", 64 * 1024)
        envelope = _object(normalize_json_value(json.loads(exact)))
        scoped = envelope.get("schema_id") == "qvet.fixture_coverage/2"
        coverage = _object(envelope["report"]) if scoped else envelope
        if scoped and (
            envelope.get("campaign_id") != value["campaign_id"]
            or envelope.get("mission_id") != quote.mission_id
            or envelope.get("capture_manifest_sha256") != signed.sha256
            or envelope.get("dataset_sha256") != digest
        ):
            raise ValueError(
                "blind fixture evidence belongs to another funded mission or capture"
            )
        if (
            proof["source"] != "fixture"
            or hashlib.sha256(exact).hexdigest() != value["fixture_coverage_sha256"]
            or coverage.get("schema_id") != "qvet.ray_change/1"
            or coverage.get("source") != "fixture"
            or coverage.get("decision") != "removal_supported"
            or coverage.get("policy") != "qvet.guarded_ray_votes/1"
            or coverage.get("reward_authorized") is not False
            or not isinstance(coverage.get("cell"), str)
            or str(coverage["cell"]) not in reward.cells
        ):
            raise ValueError(
                "blind fixture evidence does not match the signed-capture quote"
            )
        result["fixture_coverage"] = (
            "bound_to_mission_and_capture" if scoped else "bound_to_quote"
        )
    if "device_health" in proof:
        health = _object(proof["device_health"])
        if (
            health["policy"] != HEALTH_POLICY
            or health["session_id"] != signed.manifest.session_id
            or health["device_id"] != signed.manifest.device_id
            or health["capture_manifest_sha256"] != signed.sha256
            or health["source"] != proof["source"]
            or health["freshness"] != "STALE"
            or health["advice"] != "HOLD"
        ):
            raise ValueError(
                "archived health advisory does not match the signed capture"
            )
        result["device_health"] = "archived_advisory_linked"
    if settlement.is_file():
        local = _load(settlement)
        campaign = Pubkey.from_string(str(local["campaign_address"]))
        claim, _ = Pubkey.find_program_address(
            [b"claim", bytes(campaign), quote.reward_quote_id.encode()], _MARKETPLACE
        )
        Signature.from_string(str(local["transaction_signature"]))
        fee_bps = _integer(local["treasury_fee_bps"])
        fee = quote.amount_atomic * fee_bps // BPS
        if (
            local["execution_mode"] != "local-validator"
            or local["reconciliation_status"] != "FINALIZED"
            or local["program"] != str(_MARKETPLACE)
            or local["claim_address"] != str(claim)
            or local["campaign_id"] != value["campaign_id"]
            or local["recipient"] != value["recipient"]
            or local["capture_session_id"] != quote.session_id
            or local.get("contributor_tenant", reward.tenant) != reward.tenant
            or local["reward_quote_id"] != quote.reward_quote_id
            or local["capture_manifest_sha256"] != signed.sha256
            or local["dataset_sha256"] != digest
            or not 0 <= fee_bps <= 1000
            or _integer(local["treasury_fee_atomic"]) != fee
            or _integer(local["contributor_payout_atomic"]) != quote.amount_atomic - fee
            or _integer(local["campaign_budget_atomic"]) - quote.amount_atomic
            != _integer(local["remaining_budget_atomic"])
        ):
            raise ValueError(
                "archived local settlement disagrees with the verified capture quote"
            )
        result["settlement"] = "archived_local_receipt_linked"
        if "admission" in local:
            _verify_device_intent(local, signed, quote, digest)
            if DeviceAdmission.model_validate(local["admission"]).device_key != key:
                raise ValueError("admitted signing key differs from verified capture")
            result["device_intent"] = "signed_transaction_bound"
        if "corridor_stale_landmark_points" in local:
            release = _load(directory / "corridor-manifest.json")
            lineage = _object(_object(release["capture_provenance"])[quote.session_id])
            artifact = _read(directory / "corridor.geojson", 8 * 1024 * 1024)
            artifact_hash = hashlib.sha256(artifact).hexdigest()
            if (
                release["artifact_sha256"] != artifact_hash
                or local["corridor_artifact_sha256"] != artifact_hash
                or lineage["data_sha256"] != digest
                or lineage["capture_manifest_sha256"] != signed.sha256
            ):
                raise ValueError(
                    "paid corridor does not match the signed source capture"
                )
            result["corridor_artifact_sha256"] = artifact_hash
            if any(name.startswith("corridor_purchase_") for name in local):
                result["corridor_purchase_atomic"] = verify_protected_sale(
                    local, release
                )
            if "refresh_corridor_artifact_sha256" in local:
                if (
                    proof.get("refresh_session_id", local["refresh_session_id"])
                    != local["refresh_session_id"]
                ):
                    raise ValueError("unexpected refresh session")
                result.update(
                    _verify_refresh(
                        directory,
                        local,
                        reward,
                        release,
                        artifact,
                        fee_bps,
                        campaign,
                        refresh_dataset,
                        key,
                    )
                )
    if (
        refresh_dataset is not None
        and result.get("refresh_dataset") != "bytes_verified"
    ):
        raise ValueError("a refresh dataset requires archived refresh evidence")
    return result


def verify_protected_sale(
    receipt: dict[str, JsonValue], manifest: dict[str, JsonValue]
) -> int:
    """Check the separate useful-coverage sale against its single release."""
    price = manifest["price_atomic"]
    Signature.from_string(str(receipt["corridor_purchase_signature"]))
    if (
        "admission" not in receipt
        or type(price) is not int
        or not 0 < price < 2**53
        or price != _integer(receipt["corridor_purchase_atomic"])
        or not _integer(receipt["corridor_purchase_finalized_slot"])
        or receipt["corridor_purchase_signature"] == receipt["transaction_signature"]
        or manifest["policy"] != "local_test"
        or type(manifest["version"]) is not int
        or manifest["version"] != 1
        or manifest["artifact_sha256"] != receipt["corridor_artifact_sha256"]
    ):
        raise ValueError("protected sale disagrees with the archived release")
    return price


def verify_sponsored_sale(
    receipt: dict[str, JsonValue], manifest: dict[str, JsonValue]
) -> int:
    """Cross-check archived checkout arithmetic, without inferring chain finality."""
    price = manifest["price_atomic"]
    buyer = _integer(receipt["sponsored_checkout_buyer_before_atomic"]) - _integer(
        receipt["sponsored_checkout_buyer_after_atomic"]
    )
    merchant = _integer(receipt["sponsored_checkout_merchant_after_atomic"]) - _integer(
        receipt["sponsored_checkout_merchant_before_atomic"]
    )
    fee = _integer(receipt["sponsored_checkout_sponsor_before_lamports"]) - _integer(
        receipt["sponsored_checkout_sponsor_after_lamports"]
    )
    if (
        type(price) is not int
        or not 0 < price < 2**53
        or buyer != price
        or merchant != price
        or fee <= 0
        or fee != _integer(receipt["refresh_corridor_sponsor_fee_lamports"])
        or receipt["sponsored_checkout_recovery_signature"]
        != receipt["refresh_corridor_sale_signature"]
        or manifest["policy"] != "local_test"
        or manifest["artifact_sha256"] != receipt["refresh_corridor_artifact_sha256"]
    ):
        raise ValueError("sponsored retry, price or balance deltas disagree")
    return price


def _verify_refresh(
    directory: Path,
    receipt: dict[str, JsonValue],
    prior_reward: _CheckedReward,
    prior_manifest: dict[str, JsonValue],
    prior_artifact: bytes,
    fee_bps: int,
    campaign: Pubkey,
    dataset: Path | None,
    device_key: str,
) -> dict[str, JsonValue]:
    review = _load(directory / "capture-refresh-value.json")
    signed = SignedCapture.model_validate(review["signed_capture"])
    signed.verify(device_key)
    reward = _verify_reward(review, signed, "fixture", prior_reward)
    quote = reward.quote
    value = _object(review["value"])
    manifest = _load(directory / "corridor-refresh-manifest.json")
    artifact = _read(directory / "corridor-refresh.geojson", 8 * 1024 * 1024)
    digest = hashlib.sha256(artifact).hexdigest()
    lineage = _object(_object(manifest["capture_provenance"])[quote.session_id])
    claim, _ = Pubkey.find_program_address(
        [b"claim", bytes(campaign), quote.reward_quote_id.encode()], _MARKETPLACE
    )
    fee = quote.amount_atomic * fee_bps // BPS
    signatures = {
        Signature.from_string(str(receipt[name]))
        for name in (
            "transaction_signature",
            "corridor_sale_signature",
            "refresh_transaction_signature",
            "refresh_corridor_sale_signature",
        )
    }
    if len(signatures) != 4 or Signature.default() in signatures:
        raise ValueError("each payout and purchase needs a distinct transaction")
    if any(name.startswith("sponsored_checkout_") for name in receipt):
        verify_sponsored_sale(receipt, manifest)
    if (
        quote.session_id != receipt["refresh_session_id"]
        or value["campaign_id"] != receipt["campaign_id"]
        or value["recipient"] != receipt["recipient"]
        or lineage["capture_source"] != "fixture"
        or quote.reward_quote_id != receipt["refresh_quote_id"]
        or lineage["data_sha256"] != reward.dataset_sha256
        or lineage["capture_manifest_sha256"] != signed.sha256
        or manifest["artifact_sha256"] != digest
        or receipt["refresh_corridor_artifact_sha256"] != digest
        or receipt["refresh_claim_address"] != str(claim)
        or _integer(receipt["refresh_amount_atomic"]) != quote.amount_atomic
        or _integer(receipt["refresh_treasury_fee_atomic"]) != fee
        or _integer(receipt["refresh_contributor_payout_atomic"])
        != quote.amount_atomic - fee
        or _integer(receipt["remaining_budget_atomic"]) - quote.amount_atomic
        != _integer(receipt["final_remaining_budget_atomic"])
        or _integer(receipt["refresh_slot"]) <= _integer(receipt["slot"])
    ):
        raise ValueError(
            "refreshed corridor disagrees with the archived claim or value decision"
        )
    if (
        dataset is not None
        and hashlib.sha256(_read(dataset, 32 * 1024 * 1024)).hexdigest()
        != reward.dataset_sha256
    ):
        raise ValueError("refresh dataset digest does not match the evidence")
    settings = _load(directory / "corridor-comparison.json")
    bounds = settings["bounds"]
    if not isinstance(bounds, list) or not all(
        isinstance(item, (int, float)) and not isinstance(item, bool) for item in bounds
    ):
        raise ValueError("invalid corridor comparison bounds")
    comparison = compare_releases(
        str(prior_manifest["release_id"]),
        PinnedRelease(1, prior_manifest, prior_artifact),
        PinnedRelease(2, manifest, artifact),
        [float(item) for item in bounds if isinstance(item, (int, float))],
        as_of_ns=_integer(settings["as_of_ns"]),
        max_age_ns=_integer(settings["max_age_ns"]),
    )
    if (
        comparison.fresh_delta != settings["fresh_delta"]
        or comparison.fresh_delta <= 0
        or comparison.stale_delta != settings["stale_delta"]
        or comparison.stale_delta >= 0
        or comparison.before.stale
        != _integer(receipt["corridor_stale_landmark_points"])
        or comparison.after.fresh
        != _integer(receipt["refresh_corridor_fresh_landmark_points"])
    ):
        raise ValueError(
            "corridor freshness comparison disagrees with the purchased artifacts"
        )
    return {
        "refresh_amount_atomic": quote.amount_atomic,
        "refresh_cells": len(reward.cells),
        "refresh_dataset": "bytes_verified"
        if dataset is not None
        else "commitment_only",
        "refresh_corridor_artifact_sha256": digest,
        "fresh_landmarks_before": comparison.before.fresh,
        "fresh_landmarks_after": comparison.after.fresh,
        "stale_landmarks_before": comparison.before.stale,
        "stale_landmarks_after": comparison.after.stale,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--device-key")
    parser.add_argument(
        "--dataset",
        type=Path,
        help="Approved exact UTF-8 dataset bytes; omit to check its commitment only",
    )
    parser.add_argument(
        "--refresh-dataset",
        type=Path,
        help="Approved exact UTF-8 refresh dataset bytes",
    )
    args = parser.parse_args()
    try:
        result = verify(
            args.evidence_dir,
            public_key=args.device_key,
            dataset=args.dataset,
            refresh_dataset=args.refresh_dataset,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
