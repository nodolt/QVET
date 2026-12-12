# QVET Autonomy Data Contracts

Status: implementation guide aligned with the Python contracts and JSON Schemas under `schemas/autonomy/`.

## 1. Contract rules

Every contract must have:

- stable schema name;
- integer version;
- explicit units;
- explicit timestamps;
- explicit coordinate frame;
- explicit quality/confidence;
- nullable semantics for unknown values;
- bounded arrays;
- deterministic fixtures;
- backward-compatibility policy.

Never reinterpret fields in an existing version.

## 2. Existing contracts to preserve

The repository already has:

- `qvet.radar_frame.v1.json`;
- `qvet.track.v1.json`.

Reuse them if their semantics match.

Do not put intersection IDs, signal phases, NTCIP fields, or municipal control fields into autonomy contracts.

## 3. MobilePoseV1

Purpose: pose and motion of the QVET Mobile device at a time.

```json
{
  "schema": "qvet.mobile_pose/1",
  "session_id": "sess_...",
  "seq": 101,
  "device_monotonic_ns": 123456789,
  "utc_ns": 1791388800000000000,
  "utc_uncertainty_ns": 1000000,
  "position": {
    "frame": "WGS84",
    "lat_deg": 43.238,
    "lon_deg": 76.945,
    "alt_m": 812.4
  },
  "orientation": {
    "frame": "ENU",
    "qx": 0.0,
    "qy": 0.0,
    "qz": 0.1,
    "qw": 0.995
  },
  "velocity_mps": [8.2, 0.1, 0.0],
  "position_covariance": [],
  "orientation_covariance": [],
  "source": "gnss_imu_fusion"
}
```

## 4. ObservationChunkV1

Purpose: upload unit from a QVET Mobile device or replay adapter.

Metadata:

- session ID;
- chunk ID;
- sequence range;
- time range;
- sensor config hash;
- firmware version;
- codec;
- checksum;
- payload.

The payload may contain:

- radar frames;
- pose samples;
- IMU samples;
- health samples.

The transport should not embed customer/business concepts.

## 5. MobileObservationV1

The optional `/qvet/lidar` channel uses [qvet.lidar_frame/1](../../schemas/autonomy/qvet.lidar_frame.v1.json). It carries an immutable sensor ID, increasing scan sequence, UTC scan timestamp and up to 1,024 XYZ returns in signed integer millimetres in `lidar_sensor`. Return offsets are signed integer nanoseconds in the preceding 150 ms. The worker rejects more than 32,768 returns per capture, out-of-bracket points, conflicting sensor IDs, and unauthenticated or uncalibrated LiDAR. Unknown LiDAR clock uncertainty is explicit and restricted to attributed research. A configured LiDAR that disappears is an error, not a silent downgrade. Legacy radar-only capture bytes and calibration commitments do not change.

Purpose: normalized cloud-side observation after time and pose alignment.

```json
{
  "schema": "qvet.mobile_observation/1",
  "session_id": "sess_...",
  "observation_id": "obs_...",
  "time_ns": 1791388800100000000,
  "pose_ref": "pose_...",
  "sensor_id": "radar_front",
  "coordinate_frame": "device_body",
  "radar_frame_ref": "rf_...",
  "quality": {
    "clock_confidence": 0.99,
    "pose_confidence": 0.96,
    "sensor_confidence": 0.94
  }
}
```

## 6. WorldFeatureV1

Purpose: one candidate or published physical-world entity.

Feature types may include:

- road_edge;
- curb;
- barrier;
- static_landmark;
- stop_zone;
- parking_zone;
- crossing_zone;
- entrance;
- free_space_boundary.

Core fields:

- feature ID;
- feature type;
- geometry;
- coordinate frame;
- first seen;
- last seen;
- observation count;
- confidence;
- status;
- source lineage.

## 7. DynamicTrackV1

Use existing `TrackV1` where possible.

Add autonomy-specific wrapper fields only if needed:

- global/local frame;
- pose uncertainty;
- segment association;
- actor class;
- classification confidence;
- source session.

Avoid duplicating the base track schema.

## 8. BehaviorEventV1

Purpose: a local event inferred from a trajectory.

```json
{
  "schema": "qvet.behavior_event/1",
  "event_id": "d9ed15f021c45665",
  "event_type": "STOP",
  "start_time_ns": 1791388800000000000,
  "end_time_ns": 1791388802300000000,
  "position_enu_m": [12.4, 81.2, 0.1],
  "confidence": 0.91,
  "metrics": {
    "peak_accel_mps2": -2.4,
    "speed_delta_mps": -7.9,
    "yaw_change_rad": 0.0,
    "duration_s": 2.3
  },
  "session_id": "session-...",
  "chunk_ids": ["session-...:chunk:000001"],
  "algorithm_version": "behavior-rules/1.0.0"
}
```

Event identifiers are deterministic SHA-256 prefixes derived from the source session,
event type, and start timestamp. Event records retain processing lineage but never include
driver identity, vehicle VIN, or network hardware addresses.

Event types start small and versioned.

Do not add a broad taxonomy before the demo needs it.

## 9. BehaviorAggregateV1

Purpose: B2B product representing recurring patterns.

Examples:

- turn path distribution;
- stop probability;
- acceleration percentile profile;
- braking percentile profile;
- pickup/drop-off probability;
- crossing probability;
- parking dwell distribution.

Aggregate by:

- road entity;
- spatial tile;
- time bucket;
- conditions;
- actor class.

Never expose a contributor identity.

## 10. WorldTileV1

Purpose: versioned customer-facing environment unit.

```json
{
  "schema": "qvet.world_tile/1",
  "tile_id": "h3:...",
  "version": 42,
  "parent_version": 41,
  "produced_at_ns": 1791388800000000000,
  "observation_window": {
    "from_ns": 1791302400000000000,
    "to_ns": 1791388800000000000
  },
  "layers": {
    "physical": {},
    "behavior": {},
    "pedestrian": {},
    "dynamic": {}
  },
  "freshness": {
    "score": 0.92,
    "latest_useful_observation_ns": 1791388700000000000
  },
  "quality": {
    "confidence": 0.94,
    "source_count": 12
  },
  "lineage": {}
}
```

## 11. ChangeSetV1

Purpose: efficient delta updates.

Fields:

- tile ID;
- from version;
- to version;
- added features;
- updated features;
- removed/superseded features;
- behavior aggregate changes;
- freshness change;
- reason codes.

Customers should be able to request deltas instead of re-downloading full tiles.

The persistent adapter stores complete immutable `WorldTileV1` payloads for each version. Consumers retrieve a current tile or an explicit historical version and compute deltas client-side.

## 12. CoverageCellV1

Purpose: marketplace/freshness representation, typically keyed by H3.

Fields:

- H3 index;
- last useful observation;
- observation count;
- source diversity;
- quality;
- uncertainty;
- freshness;
- customer demand;
- mission multiplier;
- active mission IDs.

Coverage is not the canonical lane/road geometry model.

## 13. MappingMissionV1

```json
{
  "schema": "qvet.mapping_mission/1",
  "mission_id": "86a4840cded3300f86a4840cded3300f",
  "campaign_id": "campaign-qvet-autonomy-demo",
  "target_h3_cells": ["tile:enu:41.715100:44.827100"],
  "valid_from_ns": 1800000000000000000,
  "valid_until_ns": 1802592000000000000,
  "minimum_quality": 0.8,
  "currency": "USDC",
  "budget_atomic": 50000000,
  "max_bounty_atomic": 2500000,
  "status": "OPEN",
  "created_at_ns": 1799913600000000000
}
```

Mission identifiers use the first 32 lowercase hexadecimal characters of SHA-256 over
the schema namespace, a null separator, and canonical JSON for every mission-defining
field. JSON money fields use positive integer atomic units within both the JavaScript
safe-integer range and the unsigned 64-bit range.

## 14. ContributionV1

Purpose: records an off-chain contribution eligible for scoring.

Fields:

- contribution ID;
- mission ID;
- session/chunk refs;
- covered cells;
- quality metrics;
- information gain;
- freshness gain;
- score version;
- status.

Statuses:

- received;
- scored;
- eligible;
- rejected;
- settled.

The reason for rejection must be recorded.

## 15. RewardQuoteV1

Purpose: deterministic off-chain reward calculation result.

```json
{
  "schema": "qvet.reward_quote/1",
  "reward_quote_id": "ea777638f2090e03ea777638f2090e03",
  "contribution_id": "a2344004745a1cefa2344004745a1cef",
  "mission_id": "86a4840cded3300f86a4840cded3300f",
  "session_id": "session-3cd8859c9491127a",
  "chunk_ids": ["session-3cd8859c9491127a:chunk:000000"],
  "currency": "USDC",
  "coverage_score": 1.0,
  "freshness_multiplier": 1.25,
  "quality_score": 0.94,
  "amount_atomic": 1840000,
  "pricing_version": "reward/1.0.0",
  "created_at_ns": 1800000010000000000,
  "expires_at_ns": 1800003610000000000
}
```

Contribution identifiers bind the session and ordered chunk list. Reward identifiers
bind the contribution, mission, amount, pricing factors, pricing version, and validity
times. Factor values use exact decimal representations before atomic bounty
multiplication. Final approved JSON amounts remain positive safe integers. Solana
instruction encoding retains unsigned 64-bit accounting.

## 16. SettlementReceiptV1

Purpose: bridge off-chain reward calculation and Solana settlement.

Fields:

- settlement ID;
- contribution ID;
- campaign ID;
- mission ID;
- recipient wallet;
- mint address;
- amount atomic;
- network;
- transaction signature;
- confirmation status;
- submitted-at;
- confirmed-at;
- idempotency key.

A settlement ID can pay at most once. Receipts require positive JSON-safe atomic amounts
that also fit the Solana program's unsigned 64-bit fields. A mock receipt proves local
idempotency and serialization only; it does not prove an on-chain transfer.

## 17. API versioning

Public API:

- `/v1/...`.

Schema version and HTTP API version are related but independent.

Do not force a new HTTP API version for an additive optional field if compatibility is preserved.

## 18. Protobuf vs JSON

Rule:

- high-rate sensor wire contracts: Protobuf is preferred once performance work begins;
- external web/customer contracts: JSON/OpenAPI/JSON Schema;
- raw replay container: MCAP;
- bulk analytics: Parquet/GeoParquet.

Do not maintain two hand-written canonical definitions of the same high-rate message. Generate language bindings from the canonical source.

## 19. Golden fixtures

For each contract:

- minimal valid fixture;
- realistic valid fixture;
- malformed fixture;
- backward-compatibility fixture.

For cross-language contracts, verify Python and TypeScript agree on field meaning and units.

## 20. Coordinate and unit rules

Default:

- meters;
- meters/second;
- radians internally;
- nanoseconds for high-resolution timestamps;
- WGS84 latitude/longitude only at global boundary;
- local ENU or equivalent Cartesian frame for geometric computation.

Every angle field says degrees or radians in its name or schema documentation.

Every timestamp says its clock/time domain.

### Recorded short-horizon motion

The optional `capture_dataset` field `research_motion` contains short-horizon signed Boreas-RT research estimates on radar scan-completion and LiDAR sweep timestamps. The recorded DMU41 sensor defines `device_body`; its calibrated transform to the vehicle reference origin is pinned in the signed calibration. Native sample timestamps retain integer nanoseconds. Radar chirp flags do not supply per-return range rate. The worker uses one published INS pose to initialize a local ENU displacement and velocity, and does not use later INS poses as estimator input. Radar and LiDAR set query epochs, not motion corrections. The mapped geometry remains INS-assisted. Missing initial pose, IMU gaps over 40 ms or the three-second horizon produce null motion; covariance remains unknown. This research field does not change paid admission or operational capture contracts.
