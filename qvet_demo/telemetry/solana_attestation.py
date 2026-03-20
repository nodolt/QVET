"""Canonical epoch commitments for QVET's Solana attestation boundary."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import TypeAlias

from qvet_demo.state.traffic_state import TrafficState

JsonScalar: TypeAlias = None | bool | int | float | str
JsonValue: TypeAlias = (
    JsonScalar | list["JsonValue"] | tuple["JsonValue", ...] | Mapping[str, "JsonValue"]
)


def _canonical_number(value: float) -> str:
    if isinstance(value, int):
        return str(value)
    if not isfinite(value):
        raise ValueError("canonical JSON does not support non-finite numbers")
    if value == 0.0:
        return "0"
    magnitude = abs(value)
    if magnitude < 1e-6 or magnitude >= 1e21:
        raise ValueError("number is outside the QVET commitment schema range")
    if value.is_integer():
        return str(int(value))
    encoded = repr(value).lower()
    if "e" in encoded:
        coefficient, exponent = encoded.split("e", 1)
        sign = ""
        if exponent.startswith(("+", "-")):
            sign, exponent = exponent[0], exponent[1:]
        exponent = exponent.lstrip("0") or "0"
        return f"{coefficient}e{sign}{exponent}"
    return encoded


def canonical_json(data: JsonValue) -> str:
    """Match lib/solana/commitments.ts for the governed payload schema."""
    if data is None:
        return "null"
    if isinstance(data, bool):
        return "true" if data else "false"
    if isinstance(data, (int, float)):
        return _canonical_number(data)
    if isinstance(data, str):
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if isinstance(data, (list, tuple)):
        return f"[{','.join(canonical_json(item) for item in data)}]"
    if isinstance(data, Mapping):
        if any(not isinstance(key, str) for key in data):
            raise TypeError("canonical JSON object keys must be strings")
        encoded = (
            f"{json.dumps(key, ensure_ascii=False)}:{canonical_json(data[key])}"
            for key in sorted(data)
        )
        return f"{{{','.join(encoded)}}}"
    raise TypeError(f"unsupported canonical JSON value: {type(data).__name__}")


def compute_sha256_bytes(data: str | bytes) -> bytes:
    encoded = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(encoded).digest()


def compute_sha256_hex(data: str | bytes) -> str:
    return compute_sha256_bytes(data).hex()


@dataclass(frozen=True, slots=True)
class AuditResult:
    verified: bool
    mismatches: tuple[str, ...]
    computed_digests: Mapping[str, str]


def audit_commitment_artifact(path: str | Path) -> AuditResult:
    artifact = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(artifact, dict):
        raise TypeError("commitment artifact must be a JSON object")
    pairs = (
        ("statePayload", "stateRoot"),
        ("actionPayload", "actionDigest"),
        ("telemetryPayload", "telemetryDigest"),
    )
    computed: dict[str, str] = {}
    mismatches: list[str] = []
    for payload_key, digest_key in pairs:
        if payload_key not in artifact or digest_key not in artifact:
            raise ValueError(
                f"commitment artifact is missing {payload_key} or {digest_key}"
            )
        payload = artifact[payload_key]
        digest = compute_sha256_hex(canonical_json(payload))
        computed[digest_key] = digest
        if artifact[digest_key] != digest:
            mismatches.append(digest_key)
    return AuditResult(not mismatches, tuple(mismatches), computed)


def build_state_commitment(
    state: TrafficState,
    epoch_index: int,
    selected_phase: int,
    green_seconds: int,
    *,
    timestamp_us: int,
    rule_code: int = 1,
    transition_reason: str = "coordinated max-pressure selection",
    mean_wait_seconds: float = 18.0,
    throughput: int = 45,
    max_queue_imbalance_ratio: float = 1.0,
) -> dict[str, JsonValue]:
    lane_names = tuple(
        str(name)
        for name in state.metadata.get(
            "lane_names",
            tuple(f"lane_{index}" for index in range(len(state.lane_queues))),
        )
    )
    queue_lengths = {
        lane_name: round(queue, 6)
        for lane_name, queue in zip(lane_names, state.lane_queues)
    }
    capacities_raw = state.metadata.get("lane_capacities", {})
    capacities = capacities_raw if isinstance(capacities_raw, Mapping) else {}
    densities = {
        lane_name: round(
            queue / max(float(capacities.get(lane_name, max(queue, 1.0))), 1.0),
            6,
        )
        for lane_name, queue in queue_lengths.items()
    }
    confidence = float(state.metadata.get("confidence_score", 1.0))
    state_payload: dict[str, JsonValue] = {
        "intersectionId": state.intersection_id,
        "timestamp": timestamp_us,
        "approachQueueLengths": queue_lengths,
        "approachDensities": densities,
        "activePhaseIndex": selected_phase,
        "totalVehiclesTracked": state.visible_vehicles,
        "confidenceScore": round(confidence, 6),
    }
    action_payload: dict[str, JsonValue] = {
        "intersectionId": state.intersection_id,
        "epochIndex": epoch_index,
        "selectedPhaseIndex": selected_phase,
        "allocatedGreenSeconds": green_seconds,
        "ruleCode": rule_code,
        "transitionReason": transition_reason,
    }
    telemetry_payload: dict[str, JsonValue] = {
        "intersectionId": state.intersection_id,
        "epochIndex": epoch_index,
        "meanWaitSeconds": round(mean_wait_seconds, 6),
        "totalThroughputVehicles": throughput,
        "maxQueueImbalanceRatio": round(max_queue_imbalance_ratio, 6),
    }
    return {
        "network": "Solana",
        "programId": "QVETdeP1N1111111111111111111111111111111111",
        "intersectionId": state.intersection_id,
        "epochIndex": epoch_index,
        "timestampUs": timestamp_us,
        "stateRoot": compute_sha256_hex(canonical_json(state_payload)),
        "actionDigest": compute_sha256_hex(canonical_json(action_payload)),
        "telemetryDigest": compute_sha256_hex(canonical_json(telemetry_payload)),
        "decisionRuleCode": rule_code,
        "isVerified": False,
        "statePayload": state_payload,
        "actionPayload": action_payload,
        "telemetryPayload": telemetry_payload,
    }


def export_commitment_artifact(
    commitment: Mapping[str, JsonValue],
    output_path: str | Path = "outputs/solana_epoch_commitment.json",
) -> Path:
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(commitment, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    return output
