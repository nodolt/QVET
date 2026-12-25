# Enterprise API

The enterprise API is the Python service that customers, contributors and operators use. This page owns its endpoints, permissions, stored state and delivery rules.

## Open the API reference

Use Python 3.12 with [the autonomy dependencies](../../requirements-autonomy.txt) and Node 22 with npm. The preview exports the application schema using disposable state. It binds only to loopback and serves the native Swagger UI without business routes. The first launch retrieves the pinned Swagger UI archive from the npm registry and checks its digest. No wallet, credential, validator or dataset is required.

Windows PowerShell

```powershell
.\.venv\Scripts\python.exe -B -m scripts.api_reference serve --open
```

Linux

```sh
.venv/bin/python -B -m scripts.api_reference serve --open
```

Open [the native view](http://127.0.0.1:8765/docs) or [the grouped reference](http://127.0.0.1:8765/reference). Stop with Ctrl+C. For a fully offline copy run the following from the activated environment with a fresh destination. Open `QVET-API-Reference.html` directly. The static reference includes internal links, parameters, response headers and schema definitions. It never executes requests.

```sh
python -m scripts.api_reference build ../qvet-reference
python -m scripts.api_reference verify ../qvet-reference
```

For `GET /api/autonomy/v1/corridor-purchases/{purchase_id}/artifact`, keep the original purchase URL. The buyer needs bearer authentication and `world:read`. The optional `PAYMENT-SIGNATURE` header carries the payment submission. A 402 describes required terms, a 202 asks for a later read of the same URL, and a 200 delivers GeoJSON with the original receipt. The reference lists the other response codes and exact header names.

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

### Collection advisories

- `GET /api/autonomy/v1/devices/{device_id}/health` requires `captures:read`. Device-scoped keys only read their device. Responses include the last published signed report, capture digest, sample timestamp, source class and reasons. A report older than 120 seconds or signed under a revoked key returns `HOLD`. Responses omit capture coordinates.
- `POST /api/autonomy/v1/missions/{mission_id}/collection-advice` requires `campaigns:read` and ownership of an active mapping mission. Send `byte_budget`, `spend_budget_atomic` and up to 256 `candidates` with an `opportunity_id`, `cell` (H3), `observed_at_ns` (decimal string), `expected_quality_bps` and `wire_bytes`. Responses include selected candidates, estimated costs, and reasons for exclusions. QVET clamps the request to the available campaign and mission budgets. Advice does not reserve funds, modify mission state or start an upload. The policy remains in shadow.

See the [collection intelligence guide](INTELLIGENCE.md) for bounded host upload, replay results and the pilot gate.

Issue credentials to an exclusive local file. The command refuses to overwrite an existing path and does not print the token:

```powershell
$env:QVET_AUTONOMY_STATE_DIR = '.tmp/autonomy-api'
python -m qvet_autonomy.api create-tenant tenant-a 'Tenant A'
python -m qvet_autonomy.api register-device tenant-a device-a
python -m qvet_autonomy.api issue-key tenant-a CONTRIBUTOR captures:read,captures:write device-a --output .tmp/device-a-key.json
```

Delete or transfer the credential file through the organization secret manager after enrollment. Do not commit it.

### Enrolled capture devices

Provision an Ed25519 signing key on the device. Obtain its public key and proof of possession out of band. The enrollment message is the UTF-8 prefix `qvet.device_enrollment/1`, one NUL byte, and canonical JSON with `tenant_id`, `device_id`, `key_epoch`, and `public_key`. Encode the public key and signature as base58. Start at epoch 1:

```powershell
python -m qvet_autonomy.api enroll-device-key tenant-a device-a 1 DEVICE_PUBLIC_KEY POSSESSION_SIGNATURE --source operational
python -m qvet_autonomy.api issue-key tenant-a CONTRIBUTOR captures:read,captures:write device-a --device-id device-a --output .tmp/device-a-enrolled.json
python -m qvet_autonomy.api revoke-device-key tenant-a device-a 1
```

Rotate by enrolling the next epoch and issuing a new device credential. The former credential no longer authenticates. A capture sealed before rotation or revocation remains verifiable with the historical public key; an unfinished former-epoch upload cannot complete. Operator-designated fixture identities remain distinct across epochs. Enrollment proves key possession, not hardware custody, sensor accuracy, or firmware authenticity.

An enrolled device includes a `signed_manifest` envelope on session creation, as defined by `schemas/autonomy/qvet.capture_manifest.v1.json`. The signature covers prefix `qvet.capture_manifest/1`, one NUL byte, then the canonical UTF-8 JSON of the manifest alone. Each chunk commitment hashes the canonical chunk contract with its two sequence fields and two capture timestamps encoded as decimal strings. All signed nanoseconds are decimal strings. The API accepts those strings on upload, including session creation and completion. The completion timestamp equals the signed last observation. Workers independently recheck the chunk commitments, decoded event bounds, and registered calibration. Identical retries preserve the original record; overlapping observation time or reused boot sequence is rejected.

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

The application also serves its contract at `GET /openapi.json`. This table comes from the application, including the scope each request needs.

<!-- generated:api-endpoints -->

| Area       | Request                                                                 | Required scope    |
| ---------- | ----------------------------------------------------------------------- | ----------------- |
| campaigns  | `POST /api/autonomy/v1/campaigns`                                       | `campaigns:write` |
| campaigns  | `GET /api/autonomy/v1/campaigns/{campaign_id}`                          | `campaigns:read`  |
| campaigns  | `POST /api/autonomy/v1/campaigns/{campaign_id}/missions`                | `campaigns:write` |
| campaigns  | `POST /api/autonomy/v1/missions/{mission_id}/collection-advice`         | `campaigns:read`  |
| campaigns  | `GET /api/autonomy/v1/missions/{mission_id}/coverage`                   | `campaigns:read`  |
| captures   | `POST /api/autonomy/v1/captures/sessions`                               | `captures:write`  |
| captures   | `GET /api/autonomy/v1/captures/sessions/{session_id}`                   | `captures:read`   |
| captures   | `PUT /api/autonomy/v1/captures/sessions/{session_id}/chunks/{chunk_id}` | `captures:write`  |
| captures   | `POST /api/autonomy/v1/captures/sessions/{session_id}/complete`         | `captures:write`  |
| captures   | `GET /api/autonomy/v1/devices/{device_id}/health`                       | `captures:read`   |
| corridors  | `GET /api/autonomy/v1/corridor-purchases/{purchase_id}/artifact`        | `world:read`      |
| corridors  | `GET /api/autonomy/v1/corridors/{release_id}/{version}`                 | `world:read`      |
| corridors  | `GET /api/autonomy/v1/corridors/{release_id}/{version}/artifact`        | `world:read`      |
| corridors  | `POST /api/autonomy/v1/corridors/{release_id}/{version}/purchase`       | `world:read`      |
| operations | `GET /health/live`                                                      | Public            |
| operations | `GET /health/ready`                                                     | Public            |
| world      | `GET /api/autonomy/v1/world/coverage`                                   | `world:read`      |
| world      | `GET /api/autonomy/v1/world/datasets/{session_id}`                      | `world:read`      |
| world      | `GET /api/autonomy/v1/world/tiles/{tile_id}`                            | `world:read`      |

<!-- /generated:api-endpoints -->

The upload boundary accepts out-of-order chunks, rejects overlapping sequence ranges, verifies SHA-256 and declared size, and replays identical retries. Completion requires the declared chunk count and contiguous sequence ranges.

Chunk PUT requests accept `Content-Type: application/json` with no content coding, `identity`, or a single `gzip` member. Send session creation and completion as plain JSON. The API limits both the HTTP body and expanded JSON to 8 MiB. The 4 MiB limit on the binary payload still applies. The server authenticates the writer before decompression and validates the same chunk commitment across encodings.

Unsupported or stacked chunk codings return HTTP 415 with `Accept-Encoding: gzip, identity`. A media type rejection omits this header. Invalid, truncated, concatenated or trailing gzip data returns HTTP 400. Exceeding either request size limit returns HTTP 413.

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

The [host capture command](HARDWARE_SOFTWARE_INTERFACE.md#signed-host-capture-pilot) prepares and queues signed MCAP using the same format. Recorded third-party radar with declared research provenance and `RAW_BENCH` uses a separate tenant tile namespace. The worker publishes repeat planar support from distinct scans, not Doppler-validated static landmarks. Research captures cannot qualify for rewards or publish paid corridor releases. Private research exports use two-coordinate CRS84 geometry and pin the provenance and artifact digest.

Workers decode and build outside a write transaction. The enterprise lease fences the short publication step. If a process stops after WorldGraph commits but before the enterprise transaction commits, replay verifies the candidate digest and binds the dataset to the first tile version containing that capture. Applying the same capture does not create a second tile version.

## Geographic coverage

### Bounded mapping requests

1. Inspect an entitled corridor release in the extent you plan to refresh. Use the same bounding box and freshness criteria for every version. The corridor consumer uses only Python's standard library from the source checkout.
2. With `campaigns:write`, submit `POST /api/autonomy/v1/campaigns/{campaign_id}/missions`. Send `mission_id`, 1 to 256 unique `target_h3_cells` at one resolution, `created_at_ns`, `valid_from_ns`, `valid_until_ns` (decimal strings), `minimum_quality_bps`, `budget_atomic`, and `max_bounty_atomic`. Retry with the same ID and terms. QVET rejects changed terms, allocations above the campaign budget, and requests from another tenant. This action records a bounded request; it does not fund escrow, authorize a contributor or submit a transaction.
3. With `campaigns:read`, check `GET /api/autonomy/v1/missions/{mission_id}/coverage?max_age_seconds=21600`. The sponsor receives target cells marked `MISSING`, `STALE` or `FRESH`, observation timestamps and quality for finalized coverage, and the remaining uncommitted atomic budget. A pending contribution does not count as coverage. The route does not disclose datasets or trajectories.
4. Retrieve the new immutable release after entitlement finalizes. Compare it with the earlier version using `scripts.corridor_consumer --compare-version`. Release landmarks are points and finalized mission cells are H3 areas, so their counts differ.

For an observation-only field trial, agree with the buyer on the route and cell/extent boundaries, maximum observation age, minimum accepted coverage, acceptable positional uncertainty, and price per accepted refresh before collecting. Record attempted visits, qualified and rejected visits by reason, delivery failures and recovery, and actual spending. Confirm collection and distribution rights and keep source-byte verification access-restricted. Set these thresholds from field data; synthetic replay cannot supply them.

`GET /api/autonomy/v1/world/coverage` requires `world:read`. The default `match=origin` retains the original origin search and requires ordered longitude bounds. Use `match=extent` to find the latest entitled tiles whose feature envelopes intersect a WGS84 bounding box. Extent searches accept `minLongitude > maxLongitude` for boxes that cross the antimeridian. Both modes include touching boundaries. Pagination uses tile ID order and counts only entitled matches.

Extent matching uses the vertices of published local ENU features, so an envelope can contain unobserved gaps. Older tile IDs without the capture-worker namespace lack a persisted ellipsoidal reference altitude and stay available through origin lookup. Tiles with no indexable geometry do not appear in extent results.

On first open, WorldGraph upgrades schema v1 to v2 and builds the latest-version extent index in one transaction. Stop old writers and take a consistent SQLite backup before upgrading a persistent database. Older binaries reject schema v2. Roll back by restoring the backup, not by changing the schema version in place.

## Dataset delivery and mission rewards

The dataset endpoint requires `world:read` in the capture tenant. Each response binds the per-capture dataset to the exact published tile version, not the latest tile. Validate against `schemas/autonomy/qvet.capture_dataset.v1.json` and verify `data_sha256` over canonical UTF-8 JSON for its `data` member. Input chunk IDs and payload digests use matching positions. The dataset contains static radar landmarks, GNSS ego trajectory, and rule-derived ego behavior. It does not contain independently tracked objects or human annotations. Nanosecond fields in the export use decimal strings. The tile ENU origin uses latitude and longitude rounded to six decimals and zero WGS84 ellipsoidal altitude. Ego behavior has its own ENU origin at the first WGS84 pose, recorded as `ego_behavior_origin_wgs84`. Tile IDs include a tenant namespace.

The sponsor registers a mission against its campaign and authorizes a distinct contributor tenant and payout public key. Sponsorship does not grant access to raw contributor data.

```powershell
python -m qvet_autonomy.api register-mission sponsor-a .tmp/mission.json
python -m qvet_autonomy.api authorize-capture-contributor sponsor-a mission-a tenant-a CONTRIBUTOR_PAYOUT_PUBLIC_KEY
python -m qvet_autonomy.api quote-capture tenant-a mission-a session-a
pnpm test:marketplace:local
```

The `capture-value/1` policy prices new coverage and useful revisits to mission cells. A cell contributes its landmark confidence in basis points less the prior accepted confidence, which decays linearly over 24 hours. Revisits under five minutes and gains below 1,000 basis points do not qualify. The atomic price is the bounty cap multiplied by summed eligible gain, divided by 10,000 and the number of mission cells, rounded down. Qualification enforces both mission and campaign budgets. Verified missions in a campaign share one H3 resolution so overlapping parent and child cells do not earn twice. Confidence is a processing score, not measured positional accuracy.

The workflow stores the exact manifest and dataset digests with the before/after inputs, and commits the decision to the quote ID. Approved quotes hold coverage and budget until expiry. Pending or confirmed chain attempts hold the reservation until reconciliation resolves them, even after expiry. Signers must reserve the attempt before submitting any transaction. Fixture rewards only enter local-validator settlement; unsigned captures do not qualify through the operator quote command.

Quoting does not sign or submit a transaction. The local-validator check uploads a synthetic MCAP through the authenticated API, retrieves its dataset, settles its issued quote against the marketplace program, rejects replay, then reconciles the same contribution from finalized RPC evidence. The test uses an ephemeral mint and local accounts. The receipt records the reconciliation observation time. The workflow audit event records the separate, estimated chain block time when the RPC returns it.

The workflow database commits new campaign ownership and financial terms together. Legacy operator assignments remain readable and migrate to authoritative ownership on an identical owner retry. A campaign already present without an owner is not claimable through the API; assign it through the operator CLI.

## Advisory corridor change evidence

`python -m scripts.corridor_consumer` accepts `--compare-version` and
`--survey-packet FILE` after setting `QVET_CORRIDOR_API_TOKEN`. Use the same
bounding box, `--as-of-ns`, and `--max-age-seconds` for the comparison. Both
versions and exact artifact SHA-256 digests must match the authenticated releases.
Each packet names a release, two sorted versions, two artifact digests, one
evidence source (`fixture` or `research`), selected same-resolution H3 cells,
and their pre-registered surveys. A survey supplies an evidence digest,
pseudonymous operator, device and independence group, observation time, local ENU
frame, compatible calibration commitment, visibility flag, registration error
and signed horizontal displacement in centimetres. Use a null displacement for
unobserved geometry. Register to the same baseline and match the same feature
before supplying pairs of surveys. The authorized offline evidence producer asserts the packet labels and visibility.

Positive, directionally consistent displacement yields `supported_change`.
Matched geometry inside the stability margin yields `observed_unchanged`.
Missing returns, occlusion, stale observations, incompatible calibration,
correlated observations or conflicting geometry yield
`insufficient_observation`; missing returns never imply removal. These are
heuristic advisory outcomes, not calibrated probabilities or navigation advice.
The report exposes evidence commitments and a reason, not operator or device
identities. Pass an earlier report with `--prior-change FILE --prior-sha256 HEX`
using a digest retained through a trusted channel. A new contrary supported
decision links the prior event through `supersedes`; it does not overwrite it or
prove the old observation was false at its original timestamp.

`--verification-terms FILE` takes a campaign ID, remaining atomic-unit budget,
deadline and per-cell estimates `[cost_atomic, resolution_bps, ready_at_ns]`.
It ranks unresolved cells by assumed information value per atomic unit and emits
bounded `MappingMissionV1` drafts. The draft discloses the target and collection
terms, not the prior change hypothesis. It does not open a mission, reserve
escrow, admit a contributor, or issue a reward. The existing workflow remains
authoritative for those actions. Suitable independently labeled field data,
buyer tolerances and evidence-producer admission are required before promoting
this offline workflow.

With `offline`, `--local-releases` and `--verification-terms`, add
`--shadow-selection` to compare the original `draft_missions` with a separate
`shadow_selection.draft_missions` list. Choose at most one list. Each alternative
uses the full budget ceiling independently. The comparison sums the supplied
resolution probabilities for distinct eligible cells (10,000 basis points per
expected resolution). It prefers lower planned spend on equal totals. Only
cells ready strictly before the deadline qualify. If `cap_hit` is true, use
`upper_bound_bps` to bound the remaining improvement. Planned spend and expected counts are estimates.

## Pinned corridor releases

An operator publishes a release from one to 32 exact WorldGraph tile versions. The owner needs an entitlement to every tile. The release stores a canonical manifest and its GeoJSON artifact in the enterprise database. Repeating the same publication returns the original version. Changing inputs, terms, or content requires a higher version under the same owner.

```powershell
python -m qvet_autonomy.api publish-corridor tenant-a corridor-a 1 --tile "$tileId@1" --policy private --source owned --rights-reference rights-record-a
python -m scripts.corridor_consumer https://enterprise.example corridor-a 1 44.80 41.70 44.85 41.75
python -m qvet_autonomy.api withdraw-corridor tenant-a corridor-a 1
```

Set `QVET_CORRIDOR_API_TOKEN` to the authenticated consumer's credential through your secret store. The reference client retrieves the manifest and artifact, checks pinned identity, byte count and SHA-256, then counts landmarks inside the supplied west/south/east/north bounds. A west value greater than east crosses the antimeridian.

Both `GET /api/autonomy/v1/corridors/{release_id}/{version}` and its `/artifact` subroute require `world:read` and an owner or paid entitlement. Unauthorized callers receive 404. GeoJSON stores longitude, latitude and WGS84 ellipsoidal altitude for static radar landmarks. The manifest specifies encoding precision, feature envelopes, observation times, input sessions and chunks, and the pinned tile digests. Confidence is a pipeline score; the export has no positional uncertainty or object tracks. An integrity mismatch returns 503 and never delivers the invalid bytes.

`private` publishes without a price. `commercial` requires publisher-owned, signed operational captures, recorded calibration, and an explicit rights reference in the release manifest. External research stays private. `local_test` accepts fixtures and a price for isolated local-validator checkout. Withdrawal stops new offers without removing owner access, outstanding purchase reconciliation, or paid delivery. Back up the enterprise database with SQLite's online backup API or with writers stopped; keep a matching WorldGraph backup to preserve the source versions as well.

For an entitled buyer, `python -m scripts.corridor_consumer ORIGIN RELEASE_ID VERSION WEST SOUTH EAST NORTH --as-of-ns REFERENCE_NS --max-age-seconds 21600 --min-confidence-bps 7500` verifies the pinned artifact and reports fresh, stale, and below-confidence landmark points. Set the buyer's API token through `QVET_CORRIDOR_API_TOKEN`. The result counts released points; several points can belong to one object.

### Local Solana checkout

Run `pnpm test:marketplace:local` for synthetic MCAP ingestion, contributor escrow payout and a separate buyer-to-merchant corridor purchase. The test uses a fresh validator, ephemeral SPL mint and temporary state. It verifies merchant and buyer token deltas, finality, artifact identity, geographic query results and repeat delivery. Contributor escrow and dataset sales do not share a payment ledger.

The enterprise CLI leaves checkout disabled unless all five `QVET_LOCAL_CHECKOUT_{RPC,GENESIS,MINT,MERCHANT,ORIGIN}` variables are set. Use literal loopback HTTP origins and a non-public genesis hash. The test harness configures these inputs programmatically. The checkout transport does not follow redirects or use proxy environment variables.

1. `POST /api/autonomy/v1/corridors/{release_id}/{version}/purchase` with `{"payer":"<buyer public key>"}` returns 402 and `PAYMENT-REQUIRED` for an eligible tenant and fixture release.
2. Sign a legacy transaction with the buyer as fee payer. Include only the exact six-decimal SPL `TransferChecked` between the canonical token accounts and the offered Solana memo. Send the x402 V2 payload as `PAYMENT-SIGNATURE` on the offered artifact URL.
3. On 202, poll the same URL with your bearer credential. On an uncertain submission, resend the identical signed bytes before expiry. The service pins the signature before submission and never substitutes a new signature for an unresolved attempt. An expired unsigned offer is replaceable. Expiry stops submission retries; it does not block reconciliation of an already-pinned signature.
4. After finality, the service returns the artifact and `PAYMENT-RESPONSE`. A retry or a request to the canonical artifact route returns the same bytes without paying again. If artifact delivery fails, restore the stored bytes and retry the original URL.

Run `python -m qvet_autonomy.api reconcile-corridor-purchases --limit 10` with the same `QVET_ENTERPRISE_DB` and local checkout settings as the API. Schedule it at a bounded interval. Workers lease unresolved purchases, read the pinned signature at finalized commitment, and compare exact buyer and merchant token deltas before granting access. They never submit a transaction. A worker backs off between checks; exhausted or inconclusive attempts enter `REVIEW` without revoking or charging an entitlement.

For `REVIEW`, retain the purchase and pinned signature, compare the transaction and token balances using an independent RPC read on the same genesis, and resolve the original intent before any new debit. The authenticated buyer still polls the original URL against the same signature. Restore missing or corrupt saved artifacts from a trusted backup; do not delete the finalized entitlement to retry delivery.

The route uses [x402 V2 Exact SVM](https://github.com/x402-foundation/x402/blob/main/specs/schemes/exact/scheme_exact_svm.md) headers and memo terms. The legacy buyer and sponsor profiles remain the defaults.

For the local hosted-signer test, the service injects a distinct `FeeSponsor` into `LocalCheckout` and the authenticated buyer requests `"sponsored": true` alongside its public `payer` address. The offer pins the buyer, fee payer, recent blockhash and last valid height. The buyer signs the exact legacy message with the sponsor in the fee-payer slot and leaves the sponsor signature empty. The message contains only the checked transfer and the offer memo. The service validates both, checks the fee, and atomically records the exact signed wire transaction, block height and reserved lamports in the existing purchase database before relay.

The fee budget is cumulative for that local genesis, sponsor and database. Do not treat it as a distributed or renewable spending allowance. A retry uses the stored signature and bytes while eligible; expiry stops relay without freeing the fee reservation or replacing the payment. A finalized execution error, conflicting evidence, or unsigned/unresolved attempt does not grant delivery. The reconciliation worker verifies finality and exact token deltas without a signer. Completed delivery reuses the original receipt; the receipt distinguishes the buyer from the actual fee payer.

#### Independent local x402 buyer

Run `pnpm test:marketplace:local --x402` with the [local validator prerequisites](RELEASE.md) and stable host Rust 1.95 or later. This opt-in test builds the locked `native/x402-buyer` binary separately from the API and Anchor programs. The harness uses a disposable six-decimal SPL mint and the actual local genesis. Keep port 8899 free. Use a new directory with `--evidence-dir` to retain the results.

The publisher supplies per-version summaries for the requested bounds. The buyer pins the eligible version, SHA-256, price, merchant, test mint and fee payer before signing. It posts the existing purchase request and gives the approved challenge to the upstream r402 0.22.0 HTTP and SVM clients. The clients handle the 402 exchange, transaction construction and buyer signature. The [offline consumer](../../scripts/corridor_consumer.py) checks the delivered bytes against the manifest and checks point times in the requested bounds at delivery. Summary selection relies on publisher metadata.

Only the test harness sets `FeeSponsor.profile` to `exact-svm-v0`. It leaves `feePayer` and `memo` in the exact SVM requirement and stores the buyer, relay height cap and release commitment in `extensions.qvet.info`. The sponsor uses the saved policy. The client chooses its blockhash. The service checks that hash on the pinned validator and enforces the offer's separate relay height cap. It recompiles the entire version-0 message with a compute limit of at most 30,000 units, a price of at most one microlamport per unit, the checked transfer and the exact memo. Address lookups, extra instructions, altered account permissions and a populated sponsor signature fail validation.

The sponsor simulates before signing and reserves at most 10,001 lamports in this test. Delivery requires the exact stored wire bytes, fee, finalized signature and both token deltas. The test interrupts the API after relay. Two readers poll the original URL without signing middleware. A second restart checks redelivery with neither signing key. The buyer independently reads the finalized transaction and checks its signers, memo and token movements. A negative control substitutes the previous buyer's genuine transaction and slot for the same release. See [compatibility and remaining limits](RESEARCH_REFERENCES.md#exact-svm-compatibility).

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest tests.autonomy.test_enterprise_api tests.autonomy.test_enterprise_api_cli tests.autonomy.test_ingestion_store tests.autonomy.test_capture_processing tests.autonomy.test_capture_rewards
.\.venv\Scripts\ruff.exe format --check qvet_autonomy\api tests\autonomy\test_capture_processing.py tests\autonomy\test_capture_rewards.py
.\.venv\Scripts\ruff.exe check qvet_autonomy\api tests\autonomy\test_capture_processing.py tests\autonomy\test_capture_rewards.py
.\.venv\Scripts\mypy.exe --strict --follow-imports=silent qvet_autonomy\api
```

Contributor settlement submission stays with the marketplace client; contributor reconciliation reads chain state and never holds a signer. The isolated corridor route requires the buyer's signature before either forwarding buyer-paid bytes or authorizing the narrow sponsor slot. The local sponsor must never hold treasury or settlement authority.
