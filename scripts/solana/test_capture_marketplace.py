"""Prepare a synthetic MCAP contribution through the enterprise API for localnet."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import h3
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from solders.keypair import Keypair

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.capture_worker import CaptureCalibration, CaptureWorker
from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.device_proof import (
    CaptureManifest,
    SignedCapture,
    chunk_commitment,
    enrollment_message,
)
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts._base import canonical_json
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.channel_registry import (
    load_schema_document,
    normalize_json_value,
)
from qvet_autonomy.replay.fixture import (
    BASE_LAT_DEG,
    BASE_LON_DEG,
    RADAR_SENSOR_ID,
    generate_deterministic_fixture,
)
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.rewards.capture_value import CaptureIneligible
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore


def prepare(
    root: Path,
    campaign_id: str,
    budget: int,
    bounty: int,
    *,
    recipient: str | None = None,
    verified: bool = True,
    registered: tuple[str, Keypair] | None = None,
    useful_coverage: bool = False,
) -> dict[str, str]:
    if useful_coverage and (not verified or registered is None):
        raise ValueError("useful coverage proof requires a registered local fixture")
    now = time.time_ns()
    start = now - (12 * 60 * 60 * 1_000_000_000 if verified else 10_000_000_000)
    expiry = now + 600_000_000_000
    tenant, device = "local-validator-tenant", "local-validator-device"
    sponsor_tenant = "local-validator-sponsor" if verified else tenant
    calibration = CaptureCalibration("synthetic-aligned-fixture/1", RADAR_SENSOR_ID)
    signing_key = Keypair() if verified else None
    if registered is not None:
        device, signing_key = registered
    recipient = recipient or str(Keypair().pubkey())
    settings = ApiSettings(
        enterprise_database_path=root / "enterprise.sqlite3",
        workflow_database_path=root / "workflow.sqlite3",
        worldgraph_database_path=root / "worldgraph.sqlite3",
        capture_root=root / "chunks",
    )
    mission = MappingMissionV1(
        mission_id="local-validator-mission",
        campaign_id=campaign_id,
        target_h3_cells=(h3.latlng_to_cell(BASE_LAT_DEG, BASE_LON_DEG, 7),),
        valid_from_ns=start,
        valid_until_ns=expiry,
        minimum_quality=0.1,
        currency="USDC",
        budget_atomic=budget,
        max_bounty_atomic=bounty,
        status="OPEN",
        created_at_ns=start,
    )
    with (
        EnterpriseStore(
            settings.enterprise_database_path, settings.capture_root
        ) as access,
        AutonomyWorkflowStore(settings.workflow_database_path) as workflow,
        WorldGraphStore(settings.worldgraph_database_path) as world,
        TestClient(create_app(settings)) as client,
    ):
        access.create_tenant(tenant, "Local validator")
        if sponsor_tenant != tenant:
            access.create_tenant(sponsor_tenant, "Local campaign sponsor")
        access.register_device(tenant, device)
        if signing_key is not None:
            public_key = str(signing_key.pubkey())
            possession = signing_key.sign_message(
                enrollment_message(tenant, device, 1, public_key)
            )
            access.enroll_device_key(
                tenant, device, 1, public_key, str(possession), source="fixture"
            )
        customer = access.issue_api_key(
            tenant_id=sponsor_tenant,
            role="CUSTOMER",
            scopes=("world:read", "campaigns:read", "campaigns:write"),
            label="local customer",
        )
        viewer = access.issue_api_key(
            tenant_id=tenant,
            role="CUSTOMER",
            scopes=("world:read",),
            label="local dataset owner",
        )
        contributor = access.issue_api_key(
            tenant_id=tenant,
            role="CONTRIBUTOR",
            scopes=("captures:write",),
            label="local capture device",
            device_id=device if verified else None,
        )
        customer_headers = {"Authorization": f"Bearer {customer.token}"}
        base = "/api/autonomy/v1"
        client.post(
            f"{base}/campaigns",
            headers=customer_headers,
            json={
                "campaign_id": campaign_id,
                "budget_atomic": budget,
                "max_bounty_atomic": bounty,
                "created_at_ns": start,
                "expires_at_ns": expiry,
            },
        ).raise_for_status()
        client.post(
            f"{base}/campaigns/{campaign_id}/missions",
            headers=customer_headers,
            json={
                "mission_id": mission.mission_id,
                "target_h3_cells": list(mission.target_h3_cells),
                "created_at_ns": str(start),
                "valid_from_ns": str(start),
                "valid_until_ns": str(expiry),
                "minimum_quality_bps": 1000,
                "budget_atomic": budget,
                "max_bounty_atomic": bounty,
            },
        ).raise_for_status()
        if verified:
            demand = (
                client.get(
                    f"{base}/missions/{mission.mission_id}/coverage",
                    headers=customer_headers,
                    params={"max_age_seconds": 21_600},
                )
                .raise_for_status()
                .json()
            )
            if [item["state"] for item in demand["cells"]] != ["MISSING"] or demand[
                "available_atomic"
            ] != budget:
                raise RuntimeError(
                    "mission did not start with one missing cell and its full budget"
                )
        if verified:
            workflow.authorize_capture_contributor(
                mission.mission_id, sponsor_tenant, tenant, recipient
            )
        session, chunk_ids, signed = _publish_fixture(
            root,
            start,
            "boot-first",
            tenant,
            device,
            contributor.token,
            client,
            access,
            world,
            calibration,
            signing_key,
        )
        if (
            verified
            and client.get(
                f"{base}/world/datasets/{session}", headers=customer_headers
            ).status_code
            != 404
        ):
            raise RuntimeError(
                "campaign sponsorship exposed the contributor's raw dataset"
            )
        dataset = (
            client.get(
                f"{base}/world/datasets/{session}",
                headers={"Authorization": f"Bearer {viewer.token}"},
            )
            .raise_for_status()
            .json()
        )
        coverage_digest = None
        coverage_proof = None
        if useful_coverage:
            from scripts.replay_verification_mission import funded_fixture_proof

            if signed is None:
                raise RuntimeError("blind mission needs signed local capture evidence")
            coverage_proof = funded_fixture_proof(
                workflow.mapping_mission(mission.mission_id),
                signed.sha256,
                str(dataset["data_sha256"]),
            )
            exact = coverage_proof.model_dump_json().encode()
            coverage_digest = coverage_proof.digest_for(
                mission, signed.sha256, str(dataset["data_sha256"]), time.time_ns()
            )
            with (root / "fixture-coverage-proof.json").open("xb") as artifact:
                artifact.write(exact)
        quote = quote_published_capture(
            access,
            workflow,
            tenant_id=tenant,
            mission_id=mission.mission_id,
            session_id=session,
            now_ns=time.time_ns(),
            allow_unsigned_fixture=not verified,
            fixture_coverage=coverage_proof,
        )
        Draft202012Validator(
            load_schema_document("qvet.capture_dataset.v1.json")
        ).validate(dataset)
        if quote.chunk_ids != chunk_ids:
            raise RuntimeError(
                "reward quote does not match the uploaded capture lineage"
            )
        verified_fields: dict[str, str] = {}
        if signed is not None and signing_key is not None:
            health = access.latest_device_health(tenant, device, now_ns=time.time_ns())
            if (
                health is None
                or health["session_id"] != session
                or health["capture_manifest_sha256"] != signed.sha256
                or health["source"] != "fixture"
                or health["advice"] != "HOLD"
            ):
                raise RuntimeError(
                    "health advisory disagrees with its archived capture"
                )
            if (
                quote_published_capture(
                    access,
                    workflow,
                    tenant_id=tenant,
                    mission_id=mission.mission_id,
                    session_id=session,
                    now_ns=time.time_ns(),
                    fixture_coverage=coverage_proof,
                )
                != quote
            ):
                raise RuntimeError("verified quote changed on retry")
            repeat, _, _ = _publish_fixture(
                root,
                start + 3_000_000_000,
                "boot-repeat",
                tenant,
                device,
                contributor.token,
                client,
                access,
                world,
                calibration,
                signing_key,
            )
            try:
                quote_published_capture(
                    access,
                    workflow,
                    tenant_id=tenant,
                    mission_id=mission.mission_id,
                    session_id=repeat,
                    now_ns=time.time_ns(),
                )
            except CaptureIneligible as error:
                if error.code != "REDUNDANT_COVERAGE":
                    raise
            else:
                raise RuntimeError("a redundant signed revisit earned another quote")
            evidence = workflow.verified_capture_evidence(quote.reward_quote_id)
            if evidence is None:
                raise RuntimeError("verified quote has no stored value decision")
            refresh, _, _ = _publish_fixture(
                root,
                now - 10_000_000_000,
                "boot-refresh",
                tenant,
                device,
                contributor.token,
                client,
                access,
                world,
                calibration,
                signing_key,
            )
            (root / "signed-capture-evidence.json").write_text(
                canonical_json(
                    {
                        "schema": "qvet.signed_capture_evidence/1",
                        "source": "fixture",
                        "device_public_key": str(signing_key.pubkey()),
                        "signed_capture": json.loads(
                            signed.model_dump_json(by_alias=True)
                        ),
                        "quote": quote.to_dict(),
                        "value": evidence,
                        "device_health": normalize_json_value(health),
                        "demand": normalize_json_value(demand),
                        "repeat_outcome": "REDUNDANT_COVERAGE",
                        "refresh_session_id": refresh,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            original = access.get_capture_dataset_bytes(tenant, session)
            if (
                original is None
                or access.get_capture_dataset_bytes(sponsor_tenant, session) is not None
            ):
                raise RuntimeError(
                    "restricted dataset bytes did not respect tenant ownership"
                )
            (root / "restricted-capture-dataset.json").write_bytes(original)
            verified_fields = {
                "capture_manifest_sha256": signed.sha256,
                "pricing_version": quote.pricing_version,
                "repeat_outcome": "REDUNDANT_COVERAGE",
                "sponsor_tenant": sponsor_tenant,
                "contributor_tenant": tenant,
                "refresh_session_id": refresh,
            }
            if coverage_digest is not None:
                verified_fields["fixture_coverage_sha256"] = coverage_digest
    return {
        "source": "synthetic-mcap",
        "capture_session_id": session,
        "dataset_sha256": dataset["data_sha256"],
        "reward_quote_id": quote.reward_quote_id,
        "reward_amount_atomic": str(quote.amount_atomic),
        "reward_expires_at_unix": str(quote.expires_at_ns // 1_000_000_000),
        **verified_fields,
    }


def _publish_fixture(
    root: Path,
    observed_at: int,
    boot: str,
    tenant: str,
    device: str,
    credential: str,
    client: TestClient,
    access: EnterpriseStore,
    world: WorldGraphStore,
    calibration: CaptureCalibration,
    signing_key: Keypair | None,
) -> tuple[str, tuple[str, ...], SignedCapture | None]:
    path = root / f"capture-{boot}.mcap"
    fixture = generate_deterministic_fixture(
        path, duration_s=2, utc_start_ns=observed_at
    )
    session = fixture.session_id
    events = tuple(SessionReader(path).iter_events())
    config = str(events[0].payload["sensor_config_hash"])
    firmware = str(events[0].payload["firmware_version"])
    chunks = events_to_observation_chunks(
        events,
        session_id=session,
        sensor_config_hash=config,
        firmware_version=firmware,
        max_events_per_chunk=80,
    )
    body: dict[str, object] = {
        "session_id": session,
        "device_id": device,
        "expected_chunk_count": len(chunks),
        "sensor_config_hash": config,
        "firmware_version": firmware,
        "created_at_ns": observed_at,
    }
    signed = None
    if signing_key is not None:
        manifest = CaptureManifest.model_validate(
            {
                "schema": "qvet.capture_manifest/1",
                "tenant_id": tenant,
                "device_id": device,
                "session_id": session,
                "key_epoch": 1,
                "boot_id": boot,
                "sensor_config_hash": config,
                "firmware_version": firmware,
                "calibration_sha256": calibration.sha256,
                "sequence_start": str(events[0].sequence),
                "sequence_end": str(events[-1].sequence),
                "observation_from_ns": str(events[0].log_time_ns),
                "observation_to_ns": str(events[-1].log_time_ns),
                "clock_uncertainty_ns": "0",
                "chunks": [
                    {"chunk_id": item.chunk_id, "sha256": chunk_commitment(item)}
                    for item in chunks
                ],
            }
        )
        signed = SignedCapture(
            manifest=manifest,
            signature=str(signing_key.sign_message(manifest.signing_bytes())),
        )
        body["signed_manifest"] = signed.model_dump(by_alias=True)
    route = "/api/autonomy/v1/captures/sessions"
    headers = {"Authorization": f"Bearer {credential}"}
    client.post(route, headers=headers, json=body).raise_for_status()
    for chunk in chunks:
        client.put(
            f"{route}/{session}/chunks/{chunk.chunk_id}",
            headers=headers,
            json=chunk.to_dict(),
        ).raise_for_status()
    client.post(
        f"{route}/{session}/complete",
        headers=headers,
        json={"completed_at_ns": events[-1].log_time_ns},
    ).raise_for_status()
    worker = CaptureWorker(
        access, world, calibrations={(tenant, device, config): calibration}
    )
    if worker.run_once() != "PUBLISHED":
        raise RuntimeError(
            f"local fixture failed processing: {access.capture_processing_error(tenant, session)}"
        )
    return session, tuple(item.chunk_id for item in chunks), signed


def qualify_refresh(root: Path, session_id: str) -> dict[str, str]:
    with (
        EnterpriseStore(root / "enterprise.sqlite3", root / "chunks") as access,
        AutonomyWorkflowStore(root / "workflow.sqlite3") as workflow,
    ):
        quote = quote_published_capture(
            access,
            workflow,
            tenant_id="local-validator-tenant",
            mission_id="local-validator-mission",
            session_id=session_id,
            now_ns=time.time_ns(),
        )
        evidence = workflow.verified_capture_evidence(quote.reward_quote_id)
        if evidence is None:
            raise RuntimeError("refresh has no auditable baseline")
        cells = evidence["cells"]
        if (
            not isinstance(cells, list)
            or not cells
            or not all(
                isinstance(cell, dict) and cell.get("reason") == "USEFUL_REVISIT"
                for cell in cells
            )
        ):
            raise RuntimeError(
                "refresh was not priced against finalized prior coverage"
            )
        original = access.get_capture_dataset_bytes(
            "local-validator-tenant", session_id
        )
        attestation = access.capture_attestation("local-validator-tenant", session_id)
        if original is None or attestation is None:
            raise RuntimeError("refresh source dataset or signed manifest is missing")
        (root / "restricted-refresh-dataset.json").write_bytes(original)
        (root / "capture-refresh-value.json").write_text(
            canonical_json(
                {
                    "quote": quote.to_dict(),
                    "value": evidence,
                    "signed_capture": normalize_json_value(
                        attestation[0].model_dump(by_alias=True)
                    ),
                }
            )
            + "\n",
            encoding="utf-8",
        )
        return {
            "quote_id": quote.reward_quote_id,
            "amount_atomic": str(quote.amount_atomic),
            "expires_at_unix": str(quote.expires_at_ns // 1_000_000_000),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("state_directory", type=Path)
    parser.add_argument("campaign_id")
    parser.add_argument("budget_atomic", type=int)
    parser.add_argument("max_bounty_atomic", type=int)
    parser.add_argument("--recipient")
    parser.add_argument("--qualify-refresh")
    parser.add_argument("--registered-fixture")
    parser.add_argument("--useful-coverage", action="store_true")
    options = parser.parse_args()
    registered = None
    if options.registered_fixture is not None:
        seed = bytes.fromhex(sys.stdin.read(65))
        if len(seed) != 32:
            raise ValueError("isolated fixture signing seed must be 32 bytes")
        registered = (options.registered_fixture, Keypair.from_seed(seed))
    print(
        json.dumps(
            qualify_refresh(options.state_directory, options.qualify_refresh)
            if options.qualify_refresh
            else prepare(
                options.state_directory,
                options.campaign_id,
                options.budget_atomic,
                options.max_bounty_atomic,
                recipient=options.recipient,
                registered=registered,
                useful_coverage=options.useful_coverage,
            ),
            sort_keys=True,
        )
    )
