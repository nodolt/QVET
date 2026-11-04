"""Prepare a synthetic MCAP contribution through the enterprise API for localnet."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import h3
from fastapi.testclient import TestClient

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.capture_worker import CaptureCalibration, CaptureWorker
from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.ingest.pipeline import events_to_observation_chunks
from qvet_autonomy.replay.fixture import (
    BASE_LAT_DEG,
    BASE_LON_DEG,
    RADAR_SENSOR_ID,
    generate_deterministic_fixture,
)
from qvet_autonomy.replay.session_reader import SessionReader
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore


def prepare(root: Path, campaign_id: str, budget: int, bounty: int) -> dict[str, str]:
    now = time.time_ns()
    start = now - 10_000_000_000
    expiry = now + 600_000_000_000
    path = root / "capture.mcap"
    fixture = generate_deterministic_fixture(path, duration_s=2, utc_start_ns=start)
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
    tenant, device = "local-validator-tenant", "local-validator-device"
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
        access.register_device(tenant, device)
        customer = access.issue_api_key(
            tenant_id=tenant,
            role="CUSTOMER",
            scopes=("world:read", "campaigns:write"),
            label="local customer",
        )
        contributor = access.issue_api_key(
            tenant_id=tenant,
            role="CONTRIBUTOR",
            scopes=("captures:write",),
            label="local capture device",
        )
        customer_headers = {"Authorization": f"Bearer {customer.token}"}
        device_headers = {"Authorization": f"Bearer {contributor.token}"}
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
        workflow.register_mission(mission)
        route = f"{base}/captures/sessions"
        client.post(
            route,
            headers=device_headers,
            json={
                "session_id": session,
                "device_id": device,
                "expected_chunk_count": len(chunks),
                "sensor_config_hash": config,
                "firmware_version": firmware,
                "created_at_ns": start,
            },
        ).raise_for_status()
        for chunk in chunks:
            client.put(
                f"{route}/{session}/chunks/{chunk.chunk_id}",
                headers=device_headers,
                json=chunk.to_dict(),
            ).raise_for_status()
        client.post(
            f"{route}/{session}/complete",
            headers=device_headers,
            json={
                "completed_at_ns": events[-1].log_time_ns,
            },
        ).raise_for_status()
        worker = CaptureWorker(
            access,
            world,
            calibrations={
                (tenant, device, config): CaptureCalibration(
                    "synthetic-aligned-fixture/1", RADAR_SENSOR_ID
                )
            },
        )
        if worker.run_once() != "PUBLISHED":
            raise RuntimeError(
                f"local fixture failed processing: {access.capture_processing_error(tenant, session)}"
            )
        dataset = (
            client.get(
                f"{base}/world/datasets/{session}",
                headers=customer_headers,
            )
            .raise_for_status()
            .json()
        )
        quote = quote_published_capture(
            access,
            workflow,
            tenant_id=tenant,
            mission_id=mission.mission_id,
            session_id=session,
            now_ns=time.time_ns(),
        )
        if quote.chunk_ids != tuple(chunk.chunk_id for chunk in chunks):
            raise RuntimeError(
                "reward quote does not match the uploaded capture lineage"
            )
    return {
        "source": "synthetic-mcap",
        "capture_session_id": session,
        "dataset_sha256": dataset["data_sha256"],
        "reward_quote_id": quote.reward_quote_id,
        "reward_amount_atomic": str(quote.amount_atomic),
        "reward_expires_at_unix": str(quote.expires_at_ns // 1_000_000_000),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("state_directory", type=Path)
    parser.add_argument("campaign_id")
    parser.add_argument("budget_atomic", type=int)
    parser.add_argument("max_bounty_atomic", type=int)
    options = parser.parse_args()
    print(
        json.dumps(
            prepare(
                options.state_directory,
                options.campaign_id,
                options.budget_atomic,
                options.max_bounty_atomic,
            ),
            sort_keys=True,
        )
    )
