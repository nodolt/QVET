"""Shadow change decisions and an explicitly isolated fixture admission path."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from qvet_autonomy.api.device_proof import SignedCapture
from qvet_autonomy.api.device_registry import RegistryDevice
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.world.corridor_change import (
    ChangeContract,
    Digest,
    Identifier,
    Nanoseconds,
)
from qvet_autonomy.world.ray_evidence import U8, RayState, classify, decode_batch

Support = Literal[
    "occupied", "observed_crossings", "occluded", "conflicting", "unknown"
]
Decision = Literal[
    "addition_supported",
    "removal_supported",
    "observed_unchanged",
    "insufficient_observation",
]


class RayVote(ChangeContract):
    capture_sha256: Digest
    batch_sha256: Digest
    acquired_ns: Nanoseconds
    support: Support


class RayChangeReport(ChangeContract):
    schema_id: Literal["qvet.ray_change/1"] = "qvet.ray_change/1"
    source: Literal["fixture", "research"]
    release_id: Identifier
    versions: tuple[int, int]
    artifacts: tuple[Digest, Digest]
    cell: Identifier
    as_of_ns: Nanoseconds
    policy: Literal["qvet.guarded_ray_votes/1"] = "qvet.guarded_ray_votes/1"
    decision: Decision
    before: tuple[RayVote, ...]
    after: tuple[RayVote, ...]
    fixture_committed_atomic: int = 0
    reward_authorized: Literal[False] = False


class FixtureCoverageProof(ChangeContract):
    schema_id: Literal["qvet.fixture_coverage/2"] = "qvet.fixture_coverage/2"
    campaign_id: Identifier
    mission_id: Identifier
    capture_manifest_sha256: Digest
    dataset_sha256: Digest
    report: RayChangeReport

    def digest_for(
        self,
        mission: MappingMissionV1,
        manifest_sha256: str,
        dataset_sha256: str,
        now_ns: int,
    ) -> str:
        report = self.report
        if (
            self.campaign_id != mission.campaign_id
            or self.mission_id != mission.mission_id
            or self.capture_manifest_sha256 != manifest_sha256
            or self.dataset_sha256 != dataset_sha256
            or report.source != "fixture"
            or report.decision not in ("addition_supported", "removal_supported")
            or mission.target_h3_cells != (report.cell,)
            or not 0 < report.fixture_committed_atomic <= mission.max_bounty_atomic
            or not mission.valid_from_ns
            <= report.as_of_ns
            <= now_ns
            < mission.valid_until_ns
            or len(report.before) < 2
            or len(report.after) < 2
            or any(
                not mission.valid_from_ns <= visit.acquired_ns <= report.as_of_ns
                for visit in report.after
            )
        ):
            raise ValueError(
                "coverage proof does not match the funded mission and capture"
            )
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Visit:
    vote: RayVote
    device: str
    independence_group: str
    session: str
    signing_key: str
    geometry_sha256: str


def classify_support(states: U8) -> Support:
    """Report ray support at a target, not that an entire voxel is empty."""
    hits = int(np.count_nonzero(states == RayState.LIDAR_HIT))
    crossings = int(np.count_nonzero(states == RayState.LIDAR_CROSSING))
    if (hits and crossings >= 2) or (
        crossings >= 2 and np.any(states == RayState.RADAR_HIT)
    ):
        return "conflicting"
    if hits >= 2:
        return "occupied"
    if crossings >= 2:
        return "observed_crossings"
    if np.count_nonzero(states == RayState.LIDAR_OCCLUDED) >= 2:
        return "occluded"
    return "unknown"


def _quorum(visits: Sequence[Visit]) -> Support:
    supports = {item.vote.support for item in visits}
    if "conflicting" in supports or {"occupied", "observed_crossings"} <= supports:
        return "conflicting"
    for state in ("occupied", "observed_crossings"):
        votes = [visit for visit in visits if visit.vote.support == state]
        if any(
            a.device != b.device
            and a.independence_group != b.independence_group
            and a.signing_key != b.signing_key
            for i, a in enumerate(votes)
            for b in votes[i + 1 :]
        ):
            return state
    return "unknown"


def _check_lineage(visits: Sequence[Visit]) -> None:
    if len(visits) > 64:
        raise ValueError("verification visit limit exceeded")
    for keys in (
        [visit.vote.capture_sha256 for visit in visits],
        [visit.vote.batch_sha256 for visit in visits],
        [visit.geometry_sha256 for visit in visits],
        [(visit.device, visit.session) for visit in visits],
    ):
        if len(set(keys)) != len(keys):
            raise ValueError("verification reused a capture, batch or session")


def compare_visits(
    before: Sequence[Visit],
    after: Sequence[Visit],
    *,
    baseline_cutoff_ns: int,
    as_of_ns: int,
    max_age_ns: int,
) -> Decision:
    _check_lineage([*before, *after])
    if (
        not 0 < baseline_cutoff_ns < as_of_ns
        or max_age_ns <= 0
        or any(item.vote.acquired_ns > baseline_cutoff_ns for item in before)
        or any(
            not baseline_cutoff_ns < item.vote.acquired_ns <= as_of_ns for item in after
        )
    ):
        raise ValueError("visits do not fit the pinned epoch windows")
    historic = _quorum(
        [v for v in before if baseline_cutoff_ns - v.vote.acquired_ns <= max_age_ns]
    )
    current = _quorum([v for v in after if as_of_ns - v.vote.acquired_ns <= max_age_ns])
    if (historic, current) == ("occupied", "observed_crossings"):
        return "removal_supported"
    if (historic, current) == ("observed_crossings", "occupied"):
        return "addition_supported"
    if historic == current == "occupied":
        return "observed_unchanged"
    return "insufficient_observation"


def accept_fixture_visit(
    mission: MappingMissionV1,
    cell: str,
    payload: bytes,
    capture: SignedCapture,
    device: RegistryDevice,
    *,
    contributor_tenant: str,
    independence_group: str,
    target_sha256: str,
    calibration_sha256: str,
    received_ns: int,
) -> Visit:
    """Verify a signed synthetic ray-only commitment. Not a capture ingestion route."""
    if mission.status != "OPEN" or mission.target_h3_cells != (cell,):
        raise PermissionError("fixture mission is not open for this cell")
    manifest = capture.manifest
    if manifest.calibration_sha256 != calibration_sha256:
        raise PermissionError("fixture capture calibration is not approved")
    start, end, error = map(
        int,
        (
            manifest.observation_from_ns,
            manifest.observation_to_ns,
            manifest.clock_uncertainty_ns,
        ),
    )
    if (
        not mission.valid_from_ns
        <= start - error
        <= end + error
        <= received_ns
        < mission.valid_until_ns
    ):
        raise ValueError("capture falls outside the approved fixture mission window")
    capture_digest = device.verify_capture(capture, contributor_tenant)
    payload_sha256 = hashlib.sha256(payload).hexdigest()
    if (
        len(manifest.chunks) != 1
        or manifest.chunks[0].chunk_id != mission.mission_id
        or manifest.chunks[0].sha256 != payload_sha256
    ):
        raise ValueError("fixture capture is not bound to the mission and exact rays")
    rays, targets = decode_batch(payload)
    if (
        len(targets) != 1
        or hashlib.sha256(targets.tobytes()).hexdigest() != target_sha256
    ):
        raise ValueError("fixture batch does not match the approved target")
    # Order and negative zero do not make copied returns an independent visit.
    canonical = np.where(rays == 0, 0.0, rays).astype("<f8", copy=False)
    geometry = hashlib.sha256(b"qvet.ray_geometry/1\x00" + targets.tobytes())
    for row in sorted(row.tobytes() for row in canonical):
        geometry.update(row)
    return Visit(
        RayVote(
            capture_sha256=capture_digest,
            batch_sha256=payload_sha256,
            acquired_ns=end,
            support=classify_support(classify(rays, targets)[:, 0]),
        ),
        manifest.device_id,
        independence_group,
        manifest.session_id,
        str(device.key),
        geometry.hexdigest(),
    )


def fixture_cost(
    mission: MappingMissionV1, visits: Sequence[Visit], atomic_per_visit: int
) -> int:
    """Compute an isolated experiment cost, with no quote, hold or settlement."""
    _check_lineage(visits)
    if (
        mission.status != "OPEN"
        or type(atomic_per_visit) is not int
        or not 0 < atomic_per_visit <= mission.max_bounty_atomic
    ):
        raise ValueError("invalid fixture cost terms")
    valid = [visit for visit in visits if visit.vote.support != "unknown"]
    if len({visit.independence_group for visit in valid}) != len(valid):
        raise ValueError("fixture charges at most once per approved group")
    if len({visit.device for visit in valid}) != len(valid):
        raise ValueError("fixture charges at most once per device")
    if len({visit.signing_key for visit in valid}) != len(valid):
        raise ValueError("fixture charges at most once per signing key")
    cost = len(valid) * atomic_per_visit
    if cost > mission.budget_atomic:
        raise ValueError("fixture spend exceeds the mission allocation")
    return cost


def verify_bound_report(
    payload: bytes,
    *,
    sha256: str,
    release_id: str,
    versions: tuple[int, int],
    artifacts: tuple[str, str],
    as_of_ns: int,
) -> RayChangeReport:
    if len(payload) > 1_048_576 or hashlib.sha256(payload).hexdigest() != sha256:
        raise ValueError("shadow ray proof digest mismatch")
    report = RayChangeReport.model_validate_json(payload)
    if (
        report.release_id != release_id
        or report.versions != versions
        or report.artifacts != artifacts
        or report.as_of_ns != as_of_ns
    ):
        raise ValueError("shadow ray proof does not pin this release comparison")
    return report
