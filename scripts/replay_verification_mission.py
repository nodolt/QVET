"""Exercise an unfunded blind draft and approved signed fixture evidence locally."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from solders.keypair import Keypair

from qvet_autonomy.api.device_proof import (
    CaptureManifest,
    ChunkCommitment,
    SignedCapture,
)
from qvet_autonomy.api.device_registry import RegistryDevice, device_pda
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.corridor_change import evaluate_change, plan_verification
from qvet_autonomy.world.ray_change import (
    FixtureCoverageProof,
    RayChangeReport,
    Visit,
    accept_fixture_visit,
    compare_visits,
    fixture_cost,
    verify_bound_report,
)
from qvet_autonomy.world.ray_evidence import encode_batch

CELL = "8928308280fffff"
RELEASE = "fixture-corridor"
ARTIFACTS = (
    hashlib.sha256(b"fixture-v1").hexdigest(),
    hashlib.sha256(b"fixture-v2").hexdigest(),
)
TARGET = np.array([[0, 0, 0, 1, 1, 1, 0.1]], dtype=np.float64)
TARGET_DIGEST = hashlib.sha256(TARGET.astype("<f8").tobytes()).hexdigest()
SPONSOR = "fixture-sponsor"
CONTRIBUTOR = "fixture-contributor"


def signed_fixture(
    mission: MappingMissionV1, index: int, *, stamp: int, endpoint: float
) -> tuple[bytes, SignedCapture, RegistryDevice]:
    key = Keypair.from_seed(
        hashlib.sha256(f"qvet-ray-fixture-{index}".encode()).digest()
    )
    device_id = hashlib.sha256(f"qvet-ray-device-{index}".encode()).digest()
    registry = RegistryDevice(
        device_pda(device_id)[0], device_id, key.pubkey(), b"x" * 32, 1, 1, 1, False
    )
    y = 0.32 + index / 160
    rays = np.array(
        [
            [-2, y, 0.3, endpoint, y, 0.3, 1],
            [-2, y, 0.7, endpoint, y, 0.7, 1],
        ],
        dtype=np.float64,
    )
    payload = encode_batch(rays, TARGET)
    manifest = CaptureManifest(
        schema="qvet.capture_manifest/1",
        tenant_id=CONTRIBUTOR,
        device_id=f"sr-{device_id.hex()}",
        session_id=f"fixture-visit-{index}",
        key_epoch=1,
        boot_id="fixture-boot",
        firmware_version="fixture",
        sensor_config_hash=f"sha256:{registry.configuration.hex()}",
        calibration_sha256="a" * 64,
        sequence_start="1",
        sequence_end="1",
        observation_from_ns=str(stamp),
        observation_to_ns=str(stamp),
        clock_uncertainty_ns="0",
        chunks=[
            ChunkCommitment(
                chunk_id=mission.mission_id, sha256=hashlib.sha256(payload).hexdigest()
            )
        ],
    )
    return (
        payload,
        SignedCapture(
            manifest=manifest, signature=str(key.sign_message(manifest.signing_bytes()))
        ),
        registry,
    )


def make_draft(
    campaign: str, *, now: int, end: int, cell: str = CELL
) -> MappingMissionV1:
    unresolved = evaluate_change(
        release_id=RELEASE,
        versions=(1, 2),
        artifacts=ARTIFACTS,
        cells=[cell],
        as_of_ns=now,
        max_age_ns=100,
        source="fixture",
        surveys=[],
    )
    (draft,) = plan_verification(
        unresolved,
        campaign,
        {cell: (4_000, 7_000, now)},
        available_atomic=4_000,
        now_ns=now,
        deadline_ns=end,
    )
    return draft


def admit(mission: MappingMissionV1, index: int, stamp: int, endpoint: float) -> Visit:
    payload, capture, registered = signed_fixture(
        mission, index, stamp=stamp, endpoint=endpoint
    )
    return accept_fixture_visit(
        mission,
        mission.target_h3_cells[0],
        payload,
        capture,
        registered,
        contributor_tenant=CONTRIBUTOR,
        independence_group=f"fixture-group-{index}",
        target_sha256=TARGET_DIGEST,
        calibration_sha256="a" * 64,
        received_ns=stamp + 1,
    )


def funded_fixture_proof(
    mission: MappingMissionV1, manifest_sha256: str, dataset_sha256: str
) -> FixtureCoverageProof:
    """Run two synthetic witnesses within the actual local funding window."""
    (cell,) = mission.target_h3_cells
    anchor = mission.valid_from_ns
    earlier = replace(
        make_draft("baseline", now=anchor - 40, end=anchor, cell=cell), status="OPEN"
    )
    before = [admit(earlier, i, anchor - 20 + i, 0.5) for i in (1, 2)]
    after = [admit(mission, i, anchor + 60 + i, 2.0) for i in (3, 4)]
    as_of = anchor + 90
    return FixtureCoverageProof(
        campaign_id=mission.campaign_id,
        mission_id=mission.mission_id,
        capture_manifest_sha256=manifest_sha256,
        dataset_sha256=dataset_sha256,
        report=RayChangeReport(
            source="fixture",
            release_id=RELEASE,
            versions=(1, 2),
            artifacts=ARTIFACTS,
            cell=cell,
            as_of_ns=as_of,
            decision=compare_visits(
                before,
                after,
                baseline_cutoff_ns=anchor - 1,
                as_of_ns=as_of,
                max_age_ns=100,
            ),
            before=tuple(row.vote for row in before),
            after=tuple(row.vote for row in after),
            fixture_committed_atomic=fixture_cost(mission, after, 1_500),
        ),
    )


def compare_controls(
    earlier: MappingMissionV1, latest: MappingMissionV1
) -> list[dict[str, str]]:
    """Analytic geometry controls separate from measured road observations."""
    occupied_before = [admit(earlier, i, 20 + i, 0.5) for i in (1, 2)]
    free_before = [admit(earlier, i, 20 + i, 2.0) for i in (1, 2)]
    occupied_after = [admit(latest, i, 60 + i, 0.5) for i in (3, 4)]
    free_after = [admit(latest, i, 60 + i, 2.0) for i in (3, 4)]
    hidden_after = [admit(latest, i, 60 + i, -1.0) for i in (5, 6)]
    scenarios: tuple[tuple[str, list[Visit], list[Visit], str], ...] = (
        ("addition", free_before, occupied_after, "addition_supported"),
        ("removal", occupied_before, free_after, "removal_supported"),
        ("unchanged", occupied_before, occupied_after, "observed_unchanged"),
        (
            "temporary_occlusion",
            occupied_before,
            hidden_after,
            "insufficient_observation",
        ),
        ("unobserved", occupied_before, [], "insufficient_observation"),
        (
            "conflict",
            occupied_before,
            [*free_after, *(admit(latest, i, 60 + i, 0.5) for i in (7, 8))],
            "insufficient_observation",
        ),
        (
            "correlated_crossings",
            occupied_before,
            [
                free_after[0],
                replace(
                    free_after[1], independence_group=free_after[0].independence_group
                ),
            ],
            "insufficient_observation",
        ),
    )
    output: list[dict[str, str]] = []
    for name, before, after, truth in scenarios:
        shadow = compare_visits(
            before, after, baseline_cutoff_ns=50, as_of_ns=90, max_age_ns=50
        )
        # The incumbent only receives matched positive geometry. No match is not a displacement.
        surveys: list[dict[str, object]] = [
            {
                "cell": CELL,
                "digest": f"{i:064x}",
                "operator": f"op-{i}",
                "device": f"dev-{i}",
                "independence_group": f"group-{i}",
                "observed_at_ns": 65,
                "frame": "local_enu",
                "calibration_sha256": "a" * 64,
                "observable": True,
                "registration_error_cm": 5,
                "displacement_cm": [0, 0],
            }
            for i in (1, 2)
            if name == "unchanged"
        ]
        incumbent = (
            evaluate_change(
                release_id=RELEASE,
                versions=(1, 2),
                artifacts=ARTIFACTS,
                cells=[CELL],
                as_of_ns=90,
                max_age_ns=50,
                source="fixture",
                surveys=surveys,
            )
            .events[0]
            .outcome
        )
        if shadow != truth:
            raise RuntimeError(f"analytic change control failed: {name}")
        output.append(
            {
                "scenario": name,
                "truth": truth,
                "incumbent": incumbent,
                "ray_shadow": shadow,
            }
        )
    return output


def run(*, cell: str = CELL) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="qvet-verification-") as temporary:
        path = Path(temporary) / "isolated.sqlite3"
        older = make_draft("baseline", now=10, end=48, cell=cell)
        newer = make_draft("revisit", now=51, end=100, cell=cell)
        with AutonomyWorkflowStore(path) as store:
            for draft in (older, newer):
                store.register_campaign(
                    campaign_id=draft.campaign_id,
                    budget_atomic=draft.budget_atomic,
                    max_bounty_atomic=draft.max_bounty_atomic,
                    created_at_ns=draft.created_at_ns,
                    expires_at_ns=draft.valid_until_ns,
                    owner_tenant_id=SPONSOR,
                )
                store.register_mission(replace(draft, status="OPEN"), owner=SPONSOR)
        with AutonomyWorkflowStore(path) as reopened:
            earlier_mission = reopened.mapping_mission(older.mission_id)
            later_mission = reopened.mapping_mission(newer.mission_id)
            before = [
                admit(earlier_mission, index, 20 + index, 0.5) for index in (1, 2)
            ]
            after = [admit(later_mission, index, 60 + index, 2.0) for index in (3, 4)]
            cost = fixture_cost(later_mission, after, 1_500)
            snapshot = reopened.snapshot(newer.campaign_id)
            if (
                snapshot.campaign.reserved_atomic
                or snapshot.campaign.settled_atomic
                or snapshot.settlements
            ):
                raise RuntimeError("fixture evidence must not spend or reserve escrow")
            controls = compare_controls(earlier_mission, later_mission)
        report = RayChangeReport(
            source="fixture",
            release_id=RELEASE,
            versions=(1, 2),
            artifacts=ARTIFACTS,
            cell=cell,
            as_of_ns=90,
            decision=compare_visits(
                before, after, baseline_cutoff_ns=50, as_of_ns=90, max_age_ns=50
            ),
            before=tuple(row.vote for row in before),
            after=tuple(row.vote for row in after),
            fixture_committed_atomic=cost,
        )
        exact = report.model_dump_json().encode()
        digest = hashlib.sha256(exact).hexdigest()
        buyer = verify_bound_report(
            exact,
            sha256=digest,
            release_id=RELEASE,
            versions=(1, 2),
            artifacts=ARTIFACTS,
            as_of_ns=90,
        )
    return {
        "draft": newer.to_dict(),
        "shadow_proof": buyer.model_dump(),
        "proof_sha256": digest,
        "fixture_only": True,
        "reserved_atomic": 0,
        "settled_atomic": 0,
        "analytic_change_controls": controls,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--proof-output", type=Path, help="new file for the exact shadow proof bytes"
    )
    args = parser.parse_args()
    result = run()
    if args.proof_output:
        proof = (
            RayChangeReport.model_validate(result["shadow_proof"])
            .model_dump_json()
            .encode()
        )
        if hashlib.sha256(proof).hexdigest() != result["proof_sha256"]:
            raise RuntimeError("fixture proof bytes changed during export")
        with args.proof_output.open("xb") as stream:
            stream.write(proof)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
