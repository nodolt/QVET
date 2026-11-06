# QVET Autonomy enterprise API

The enterprise API is a Python modular-monolith boundary over the existing autonomy stores. It does not duplicate WorldGraph, campaign, reward, or settlement business logic in Next.js.

## State ownership

| State                                                                                      | Owner                       |
| ------------------------------------------------------------------------------------------ | --------------------------- |
| Tenants, API keys, entitlements, devices, capture sessions, processing leases and datasets | `EnterpriseStore`           |
| Immutable chunk files                                                                      | `QVET_CAPTURE_ROOT`         |
| WorldGraph versions and lineage                                                            | `WorldGraphStore`           |
| Campaigns, missions, reward quotes, settlement attempts                                    | `AutonomyWorkflowStore`     |
| Escrow and finalized transfers                                                             | Solana marketplace accounts |

API routes open short-lived connections and use WAL mode. Database paths are selected through environment variables so each store keeps a single transaction owner.

## Authentication and authorization

Enterprise integrations use bearer API keys with 256 bits of random secret material. The database stores a salted SHA-256 digest, never the token. Constant-time comparison protects credential verification without applying password-grade key stretching to every request. Roles limit the scopes an operator can issue:

- `CUSTOMER`: `world:read`, `campaigns:read`, `campaigns:write`
- `CONTRIBUTOR`: `captures:read`, `captures:write`
- `SETTLEMENT_OPERATOR`: `campaigns:read`, `settlements:reconcile`

Tile entitlements and campaign ownership are tenant scoped. Cross-tenant reads return the same not-found response as missing resources.

Issue credentials to an exclusive local file. The command refuses to overwrite an existing path and does not print the token:

```powershell
$env:QVET_AUTONOMY_STATE_DIR = '.tmp/autonomy-api'
python -m qvet_autonomy.api create-tenant tenant-a 'Tenant A'
python -m qvet_autonomy.api register-device tenant-a device-a
python -m qvet_autonomy.api issue-key tenant-a CONTRIBUTOR captures:read,captures:write device-a --output .tmp/device-a-key.json
```

Delete or transfer the credential file through the organization secret manager after enrollment. Do not commit it.

## Service startup

```powershell
python -m qvet_autonomy.api serve --host 127.0.0.1 --port 8080
python -m qvet_autonomy.api process-captures --calibrations .tmp/calibrations.json
```

Configuration:

- `QVET_AUTONOMY_STATE_DIR`: base path for local state
- `QVET_ENTERPRISE_DB`: optional enterprise SQLite override
- `QVET_WORKFLOW_DB`: optional workflow SQLite override
- `QVET_WORLDGRAPH_DB`: optional WorldGraph SQLite override
- `QVET_CAPTURE_ROOT`: optional immutable chunk root override
- `QVET_API_REQUESTS_PER_MINUTE`: per-process credential limit

TLS, network access control, and multi-instance rate limiting belong at the deployment ingress. The application rejects requests larger than eight MiB and accepts decoded chunk payloads up to four MiB.

## Version 1 endpoints

- `GET /health/live`
- `GET /health/ready`
- `GET /openapi.json`
- `GET /api/autonomy/v1/world/coverage`
- `GET /api/autonomy/v1/world/tiles/{tile_id}`
- `GET /api/autonomy/v1/world/datasets/{session_id}`
- `POST /api/autonomy/v1/campaigns`
- `GET /api/autonomy/v1/campaigns/{campaign_id}`
- `POST /api/autonomy/v1/captures/sessions`
- `GET /api/autonomy/v1/captures/sessions/{session_id}`
- `PUT /api/autonomy/v1/captures/sessions/{session_id}/chunks/{chunk_id}`
- `POST /api/autonomy/v1/captures/sessions/{session_id}/complete`

The upload boundary accepts out-of-order chunks, rejects overlapping sequence ranges, verifies SHA-256 and declared size, and replays identical retries. Completion requires the declared chunk count and contiguous sequence ranges.

## Capture processing

Run the API and worker as separate processes on the same host with the same state paths. Completion moves a session from `OPEN` to `READY`. A worker claims a three-minute lease and moves it to `PROCESSING`. Publication moves it to `PUBLISHED`. An invalid capture moves to `FAILED` and exposes a stable `processing_error` on the capture status endpoint. Temporary storage failures return the session to the queue with backoff. Expired leases are reclaimable for up to three attempts. Add `--once` to process at most one eligible session and exit.

The worker accepts canonical JSON chunks generated from supported QVET MCAP channels. A capture supports up to 256 chunks, 32 MiB of decoded channel payloads, and 8,192 messages. It verifies the stored contract and payload hashes, schemas, sequence ranges, session lineage, and device configuration. Radar records must carry synchronized timestamps and use the configured sensor. Interpolated radar observations require a GNSS bracket of at most 250 ms. Ingestion accepts larger manifests for storage, but the processing worker rejects captures above these bounds.

The operator calibration file uses schema `qvet.capture_calibrations/1`:

```json
{
  "schema": "qvet.capture_calibrations/1",
  "profiles": [
    {
      "tenant_id": "tenant-a",
      "device_id": "device-a",
      "sensor_config_hash": "config-a",
      "radar_sensor_id": "RADAR-MOBILE-FRONT",
      "radar_to_device": [0, 0, 0, 0, 0, 0, 1],
      "device_to_vehicle": [0, 0, 0, 0, 0, 0, 1]
    }
  ]
}
```

Each transform contains XYZ translation in metres followed by an XYZW unit quaternion. The values above describe aligned frames, not a device measurement. The export records the calibration digest. `--assume-aligned` supports local fixtures and produces datasets that are ineligible for rewards.

Workers decode and build outside a write transaction. The enterprise lease fences the short publication step. If a process stops after WorldGraph commits but before the enterprise transaction commits, replay verifies the candidate digest and binds the dataset to the first tile version containing that capture. Applying the same capture does not create a second tile version.

## Dataset delivery and mission rewards

The dataset endpoint requires `world:read` in the capture tenant. Each response binds the per-capture dataset to the exact published tile version, not the latest tile. Validate against `schemas/autonomy/qvet.capture_dataset.v1.json` and verify `data_sha256` over canonical UTF-8 JSON for its `data` member. Input chunk IDs and payload digests use matching positions. The dataset contains static radar landmarks, GNSS ego trajectory, and rule-derived ego behavior. It does not contain independently tracked objects or human annotations. Nanosecond fields in the export use decimal strings. The tile ENU origin uses latitude and longitude rounded to six decimals and zero WGS84 ellipsoidal altitude. Ego behavior has its own ENU origin at the first WGS84 pose, recorded as `ego_behavior_origin_wgs84`. Tile IDs include a tenant namespace. Geographic coverage queries still index tile origins.

Register a mission against an existing campaign assigned to the tenant, then quote a published capture:

```powershell
python -m qvet_autonomy.api register-mission tenant-a .tmp/mission.json
python -m qvet_autonomy.api quote-capture tenant-a mission-a session-a
pnpm test:marketplace:local
```

The quote operation checks the mission window, registered calibration, and localized landmarks inside target H3 cells. The reward engine uses the fraction of mission cells hit and their landmark confidence, with a neutral freshness multiplier. The workflow persists the dataset digest and a single coverage quote per cell and mission. Identical retries return the same quote. Overlapping quotes fail rather than paying twice. This policy does not automatically reassign coverage after a quote expires.

Quoting does not sign or submit a transaction. The local-validator check uploads a synthetic MCAP through the authenticated API, retrieves its dataset, settles its issued quote against the marketplace program, rejects replay, then reconciles the same contribution from finalized RPC evidence. The test uses an ephemeral mint and local accounts. The receipt records the reconciliation observation time. The workflow audit event records the separate, estimated chain block time when the RPC returns it.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_enterprise_api tests.autonomy.test_enterprise_api_cli tests.autonomy.test_ingestion_store tests.autonomy.test_capture_processing tests.autonomy.test_capture_rewards
.\.venv\Scripts\ruff.exe format --check qvet_autonomy\api tests\autonomy\test_capture_processing.py tests\autonomy\test_capture_rewards.py
.\.venv\Scripts\ruff.exe check qvet_autonomy\api tests\autonomy\test_capture_processing.py tests\autonomy\test_capture_rewards.py
.\.venv\Scripts\mypy.exe --strict --follow-imports=silent qvet_autonomy\api
```

TLS, network access control, and rate limiting belong at the deployment ingress. Settlement submission stays with the marketplace client; reconciliation reads chain state and never holds a signer.
