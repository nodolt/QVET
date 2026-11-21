"""Verify archived capture signatures and marginal reward arithmetic offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from solders.pubkey import Pubkey
from solders.signature import Signature

from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.collection.health import HEALTH_POLICY
from qvet_autonomy.contracts._base import JsonValue, canonical_json, deterministic_id
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.rewards.capture_value import (
    BPS,
    MIN_GAIN_BPS,
    POLICY,
    CellValue,
    price_atomic,
)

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


def verify(
    directory: Path, *, public_key: str | None, dataset: Path | None
) -> dict[str, JsonValue]:
    proof = _load(directory / "signed-capture-evidence.json")
    if proof.get("schema") != "qvet.signed_capture_evidence/1":
        raise ValueError("unsupported capture evidence schema")
    signed = SignedCapture.model_validate(proof["signed_capture"])
    key = proof["device_public_key"]
    if not isinstance(key, str) or (public_key is not None and key != public_key):
        raise ValueError("capture key does not match the expected enrollment")
    signed.verify(key)
    quote = RewardQuoteV1.from_dict(_object(proof["quote"]))
    value = _object(proof["value"])
    target_count = _integer(value["target_cell_count"])
    bounty = _integer(value["max_bounty_atomic"])
    evidence = value["cells"]
    if not isinstance(evidence, list):
        raise TypeError("invalid signed capture reward cells")
    cells: list[CellValue] = []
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
        if (
            observed != int(signed.manifest.observation_from_ns)
            or max(cell.quality_bps, cell.previous_quality_bps) > BPS
            or cell.gain_bps < MIN_GAIN_BPS
            or row != cell.to_evidence()
        ):
            raise ValueError("capture cell does not reproduce its marginal value")
        cells.append(cell)
    if not 0 < len(cells) <= target_count or len(
        {cell.h3_cell for cell in cells}
    ) != len(cells):
        raise ValueError("invalid rewarded cell count")
    digest = value["dataset_sha256"]
    if (
        not isinstance(digest, str)
        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        or value["policy"] != POLICY
        or quote.pricing_version != POLICY
        or value["capture_source"] != proof["source"]
        or value["mission_id"] != quote.mission_id
        or value["session_id"] != signed.manifest.session_id
        or quote.session_id != signed.manifest.session_id
        or quote.chunk_ids != tuple(item.chunk_id for item in signed.manifest.chunks)
        or value["created_at_ns"] != str(quote.created_at_ns)
        or value["expires_at_ns"] != str(quote.expires_at_ns)
        or value["capture_manifest_sha256"] != signed.sha256
        or value["amount_atomic"] != quote.amount_atomic
        or quote.amount_atomic != price_atomic(bounty, target_count, tuple(cells))
        or quote.reward_quote_id
        != deterministic_id("qvet.capture_reward_quote/1", value)
    ):
        raise ValueError("capture, dataset commitment, and quote do not agree")
    if dataset is not None:
        document = normalize_json_value(json.loads(_read(dataset, 32 * 1024 * 1024)))
        if hashlib.sha256(canonical_json(document).encode()).hexdigest() != digest:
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
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_dir", type=Path)
    parser.add_argument("--device-key")
    parser.add_argument(
        "--dataset",
        type=Path,
        help="Approved dataset data object; omit to check its commitment only",
    )
    args = parser.parse_args()
    try:
        result = verify(
            args.evidence_dir, public_key=args.device_key, dataset=args.dataset
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
