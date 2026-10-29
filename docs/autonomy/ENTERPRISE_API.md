# QVET Autonomy enterprise API

The enterprise API is a Python modular-monolith boundary over the existing autonomy stores. It does not duplicate WorldGraph, campaign, reward, or settlement business logic in Next.js.

## State ownership

| State                                                      | Owner                       |
| ---------------------------------------------------------- | --------------------------- |
| Tenants, API keys, entitlements, devices, capture sessions | `EnterpriseStore`           |
| Immutable chunk files                                      | `QVET_CAPTURE_ROOT`         |
| WorldGraph versions and lineage                            | `WorldGraphStore`           |
| Campaigns, missions, reward quotes, settlement attempts    | `AutonomyWorkflowStore`     |
| Escrow and finalized transfers                             | Solana marketplace accounts |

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
- `POST /api/autonomy/v1/campaigns`
- `GET /api/autonomy/v1/campaigns/{campaign_id}`
- `POST /api/autonomy/v1/captures/sessions`
- `GET /api/autonomy/v1/captures/sessions/{session_id}`
- `PUT /api/autonomy/v1/captures/sessions/{session_id}/chunks/{chunk_id}`
- `POST /api/autonomy/v1/captures/sessions/{session_id}/complete`

The upload boundary accepts out-of-order chunks, rejects overlapping sequence ranges, verifies SHA-256 and declared size, and replays identical retries. Completion requires the declared chunk count and contiguous sequence ranges.

`EnterpriseStore.publish_capture_tile` is the processing handoff. It requires exact session and chunk lineage, publishes through `WorldGraphStore`, grants the tenant access to the resulting tile, and remains safe to retry after partial failure.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_enterprise_api tests.autonomy.test_enterprise_api_cli tests.autonomy.test_ingestion_store
.\.venv\Scripts\ruff.exe format --check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\ruff.exe check qvet_autonomy\api tests\autonomy\test_enterprise_api.py tests\autonomy\test_enterprise_api_cli.py tests\autonomy\test_ingestion_store.py
.\.venv\Scripts\mypy.exe --strict --follow-imports=silent qvet_autonomy\api
```

TLS, network access control, and rate limiting belong at the deployment ingress. Settlement submission stays with the marketplace client; reconciliation reads chain state and never holds a signer.
