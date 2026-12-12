"""Run a signed Boreas radar/LiDAR capture through the local spool and worker."""

from __future__ import annotations

import argparse
import io
import json
import tempfile
import time
from hashlib import sha256
from pathlib import Path

import h3
import numpy as np
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from numpy.typing import NDArray
from scipy.spatial.transform import Rotation
from solders.keypair import Keypair

from qvet_autonomy.api.app import ApiSettings, create_app
from qvet_autonomy.api.capture_worker import CaptureCalibration, CaptureWorker
from qvet_autonomy.api.contributions import quote_published_capture
from qvet_autonomy.api.corridors import CorridorSpec, publish_corridor
from qvet_autonomy.api.device_proof import SignedCapture, enrollment_message
from qvet_autonomy.api.store import EnterpriseStore
from qvet_autonomy.collection.field_capture import prepare_capture, queue_capture
from qvet_autonomy.collection.spool import CaptureSpool
from qvet_autonomy.contracts.mission import MappingMissionV1
from qvet_autonomy.ingest.boreas import (
    LIDAR_SENSOR_ID,
    RADAR_SENSOR_ID,
    ingest_boreas_session,
)
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.channel_registry import load_schema_document
from qvet_autonomy.rewards.capture_value import CaptureIneligible
from qvet_autonomy.workflow.store import AutonomyWorkflowStore
from qvet_autonomy.world.store import WorldGraphStore

_TENANT = "local-recorded-research"
_DEVICE = "boreas-signed-replay"


def run(
    source: Path,
    lidar: tuple[Path, ...],
    output: Path,
    *,
    dmu_csv: Path | None = None,
    radar_range_offset_m: float | None = None,
) -> dict[str, object]:
    from qvet_autonomy.perception.synchrony import validate_transform

    lidar_file = source / "calib/T_applanix_lidar.txt"
    radar_file = source / "calib/T_radar_lidar.txt"
    lidar_bytes, radar_bytes = lidar_file.read_bytes(), radar_file.read_bytes()
    body_lidar = np.loadtxt(io.BytesIO(lidar_bytes))
    radar_lidar = np.loadtxt(io.BytesIO(radar_bytes))
    for matrix in (body_lidar, radar_lidar):
        validate_transform(matrix)
    body_radar = body_lidar @ np.linalg.inv(radar_lidar)
    inputs = lidar_bytes + radar_bytes
    body_device = np.eye(4)
    if dmu_csv is not None:
        dmu_calibration = (source / "calib/T_applanix_dmu.txt").read_bytes()
        body_device = np.loadtxt(io.BytesIO(dmu_calibration))
        validate_transform(body_device)
        inputs += dmu_calibration
    device_body = np.linalg.inv(body_device)

    def rigid(matrix: NDArray[np.float64]) -> RigidTransform:
        x, y, z = map(float, matrix[:3, 3])
        qx, qy, qz, qw = map(float, Rotation.from_matrix(matrix[:3, :3]).as_quat())
        return RigidTransform((x, y, z), (qx, qy, qz, qw))

    calibration = CaptureCalibration(
        "sha256:" + sha256(inputs).hexdigest(),
        RADAR_SENSOR_ID,
        rigid(device_body @ body_radar),
        device_to_vehicle=rigid(body_device),
        lidar_sensor_id=LIDAR_SENSOR_ID,
        lidar_to_device=rigid(device_body @ body_lidar),
    )
    with tempfile.TemporaryDirectory(prefix="qvet-multisensor-") as scratch:
        root = Path(scratch)
        mcap = root / "capture.mcap"
        ingest_boreas_session(
            source,
            mcap,
            max_detections_per_frame=768,
            lidar_paths=lidar,
            rt_imu_csv=dmu_csv,
            rt_range_offset_m=radar_range_offset_m,
        )
        key = Keypair()
        public = str(key.pubkey())
        manifest = prepare_capture(
            mcap,
            root / "package",
            tenant=_TENANT,
            device=_DEVICE,
            epoch=1,
            boot="boreas-recording",
            calibration_sha256=calibration.sha256,
            # A conservative fixture envelope, not a clock calibration measurement.
            clock_uncertainty_ns=250_000_000,
        )
        settings = ApiSettings(
            enterprise_database_path=root / "enterprise.db",
            workflow_database_path=root / "workflow.db",
            worldgraph_database_path=root / "world.db",
            capture_root=root / "chunks",
        )
        with (
            EnterpriseStore(
                settings.enterprise_database_path, settings.capture_root
            ) as access,
            WorldGraphStore(settings.worldgraph_database_path) as world,
            TestClient(create_app(settings)) as client,
        ):
            access.create_tenant(_TENANT, "Recorded research")
            access.create_tenant("outside", "Outside tenant")
            access.register_device(_TENANT, _DEVICE)
            proof = key.sign_message(enrollment_message(_TENANT, _DEVICE, 1, public))
            access.enroll_device_key(
                _TENANT, _DEVICE, 1, public, str(proof), source="fixture"
            )
            device_token = access.issue_api_key(
                tenant_id=_TENANT,
                role="CONTRIBUTOR",
                scopes=("captures:write",),
                label="research capture",
                device_id=_DEVICE,
            ).token
            read_tokens = {
                tenant: access.issue_api_key(
                    tenant_id=tenant,
                    role="CUSTOMER",
                    scopes=("world:read",),
                    label="reader",
                ).token
                for tenant in (_TENANT, "outside")
            }
            injected_loss = False

            def request(method: str, path: str, body: bytes) -> str:
                nonlocal injected_loss
                reply = client.request(
                    method,
                    path,
                    json=json.loads(body),
                    headers={"Authorization": f"Bearer {device_token}"},
                )
                reply.raise_for_status()
                if method == "PUT" and not injected_loss:
                    injected_loss = True
                    raise OSError("fixture: response lost after durable upload")
                return str(reply.json()["session_id"])

            spool_path = root / "spool.db"
            with CaptureSpool(spool_path, byte_limit=32 * 1024**2) as spool:
                signature = str(key.sign_message(manifest.signing_bytes()))
                if not queue_capture(root / "package", spool, public, signature):
                    raise RuntimeError("fixture did not enter the spool")
                try:
                    spool.upload_one(request)
                except OSError:
                    if not injected_loss:
                        raise
                else:
                    raise RuntimeError("fixture did not exercise the interruption")
            with CaptureSpool(spool_path, byte_limit=32 * 1024**2) as spool:
                if (
                    spool.upload_one(request) != manifest.session_id
                    or spool.upload_one(request) is not None
                ):
                    raise RuntimeError("capture did not resume exactly once")
            worker = CaptureWorker(
                access,
                world,
                calibrations={
                    (_TENANT, _DEVICE, manifest.sensor_config_hash): calibration
                },
            )
            if worker.run_once() != "PUBLISHED":
                error = access.capture_processing_error(_TENANT, manifest.session_id)
                raise RuntimeError(f"replay worker failed: {error}")
            if worker.run_once() is not None:
                raise RuntimeError("worker did not publish exactly once")
            route = f"/api/autonomy/v1/world/datasets/{manifest.session_id}"
            artifact = (
                client.get(
                    route, headers={"Authorization": f"Bearer {read_tokens[_TENANT]}"}
                )
                .raise_for_status()
                .json()
            )
            if (
                client.get(
                    route, headers={"Authorization": f"Bearer {read_tokens['outside']}"}
                ).status_code
                != 404
            ):
                raise RuntimeError("research capture crossed its tenant boundary")
            data = access.get_capture_dataset_bytes(_TENANT, manifest.session_id)
            if data is None or sha256(data).hexdigest() != artifact["data_sha256"]:
                raise RuntimeError("buyer digest verification failed")
            Draft202012Validator(
                load_schema_document("qvet.capture_dataset.v1.json")
            ).validate(artifact)
            verified = json.loads(data)
            support = verified["multisensor_support"]
            if (
                support["joint_positive_cells"] <= 0
                or verified["research_provenance"]["license"] != "CC BY 4.0"
            ):
                raise RuntimeError(
                    "recording did not produce attributed joint evidence"
                )
            try:
                publish_corridor(
                    access,
                    world,
                    CorridorSpec(
                        "research-replay",
                        1,
                        _TENANT,
                        "commercial",
                        "owned",
                        "recorded-replay",
                        ((artifact["tile_id"], artifact["tile_version"]),),
                        1000,
                    ),
                    now_ns=time.time_ns(),
                )
            except ValueError as error:
                if "research" not in str(error):
                    raise
            else:
                raise RuntimeError("research capture entered a paid release")
            now = time.time_ns()
            lat, lon, _ = verified["origin_wgs84"]
            with AutonomyWorkflowStore(settings.workflow_database_path) as workflow:
                workflow.register_campaign(
                    campaign_id="research-gate",
                    budget_atomic=1000,
                    max_bounty_atomic=500,
                    created_at_ns=0,
                    expires_at_ns=now + 10**12,
                    owner_tenant_id=_TENANT,
                )
                workflow.register_mission(
                    MappingMissionV1(
                        mission_id="research-gate",
                        campaign_id="research-gate",
                        target_h3_cells=(h3.latlng_to_cell(lat, lon, 7),),
                        valid_from_ns=0,
                        valid_until_ns=now + 10**12,
                        minimum_quality=0.1,
                        currency="USDC",
                        budget_atomic=1000,
                        max_bounty_atomic=500,
                        status="OPEN",
                        created_at_ns=0,
                    )
                )
                try:
                    quote_published_capture(
                        access,
                        workflow,
                        tenant_id=_TENANT,
                        mission_id="research-gate",
                        session_id=manifest.session_id,
                        now_ns=now,
                    )
                except CaptureIneligible as error:
                    if error.code != "RESEARCH_CAPTURE_NOT_ELIGIBLE":
                        raise
                else:
                    raise RuntimeError("research capture earned a quote")
            output.mkdir()
            (output / "dataset.json").write_bytes(data)
            (output / "signed-manifest.json").write_text(
                SignedCapture(manifest=manifest, signature=signature).model_dump_json(
                    by_alias=True
                ),
                encoding="utf-8",
            )
            result = {
                "source": "recorded_research",
                "dataset_sha256": artifact["data_sha256"],
                "calibration_sha256": calibration.sha256,
                "capture_configuration": manifest.sensor_config_hash,
                "fixture_device_public_key": public,
                "spool_resumed": injected_loss,
                "paid_release_rejected": True,
                "quote_rejected": True,
                "support": support,
            }
            if dmu_csv is not None:
                result["research_motion"] = verified["research_motion"]
            (output / "replay.json").write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8"
            )
            return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--lidar", type=Path, required=True, nargs="+")
    parser.add_argument("--dmu-csv", type=Path)
    parser.add_argument("--radar-range-offset-m", type=float)
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.source,
                tuple(args.lidar),
                args.output,
                dmu_csv=args.dmu_csv,
                radar_range_offset_m=args.radar_range_offset_m,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
