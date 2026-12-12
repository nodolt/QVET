"""Qualify published capture evidence against a tenant's mapping mission."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

import h3  # type: ignore[import-untyped]

from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.reward_quote import RewardQuoteV1
from qvet_autonomy.localization.geo import enu_to_wgs84
from qvet_autonomy.replay.channel_registry import normalize_json_value
from qvet_autonomy.rewards.capture_value import BPS, CaptureIneligible
from qvet_autonomy.rewards.quoter import quote_reward
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.ray_change import FixtureCoverageProof


def quote_published_capture(
    access: EnterpriseStore,
    workflow: AutonomyWorkflowStore,
    *,
    tenant_id: str,
    mission_id: str,
    session_id: str,
    now_ns: int,
    allow_unsigned_fixture: bool = False,
    fixture_coverage: FixtureCoverageProof | None = None,
) -> RewardQuoteV1:
    mission = workflow.mapping_mission(mission_id)
    owner = workflow.campaign_owner(mission.campaign_id) or access.campaign_owner(
        mission.campaign_id
    )
    if owner is None:
        raise ValueError("mapping mission is not assigned to a sponsor")
    if allow_unsigned_fixture and owner != tenant_id:
        raise ValueError("mapping mission is not assigned to the tenant")
    dataset = access.get_capture_dataset(tenant_id, session_id)
    if dataset is None:
        raise ValueError("capture dataset was not published for the tenant")
    data = normalize_json_value(dataset["data"])
    session = access.capture_session(tenant_id, session_id)
    issued_at = session.processed_at_ns
    if not isinstance(data, dict) or issued_at is None:
        raise RuntimeError("published capture evidence is incomplete")
    if "research_provenance" in data:
        raise CaptureIneligible("RESEARCH_CAPTURE_NOT_ELIGIBLE")
    if data["calibration_id"] == "assumed-aligned":
        raise ValueError("reward eligibility requires a registered calibration")
    start, end = data["observation_from_ns"], data["observation_to_ns"]
    if (
        not isinstance(start, str)
        or not isinstance(end, str)
        or not (
            mission.valid_from_ns
            <= int(start)
            <= int(end)
            <= issued_at
            <= now_ns
            < mission.valid_until_ns
        )
    ):
        raise ValueError(
            "capture observations and quote must fall inside the mission window"
        )
    if any(not h3.is_valid_cell(cell) for cell in mission.target_h3_cells):
        raise ValueError("mission contains an invalid H3 target")
    resolutions = {h3.get_resolution(cell) for cell in mission.target_h3_cells}
    if len(resolutions) != 1:
        raise ValueError("mission targets must use one H3 resolution")
    catalog = frozenset(mission.target_h3_cells)
    coverage = _landmark_coverage(data, catalog, resolutions.pop())
    if not coverage:
        raise ValueError("capture contains no qualifying landmarks in mission cells")
    chunk_ids = data["input_chunk_ids"]
    if not isinstance(chunk_ids, list) or not all(
        isinstance(item, str) for item in chunk_ids
    ):
        raise RuntimeError("published capture evidence contains invalid chunk lineage")
    manifest_digest = data.get("capture_manifest_sha256")
    if isinstance(manifest_digest, str):
        attestation = access.capture_attestation(tenant_id, session_id)
        if attestation is None or attestation[0].sha256 != manifest_digest:
            raise CaptureIneligible("INVALID_DEVICE_EVIDENCE")
        signed, key, source = attestation
        if data.get("capture_source") != source:
            raise CaptureIneligible("INVALID_DEVICE_EVIDENCE")
        signed.verify(key)
        if int(signed.manifest.observation_from_ns) < mission.valid_from_ns:
            raise CaptureIneligible("MISSION_WINDOW_CLOSED")
        if not access.device_evidence_epoch_active(
            tenant_id, signed.manifest.device_id, signed.manifest.key_epoch
        ):
            raise CaptureIneligible("INVALID_DEVICE_EVIDENCE")
        fixture_coverage_sha256 = None
        if fixture_coverage is not None:
            if source != "fixture":
                raise CaptureIneligible("INVALID_DEVICE_EVIDENCE")
            fixture_coverage_sha256 = fixture_coverage.digest_for(
                mission, manifest_digest, str(dataset["data_sha256"]), now_ns
            )
        return workflow.register_verified_capture(
            mission_id=mission_id,
            tenant_id=tenant_id,
            session_id=session_id,
            chunk_ids=tuple(item for item in chunk_ids if isinstance(item, str)),
            dataset_sha256=str(dataset["data_sha256"]),
            manifest_sha256=manifest_digest,
            source=source,
            observed_at_ns=int(start),
            now_ns=now_ns,
            coverage={
                cell: int(Decimal(str(quality)) * BPS)
                for cell, quality in coverage.items()
            },
            fixture_coverage_sha256=fixture_coverage_sha256,
        )
    if fixture_coverage is not None:
        raise CaptureIneligible("VERIFIED_CAPTURE_REQUIRED")
    if not allow_unsigned_fixture:
        raise CaptureIneligible("VERIFIED_CAPTURE_REQUIRED")
    quote = quote_reward(
        mission=mission,
        session_id=session_id,
        chunk_ids=tuple(item for item in chunk_ids if isinstance(item, str)),
        coverage_score=round(len(coverage) / len(catalog), 6),
        quality_score=round(sum(coverage.values()) / len(coverage), 6),
        freshness_multiplier=1.0,
        base_bounty_atomic=mission.max_bounty_atomic,
        created_at_ns=issued_at,
    )
    if now_ns >= quote.expires_at_ns:
        raise ValueError("capture is too old to issue a reward quote")
    return workflow.register_reward_quote(
        quote,
        dataset_sha256=str(dataset["data_sha256"]),
        covered_cells=tuple(sorted(coverage)),
    )


def _landmark_coverage(
    data: dict[str, JsonValue], targets: frozenset[str], resolution: int
) -> dict[str, float]:
    origin = _coordinate(data["origin_wgs84"])
    features = data["features"]
    if not isinstance(features, list):
        raise TypeError("published capture evidence contains invalid landmarks")
    scores: dict[str, list[float]] = defaultdict(list)
    for feature in features:
        if not isinstance(feature, dict):
            raise TypeError("published capture evidence contains an invalid feature")
        points, confidence = feature["geometry_xyz_m"], feature["confidence"]
        if not isinstance(points, list) or not isinstance(confidence, (int, float)):
            raise TypeError(
                "published capture evidence contains invalid feature geometry"
            )
        cells = set()
        for point in points:
            latitude, longitude, _ = enu_to_wgs84(*_coordinate(point), *origin)
            cell = str(h3.latlng_to_cell(latitude, longitude, resolution))
            if cell in targets:
                cells.add(cell)
        for cell in cells:
            scores[cell].append(float(confidence))
    return {cell: sum(values) / len(values) for cell, values in scores.items()}


def _coordinate(value: JsonValue) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise RuntimeError("published capture evidence contains invalid coordinates")
    x, y, z = value
    if (
        not isinstance(x, (float, int))
        or not isinstance(y, (float, int))
        or not isinstance(z, (float, int))
    ):
        raise TypeError("published capture coordinate values must be numeric")
    return float(x), float(y), float(z)
