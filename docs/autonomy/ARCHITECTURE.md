# QVET Autonomy Architecture

This document is the technical architecture for the new autonomous-mobility track.

## 1. Architectural objective

QVET Autonomy must turn mobile RF observations into continuously updated environment intelligence while preserving a clean boundary between:

- sensor capture;
- cloud perception;
- world modeling;
- behavior intelligence;
- marketplace economics;
- customer distribution.

The system must remain replayable, testable, idempotent, cloud-portable, and independent from the legacy traffic-controller runtime.

## 2. Reference data flow

```text
QVET Mobile
  76-81 GHz FMCW radar
  GNSS
  IMU
  device health
       |
       | ObservationChunkV1
       v
Ingest Gateway
       |
       +--> immutable raw capture store
       |
       +--> durable processing event
                 |
                 v
        Session Normalizer
                 |
                 v
        Pose / time alignment
                 |
                 v
      Radar perception pipeline
       cluster / track / quality
                 |
                 v
        Static-dynamic split
                 |
        +--------+---------+
        |                  |
        v                  v
 World Reconstruction   Behavior Extraction
        |                  |
        +--------+---------+
                 |
                 v
            WorldGraph
                 |
     +-----------+------------+
     |           |            |
     v           v            v
 Customer API  Missions   Data products
     |           |            |
     |           v            |
     |      Reward Engine      |
     |           |             |
     |           v             |
     |        Solana           |
     |      USDC payouts       |
     |                         |
     +---- x402 / MPP ---------+
```

## 3. Capture plane

### Inputs

The first mobile capture contract should support:

- `RadarFrameV1` or a transport-efficient equivalent;
- GNSS position/velocity samples;
- IMU acceleration/angular velocity/orientation samples;
- monotonic device time;
- UTC/GNSS time when available;
- device/session sequence;
- sensor configuration hash;
- firmware version;
- health values;
- upload quality metadata.

### Device responsibilities

Allowed:

- radar SoC signal processing required to expose point/detection data;
- timestamping;
- buffering;
- compression;
- encryption in transit;
- retry;
- local health;
- energy scheduling.

Not allowed as a default architecture:

- QVET WorldGraph construction;
- behavior inference;
- contributor reward scoring;
- Solana program execution;
- cloud customer API logic;
- local route/mission optimization.

## 4. Upload protocol

Optimize for mobile networks and intermittent connectivity.

Requirements:

- chunked;
- resumable;
- idempotent;
- ordered per session;
- tolerant of late arrival;
- bounded;
- encrypted;
- able to detect corruption.

Recommended message hierarchy:

```text
CaptureSession
  -> ObservationChunk[0]
  -> ObservationChunk[1]
  -> ...
```

Each chunk includes:

- `session_id`;
- `chunk_id`;
- `sequence_start`;
- `sequence_end`;
- `capture_time_start`;
- `capture_time_end`;
- `codec`;
- `uncompressed_size`;
- `compressed_size`;
- `crc32c` or cryptographic object checksum;
- payload.

For the initial deployment, HTTPS batch upload is sufficient. Do not build a custom transport protocol unless evidence requires it.

## 5. Raw capture persistence

Raw accepted capture is immutable.

Recommended engineering artifact: MCAP.

Why:

- multiple timestamped channels;
- radar, GNSS, IMU, and metadata in one file;
- schema-aware;
- efficient indexed replay;
- recoverable append-oriented design;
- widely used in robotics.

A session may be stored as:

- original upload chunks;
- canonical MCAP conversion;
- immutable metadata manifest.

Never overwrite raw capture to "fix" processing. Create a new derived version.

## 6. Processing pipeline

### Stage 1: validation

Reject or quarantine:

- malformed schema versions;
- impossible timestamp order;
- non-finite coordinates;
- unreasonable radar ranges;
- invalid sequence regressions;
- corrupted payloads;
- impossible GNSS values;
- unsupported firmware/sensor configs.

### Stage 2: time alignment

Normalize all observations into:

- source monotonic time;
- UTC/GNSS time where available;
- session-relative time.

Track time uncertainty.

### Stage 3: coordinate transforms

Use explicit frames:

- `radar_sensor`;
- `device_body`;
- `vehicle_body` when known;
- local ENU world frame;
- WGS84 for global indexing.

Transforms are data, not hidden constants.

### Stage 4: radar perception

Reuse proven existing primitives where appropriate:

- clutter filters;
- DBSCAN;
- CV/CTRV EKF;
- track confidence;
- adverse-weather fixtures.

New autonomy code should call reusable radar logic through an adapter and must not import traffic signal semantics.

### Stage 5: ego-motion

Fuse:

- GNSS;
- IMU;
- radar ego-motion/odometry where implemented.

Output includes covariance/uncertainty.

### Stage 6: static/dynamic separation

Classify observations by persistence and motion:

- static landmarks;
- road/infrastructure candidates;
- dynamic vehicle/VRU tracks;
- uncertain.

Do not overclaim semantic class when radar-only evidence is insufficient.

### Stage 7: world update

Update spatial tiles with:

- geometry evidence;
- stable landmark evidence;
- occupancy/free-space evidence;
- dynamic change candidates;
- freshness metadata.

### Stage 8: behavior extraction

Infer events from tracks/trajectories:

- stop;
- accelerate;
- decelerate;
- turn;
- merge;
- lane change;
- yield/hesitate;
- parking entry;
- parking exit;
- pickup/drop-off candidate;
- pedestrian crossing candidate.

Every event has:

- time;
- spatial reference;
- confidence;
- source count;
- algorithm version.

### Stage 9: aggregation

Customer products should usually receive aggregates, not raw contributor trajectories.

Examples:

- turn trajectory distribution;
- percentile braking profile;
- stop heatmap;
- pickup/drop-off probability;
- crossing probability by time bucket;
- parking occupancy pattern.

## 7. WorldGraph storage model

Use a two-level spatial model.

### Coverage/index layer

Use H3 for:

- freshness;
- coverage;
- mission pricing;
- contributor progress;
- dashboards;
- aggregate demand.

H3 is not the road geometry model.

### Road/world layer

Represent actual world entities separately:

- road segment;
- lane;
- curb;
- crossing;
- stop zone;
- parking zone;
- landmark;
- dynamic change.

Entities have stable IDs and versions.

### Tile version

Each `WorldTileV1` has:

- tile ID;
- world version;
- produced-at;
- source observation window;
- pipeline version;
- geometry version;
- behavior version;
- freshness;
- confidence;
- supersedes version.

No in-place semantic mutation.

### Current persistent adapter

`qvet_autonomy.world.WorldGraphStore` persists immutable `WorldTileV1` versions in SQLite. An immediate write transaction publishes each new version, updates the latest-version pointer, records session and chunk lineage, and updates an RTree index atomically.

The adapter:

- assigns sequential tile versions and explicit parent versions;
- fuses matching stable feature IDs while preserving observation counts and lineage;
- keeps prior versions queryable;
- rejects partial lineage reuse and altered payloads that reuse source IDs;
- supports optimistic parent-version checks for concurrent publishers;
- returns only latest versions from geographic coverage queries.

The coverage API supports origin lookup and feature-envelope intersection. The latter indexes WGS84 bounds of published local ENU geometry for canonical capture-worker tiles. Split envelopes at the antimeridian and recheck RTree candidates against the stored double-precision bounds. This is a tile-level discovery query, not a geometry clip, a surveyed footprint, or proof of drivable coverage.

### Current enterprise boundary

`qvet_autonomy.api` is the versioned customer and device boundary. It keeps domain behavior in the existing stores:

- `EnterpriseStore` owns tenants, hashed API keys, roles, scopes, entitlements, devices, capture sessions, chunk manifests, processing leases, and dataset access;
- `WorldGraphStore` remains the only WorldGraph version owner;
- `AutonomyWorkflowStore` remains the only campaign and settlement workflow owner;
- immutable accepted chunk contracts live below `QVET_CAPTURE_ROOT`;
- The capture worker validates accepted chunks, applies calibrated transforms, and builds landmarks and ego-vehicle outputs. It publishes tenant-scoped tiles and persists each capture dataset and entitlement together.

Each subsystem retains a dedicated transaction owner across three SQLite stores. Enterprise publication uses a fenced lease and deterministic WorldGraph replay to recover across store commits. The workflow store binds mission coverage and the dataset digest to the reward quote. See [Enterprise API](ENTERPRISE_API.md) for the single-host worker, export, and settlement verification boundaries.

## 8. Storage boundaries

Recommended logical stores:

### Object store

- raw chunks;
- MCAP sessions;
- large derived artifacts;
- Parquet/GeoParquet exports.

### PostgreSQL/PostGIS

- sessions;
- devices/contributors as business records;
- campaigns;
- missions;
- spatial entities;
- world versions;
- customer entitlements;
- settlement metadata.

### Analytical store

Only introduce a dedicated columnar engine when load requires it.

Candidate:

- ClickHouse for trajectories/events/large aggregates.

Do not require it for the first vertical slice.

### Cache

Use a cache only for measured hot paths. Do not make cache state canonical.

## 9. Eventing

Production target:

- durable event bus between ingest and long-running processing;
- at-least-once delivery;
- idempotent consumers.

Local development:

- in-process dispatcher or lightweight queue is acceptable if the interface is preserved.

Events should include:

- event ID;
- entity ID;
- schema version;
- produced-at;
- trace ID;
- causation ID.

## 10. Service boundaries

Suggested packages, not mandatory microservices:

```text
qvet_autonomy/
  contracts/
  ingest/
  localization/
  perception/
  world/
  behavior/
  freshness/
  missions/
  rewards/
  replay/
  api/
  cli/
```

Start as a modular monolith.

Do not create distributed microservices before load or team structure requires them.

Strong internal boundaries are more important than network boundaries.

## 11. Distribution formats

Internal:

- Protobuf for high-rate binary transport;
- Python typed models for processing;
- generated TypeScript where needed.

Engineering replay:

- MCAP.

Bulk analytics:

- Parquet/GeoParquet.

External simple geospatial access:

- JSON/GeoJSON.

Automotive compatibility roadmap:

- NDS.Live export adapter;
- ASAM OpenDRIVE export for simulation/static road descriptions.

Robotics compatibility roadmap:

- ROS 2 bridge for point cloud, odometry, map/path-like outputs where commercially useful.

Never make one external standard the canonical internal model.

## 12. Data lineage

Every derived artifact must answer:

- Which capture sessions produced this?
- Which chunk IDs?
- Which pipeline version?
- Which model version?
- Which calibration/config?
- Which world version did it read?
- Which world version did it produce?

A recommended lineage object:

```json
{
  "pipeline_version": "autonomy/0.1.0",
  "input_session_ids": ["..."],
  "input_chunk_ids": ["..."],
  "algorithm_versions": {
    "tracking": "ekf/2",
    "behavior": "behavior-rules/1"
  },
  "world_parent_version": 41
}
```

## 13. Freshness model

Freshness is a product feature, not a timestamp column.

A tile freshness score may combine:

- time since latest useful observation;
- recent observation count;
- source diversity;
- quality;
- disagreement/uncertainty;
- customer requested freshness SLA;
- change probability.

Keep the formula off-chain and version it.

## 14. Mission engine

A mission is a customer-funded request for useful coverage.

Mission input:

- target H3 cells or road entities;
- time window;
- data requirements;
- minimum quality;
- reward budget;
- max reward per contribution;
- optional conditions such as nighttime or weather.

Mission output:

- eligibility;
- reward quote;
- completion state;
- settlement state.

Drivers should not need to manually choose every micro-task. Assignment/routing can become smarter later.

### Implemented workflow state

`qvet_autonomy/workflow/` provides durable transactional persistence for campaigns, missions, contribution lineage, reward quotes, live settlement attempts, reconciliation leases, structured settlement events, and receipts. It uses immediate write transactions for allocation and settlement, rejects conflicting idempotency keys, reserves pending campaign budget, and updates receipt state with campaign accounting atomically.

`run-workflow` executes the canonical MCAP-to-WorldGraph-to-reward path and persists the result. `workflow-status` reads that state without replaying the sensor pipeline. `reconcile-settlements` verifies one bounded batch of submitted transactions without signer access. Tenant isolation and credential authorization are enforced separately by `EnterpriseStore` in `qvet_autonomy/api/`.

The [guarded ray and blind resurvey flow](ray-evidence-flow.html) is separate
from reward qualification. It delivers a pinned shadow result or an unfunded
draft when evidence is insufficient. Only the isolated fixture opens a
verification mission; it does not reserve funds, create a quote or settle.

## 15. Reliability

### Ingest

- retry-safe;
- idempotency keys;
- checksums;
- bounded maximum chunk size;
- reject decompression bombs;
- rate limits.

### Processing

- deterministic replay where possible;
- checkpoint long jobs;
- explicit failed/dead-letter state;
- no silent skip.

### World updates

- optimistic/versioned writes;
- no lost updates;
- conflict metrics;
- atomic publish of a new tile version.

### Payments

- settlement idempotency;
- never trust frontend success;
- reconcile chain state;
- no float money math.

## 16. Observability

Use structured logs.

Every request/job should carry:

- `trace_id`;
- `session_id` where applicable;
- `chunk_id` where applicable;
- `tile_id` where applicable;
- `mission_id` where applicable;
- `settlement_id` where applicable.

Track:

- ingest throughput;
- upload failures;
- processing latency;
- queue depth;
- dropped/rejected frames;
- tracking quality;
- tile build latency;
- change-detection counts;
- mission conversion;
- payout success rate;
- Solana confirmation latency;
- RPC error rate.

OpenTelemetry-compatible tracing is preferred.

## 17. Security boundaries

- validate all external data;
- never execute data supplied by devices;
- use least-privilege cloud credentials;
- separate treasury signer from application servers;
- no raw Solana private keys in frontend or repository;
- production signer behind a key-management interface;
- allowlist payment mints;
- rate-limit payout actions;
- idempotency before payout;
- audit treasury movements.

## 18. Development architecture

Keep the monorepo independently runnable.

A future local stack should support:

```text
sample capture
  -> local ingest
  -> local world processing
  -> local DB/object fixture
  -> web viewer
  -> local validator/devnet payment
```

One command should eventually bring up the demo environment.

Do not require paid cloud infrastructure to run tests.

## 19. What makes this architecture defensible

The moat is the integrated system:

- RF/mobile hardware distribution;
- replayable multi-sensor ingestion;
- radar-derived world reconstruction;
- behavior intelligence;
- continuously refreshed WorldGraph;
- coverage economics;
- customer-funded mission marketplace;
- Solana-native payments;
- distribution into AV/robotics formats and APIs.

No single library is the moat. The accumulated data, coverage, processing quality, behavior models, integrations, and marketplace liquidity are.
