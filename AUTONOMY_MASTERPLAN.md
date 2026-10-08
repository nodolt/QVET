# QVET Autonomy Masterplan

Status: canonical product and engineering context for the QVET Autonomy track.

This document defines what QVET Autonomy is, what it is not, what may be reused from the existing repository, and the architecture engineering implementations must preserve.

## 1. Company direction

QVET is pivoting toward B2B environment intelligence for autonomous mobility.

The product thesis:

> QVET builds a continuously updated environment-intelligence network for autonomous vehicles and delivery robots. Compact vehicle-mounted 76-81 GHz FMCW RF hardware observes the physical world as ordinary vehicles move. QVET Cloud converts those observations into fresh road geometry, environmental change data, behavior patterns, pedestrian movement intelligence, parking and stopping patterns, and machine-ready WorldGraph products. Autonomous-driving companies, robotaxi operators, mapping providers, robotics companies, and public transport authorities buy access to the data. Solana powers the economic layer: customer-funded mapping missions, contributor and fleet payouts, gamification rewards, and machine-to-machine data payments.

The strongest short description:

> Hivemapper-like distribution economics for autonomous-machine environment intelligence, using QVET RF/mmWave sensing rather than a street-imagery-first product.

This comparison is conceptual only. QVET must not copy another network's technical architecture or tokenomics.

## 2. Primary customers

Priority order:

1. Autonomous-driving developers and robotaxi operators entering or expanding in cities.
2. Autonomous delivery-robot companies.
3. Ride-hailing and fleet operators that can both contribute data and consume autonomy intelligence.
4. Automotive and autonomy map providers.
5. Simulation, validation, and Physical AI dataset companies.
6. Public transport authorities preparing autonomous buses, shuttles, trams, or trolleybuses.
7. Logistics fleets and OEM partners where the same environment data has commercial value.

## 3. Core customer problem

Autonomous systems do not only need static maps.

They need fresh local knowledge of:

- road and lane geometry;
- curbs, barriers, entrances, stopping areas, and parking behavior;
- where human drivers actually stop, accelerate, decelerate, turn, merge, yield, and change lanes;
- recurring trajectory patterns through difficult geometry;
- pickup and drop-off behavior;
- pedestrian crossing locations and movement patterns;
- delivery-robot relevant pedestrian paths and curb interactions;
- construction, closures, moved barriers, changed geometry, and temporary obstacles;
- temporal patterns and local edge cases;
- how recently each part of the world has been observed.

Entering a new city is expensive because an autonomy company must learn the local environment before it can operate confidently. QVET's long-term wedge is to have a city already observed, structured, and continuously refreshed before the customer's own fleet is deployed at scale.

## 4. QVET Mobile hardware assumptions

QVET Mobile is one compact external vehicle device.

Current design direction:

- roof-mounted;
- no separate edge-compute box;
- no required host-vehicle CAN integration;
- no required user's phone connection;
- rechargeable battery;
- wireless cellular upload;
- GNSS and IMU for pose/time support;
- 76-81 GHz FMCW radar is the native sensing technology;
- exact radar count, antenna layout, range, battery life, and production SKU are not frozen;
- device performs only mandatory sensor-level processing and buffering;
- environment understanding happens in QVET Cloud.

Do not implement product logic that assumes a specific unvalidated claim such as 300 m guaranteed range, 360 degree coverage from one sensor, one-year battery life, or a final production enclosure.

The device may perform low-level radar operations required by the radar SoC, such as ADC processing, range/Doppler/angle extraction, CFAR, timestamping, compression, and buffering. This is not the QVET intelligence layer.

## 5. Cloud-first intelligence invariant

The new QVET Mobile device is a sensing and upload endpoint.

The following belong in cloud or replayable server-side processing:

- radar clustering and object tracking when technically possible from uploaded observations;
- ego-motion and pose fusion;
- localization;
- static/dynamic separation;
- radar SLAM and landmark extraction;
- world reconstruction;
- trajectory analysis;
- behavioral event extraction;
- behavior aggregation;
- pedestrian pattern aggregation;
- parking/stopping intelligence;
- change detection;
- map freshness;
- WorldGraph generation;
- mission pricing;
- contributor reward scoring;
- customer APIs;
- Solana payments and settlement orchestration.

Never move cloud intelligence onto the device unless a later hardware requirement explicitly justifies it.

## 6. WorldGraph, not a photorealistic map

`QVET WorldGraph` is the canonical intelligence product.

Do not define WorldGraph as one giant 3D mesh.

WorldGraph is a versioned spatial-temporal model with several layers:

### Physical layer

- road boundaries;
- lane centerlines and lane envelopes;
- curbs;
- barriers;
- intersections;
- entrances;
- static radar landmarks;
- occupancy/free-space evidence;
- parking/stopping areas.

### Behavioral layer

- observed vehicle trajectories;
- turn-path distributions;
- stopping distributions;
- acceleration and deceleration profiles;
- merge and lane-change patterns;
- yield/hesitation patterns;
- pickup/drop-off patterns;
- parking entry/exit patterns.

### Pedestrian and robotics layer

- crossing trajectories;
- recurring crossing zones;
- sidewalk/path observations where sensor geometry supports them;
- curb interaction patterns;
- delivery-robot relevant path constraints.

### Dynamic/change layer

- construction;
- closures;
- moved barriers;
- changed road geometry;
- temporary obstructions;
- traffic state summaries;
- freshness and confidence.

### Commercial/coverage layer

- tile freshness;
- customer demand;
- mission availability;
- observation density;
- quality score;
- data product version.

3D visualization may be generated from WorldGraph, but visualization is not the canonical data model.

## 7. Existing repository assets to preserve and reuse

The current repository already contains substantial reusable work:

- 77 GHz radar point model;
- TI TLV, serial, UDP, Classical CAN, and CAN-FD ingest;
- bounded radar ingest;
- deterministic DBSCAN;
- CV and CTRV EKF tracking;
- synthetic adverse-weather radar generation;
- radar calibration utilities;
- `qvet.radar_frame.v1.json`;
- `qvet.track.v1.json`;
- strict TypeScript web stack;
- Three.js visualization;
- Anchor workspace;
- `@solana/kit`;
- SPL token handling;
- wallet integration;
- deterministic test infrastructure.

Do not delete these merely because their current directory names are traffic-oriented.

## 8. Existing modules that are traffic-track specific

These are not part of QVET Autonomy unless explicitly adapted behind a separate interface:

- signal phases;
- NEMA dual-ring logic;
- NTCIP;
- cabinet GPIO and BIU;
- MMU interlocks;
- minimum-green/yellow/all-red safety;
- green-wave signal progression;
- intersection max-pressure;
- SUMO signal-control demo;
- municipal corridor state commitments;
- traffic-light watchdog semantics.

Autonomy code must not import them.

## 9. Repository strategy

Near-term additive layout:

```text
qvet/
  qvet_demo/                         # preserve QVET Traffic
  qvet_autonomy/
    contracts/
    ingest/
    perception/
    localization/
    world/
    behavior/
    freshness/
    missions/
    rewards/
    replay/
    api/
    cli/

  schemas/
    qvet.radar_frame.v1.json         # existing
    qvet.track.v1.json               # existing
    autonomy/
      qvet.mobile_pose.v1.json
      qvet.observation_chunk.v1.json
      qvet.world_tile.v1.json
      qvet.behavior_event.v1.json
      qvet.behavior_aggregate.v1.json
      qvet.mapping_mission.v1.json
      qvet.contribution.v1.json
      qvet.reward_quote.v1.json

  solana/
    programs/
      qvet_protocol/                 # existing traffic program
      qvet_marketplace/              # new payment program

  lib/
    solana/
      ...existing traffic clients...
      marketplace/
    autonomy/

  app/
    ...existing traffic console...
    autonomy/

  docs/
    autonomy/
```

Do not perform a risky extraction of shared radar code before the autonomy vertical slice works.

Phase 1 may call existing radar primitives through a narrow adapter.

After the new path is stable, extract truly generic radar code into:

```text
qvet_core/
  radar/
  geometry/
  time/
```

Both `qvet_demo` and `qvet_autonomy` may depend on `qvet_core`. Neither application may depend on the other application's semantics.

## 10. Runtime planes for QVET Autonomy

The architecture has five runtime planes.

### A. Capture plane

Hardware and capture/replay adapters.

Responsibilities:

- radar frame production;
- GNSS/IMU samples;
- timestamps;
- sequence numbers;
- health;
- local buffering;
- upload.

No environment intelligence.

### B. Ingest and perception plane

Cloud-side normalization and reconstruction primitives.

Responsibilities:

- schema validation;
- clock normalization;
- coordinate transforms;
- radar clustering/tracking;
- ego pose;
- static/dynamic separation;
- replay determinism.

### C. World intelligence plane

Responsibilities:

- spatial tiling;
- world versioning;
- stable feature extraction;
- behavior inference;
- aggregation;
- freshness;
- change detection;
- WorldGraph.

### D. Marketplace and Solana economic plane

Responsibilities:

- customer campaign budgets;
- mapping missions;
- reward quotes;
- contribution scoring results;
- USDC escrow/payout;
- fee sponsorship;
- reward reconciliation;
- x402/MPP paid data access;
- gamification integration.

Solana is primarily money infrastructure for QVET Autonomy.

### E. Distribution plane

Responsibilities:

- enterprise API;
- SDKs;
- web visualization;
- map/robotics exports;
- customer downloads;
- paid machine endpoints;
- operator/contributor app surfaces.

## 11. Solana product thesis

For Autonomy:

> If money is moving, strongly consider Solana. If high-volume physical-world data is moving, keep it off-chain unless there is a specific financial reason to put something on-chain.

Primary Solana roles:

- customer-funded campaign escrow;
- stablecoin mission budgets;
- contributor and fleet payouts;
- fee-sponsored user transactions;
- gamified monetary rewards;
- referral and competition reward pools;
- machine-to-machine paid WorldGraph queries;
- later recurring B2B billing.

Not the primary Solana roles:

- storing radar point clouds;
- storing WorldGraph;
- running SLAM;
- proving every physical observation;
- hardware identity as the product thesis;
- putting every XP change on-chain.

Use USDC or another explicitly allowlisted stablecoin for money. Do not create a speculative QVET token for the MVP. Keep XP, levels, streaks, and most achievements off-chain.

## 12. Data architecture principles

1. Raw capture is immutable once accepted.
2. Derived data is reproducible from raw capture plus versioned pipeline/model configuration.
3. Every derived artifact carries lineage.
4. All boundary contracts are versioned.
5. Units are SI unless a schema explicitly says otherwise.
6. Timestamps are explicit and unambiguous.
7. Coordinate frame is explicit in every spatial boundary.
8. Missing values are not encoded as zero.
9. Quality and uncertainty travel with the data.
10. No application silently changes the meaning of an existing schema version.

## 13. Storage format strategy

Recommended roles:

- MCAP: replayable heterogeneous sensor sessions and engineering fixtures.
- Protobuf: high-rate internal device/cloud and service messages where binary efficiency matters.
- Parquet or GeoParquet: analytical datasets and customer bulk exports.
- PostgreSQL/PostGIS: canonical product metadata, missions, spatial metadata, versions, and business state.
- Object storage: immutable raw/derived large artifacts.
- Columnar analytics store such as ClickHouse: optional when trajectory/event scale requires it.
- H3: coverage, freshness, mission pricing, and analytics partitioning.
- NDS.Live export adapter: future automotive map delivery compatibility.
- ASAM OpenDRIVE export: simulation/static road-network interchange.

No database choice is sacred. Preserve interfaces so infrastructure can be replaced.

## 14. Product API strategy

External APIs should expose stable semantic products, not internal pipeline implementation.

Examples:

```text
GET /v1/world/tiles/{tile_id}
GET /v1/world/tiles/{tile_id}/changes?since_version=...
GET /v1/behavior/segments/{segment_id}
GET /v1/coverage/tiles/{tile_id}
GET /v1/missions
POST /v1/contributions
GET /v1/settlements/{id}
```

Machine-paid endpoints may later be protected by x402 V2 or MPP.

## 15. Privacy and safety

QVET Autonomy must not build a driver-surveillance product.

Default principles:

- no face recognition;
- no license-plate identity product;
- no personal driver behavior profile for sale;
- behavior products aggregate trajectories by road segment, time, conditions, and confidence;
- pseudonymous contributor/device IDs are separated from customer datasets;
- raw capture retention is bounded and configurable;
- customer outputs contain the minimum data required for the product;
- security events and payment actions are auditable.

Radar reduces image-related privacy risk but does not eliminate privacy obligations. High-resolution trajectories can still be sensitive.

## 16. Engineering quality bar

Every new subsystem must have:

- typed public interfaces;
- explicit schemas;
- deterministic fixtures;
- unit tests;
- integration tests for boundary behavior;
- structured logs;
- observable metrics;
- timeouts;
- backpressure or bounded queues;
- idempotency for retried external operations;
- no secret material in source control;
- no production dependency on public Solana RPC;
- no unbounded in-memory growth;
- no silent data loss;
- no hidden fallback from real to synthetic data without visible provenance.

## 17. Status language

Engineering documentation and interface contracts must distinguish:

- `implemented`;
- `tested`;
- `simulated`;
- `prototype`;
- `planned`;
- `target`.

Do not claim production AV deployment, automotive certification, full HD-map equivalence, 300 m guaranteed range, city-scale live data, or enterprise customers unless repository evidence supports those claims.

## 18. End-to-end autonomy vertical slice

The strongest first end-to-end autonomy demo is:

```text
recorded or synthetic mobile radar + pose session
  -> replay
  -> cloud-side tracks
  -> world tile update
  -> behavior event extraction
  -> freshness score
  -> customer-funded mapping mission
  -> new contribution updates the tile
  -> reward calculated
  -> USDC settlement on Solana devnet/local validator
  -> optional x402 paid tile query
```

One complete vertical slice is more valuable than many disconnected modules.

## 19. Non-goals for the first autonomy milestone

Do not build:

- production automotive safety control;
- steering/braking actuation;
- a full self-driving stack;
- a photorealistic global 3D twin;
- a custom blockchain;
- a speculative token economy;
- production-grade contributor KYC inside the core repo;
- every map standard at once;
- a new hardware firmware stack unless required for a fixture.

Build the data network and economic loop first.
