# QVET Autonomy Implementation Roadmap

Goal: add the autonomy product to the existing QVET repo with minimum regression risk and maximum operator-facing coherence.

## Product boundary: versioned corridor data

The implemented release pins exact tile versions, exports static radar landmarks with lineage, and serves the manifest and verified bytes through the tenant API. An isolated Solana validator verifies a fixture sale, finalized delivery and repeat retrieval alongside the independent campaign payout flow. See [enterprise delivery](ENTERPRISE_API.md#pinned-corridor-releases).

1. **Establish repeat-visit accuracy.** The first Boreas candidate failed the held-out improvement gate. Benchmark a native registration candidate across independent corridors. Keep pose-only WorldGraph updates until an association policy passes terrain and calibration uncertainty, false matches, and late-observation tests.
2. **Validate a rights-cleared field release.** Verify capture calibration, positional uncertainty, coverage gaps, and downstream usefulness on a customer-relevant corridor before adding formats or independently tracked road-user content.
3. **Verify an interoperable payment rail.** Test upstream SVM clients, sponsor policy, and unknown-outcome recovery in an authorized environment. Keep real sales closed until those checks pass.
4. **Measure operations.** Benchmark varied geography and entitlements; instrument publication latency and payment recovery without logging customer locations or raw trajectories.

See [research references and decisions](RESEARCH_REFERENCES.md) for the comparison gates.

## Phase 0: Architecture and Boundary Specification

Deliver:

- autonomy specifications and masterplan;
- subsystem boundary and invariant definitions;
- non-breaking repository alignment.

Acceptance:

- unambiguous separation between QVET Traffic and QVET Autonomy;
- identification and mapping of reusable radar perception modules;
- Solana architecture defined as economic settlement layer for autonomy;
- zero regression in existing traffic test suites.

## Phase 1: autonomy package skeleton

Create:

```text
qvet_autonomy/
  __init__.py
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
```

Also:

```text
tests/autonomy/
schemas/autonomy/
docs/autonomy/
```

Requirements:

- no traffic-control imports except through explicitly documented reusable radar adapter;
- no database/network dependency required for unit tests;
- CLI exposes a clear autonomy namespace.

Suggested CLI:

```text
python -m qvet_autonomy.cli --help
```

Acceptance:

- import smoke tests;
- package boundary tests;
- current QVET traffic gates still pass.

## Phase 2: replayable mobile observation session

Build a deterministic sample session.

Inputs:

- existing radar synthetic generator or governed radar fixture;
- deterministic synthetic GNSS/IMU path.

Output:

- `ObservationChunkV1`;
- MCAP or equivalent canonical replay artifact;
- session manifest.

Command target:

```text
python -m qvet_autonomy.cli capture-fixture --output outputs/autonomy/sample_session.mcap
python -m qvet_autonomy.cli replay --input outputs/autonomy/sample_session.mcap
```

Acceptance:

- same seed creates same session;
- chunks ordered and checksummed;
- replay produces deterministic normalized observations;
- no traffic phase concepts appear.

## Phase 3: first WorldGraph tile

Implement:

- local ENU frame;
- pose interpolation;
- radar track transformation;
- static/dynamic split baseline;
- H3 coverage assignment;
- one `WorldTileV1`;
- tile freshness.

Do not attempt full radar SLAM yet if the fixture cannot support it.

Command target:

```text
python -m qvet_autonomy.cli build-world --input ... --output ...
```

Acceptance:

- deterministic tile artifact;
- lineage back to capture session;
- coverage/freshness displayed;
- visualization can render tracks/features.

## Phase 4: behavior intelligence

Implement a minimal explainable set:

- STOP;
- ACCELERATE;
- DECELERATE;
- TURN.

Then aggregate:

- stop heatmap;
- turn path;
- acceleration/deceleration summary.

Only add parking/pickup/pedestrian classifications once input evidence supports them.

Acceptance:

- fixture tests for each event;
- no contributor identity in customer aggregate;
- confidence and algorithm version present.

## Phase 5: mission and reward engine

Off-chain:

- campaign model;
- freshness-driven mission;
- contribution scoring;
- deterministic reward quote in integer atomic units.

Suggested baseline:

```text
reward = base
       * freshness_gain
       * customer_demand
       * quality
       * scarcity
```

Implementation may use fixed-point integer factors.

Acceptance:

- same input -> same reward;
- cap enforced;
- rejected contributions have reason code;
- no money float arithmetic.

## Phase 6: Solana marketplace program

Add:

```text
solana/programs/qvet_marketplace/
lib/solana/marketplace/
```

Implement:

- initialize;
- create campaign;
- fund;
- settle reward;
- cancel;
- withdraw unspent;
- settlement receipt PDA.

Use configured SPL USDC mint.

Acceptance:

- double settlement rejected;
- wrong mint rejected;
- over-budget settlement rejected;
- unauthorized settler rejected;
- payout amount exact;
- TypeScript client test;
- Rust/Anchor test;
- UI displays signature.

## Phase 7: autonomy web demo

Autonomy route should be visually isolated from traffic console.

Show:

- moving vehicle route;
- radar observations/tracks;
- coverage/freshness map;
- WorldGraph tile;
- behavior events;
- mission;
- reward;
- Solana settlement.

No claims of real city-scale deployment unless real data exists.

## Phase 8: paid data route

Optional strong platform addition:

- x402 V2 exact USDC-priced WorldGraph endpoint.

Example:

```text
GET /api/autonomy/v1/world/tiles/{id}
```

Unauthenticated/unpaid request:

- payment requirement.

Paid request:

- tile response.

Acceptance:

- no V1 x402 headers;
- max price/spend guard;
- replay protection;
- correct mint/network;
- test facilitator/local flow.

Implemented vertical slice:

- Next.js route at `GET /api/autonomy/v1/world/tiles/{tileId}`;
- x402 V2 `PAYMENT-REQUIRED`, `PAYMENT-SIGNATURE`, and `PAYMENT-RESPONSE` transport;
- exact integer atomic USDC pricing with a hard server-side price cap;
- deterministic local settlement and typed devnet facilitator verification;
- bounded 120-second signature replay cache;
- canonical `WorldTileV1` response after confirmed settlement.

## Phase 9: developer distribution

Add:

- sample SDK usage;
- OpenAPI;
- export script;
- one-command demo;
- CI matrix;
- architecture diagram;
- public sample dataset/fixture if legally safe.

Potential later exports:

- GeoJSON;
- GeoParquet;
- OpenDRIVE;
- NDS.Live;
- ROS 2 bridge.

Implemented distribution adapters:

- MCAP and `ObservationChunkV1` to ROS 2 `radar_msgs/RadarScan` and `RadarTracks` JSON;
- six-element upper-triangle covariance for position, velocity, acceleration, and size;
- local ENU `WorldTileV1` to WGS84 GeoJSON FeatureCollection;
- `qvet-autonomy export-ros` and `qvet-autonomy export-geojson` commands.

## Phase 10: shared core extraction

Only after both product tracks are stable.

Extract truly generic modules from `qvet_demo` into `qvet_core`.

Candidate:

- radar primitives;
- geometry;
- time;
- common typed utilities.

Rules:

- preserve compatibility wrappers;
- no big-bang move;
- tests before and after;
- one subsystem per refactor.

## Pull request size rule

Prefer small vertical PRs.

Bad:

- move entire repo;
- rewrite every schema;
- replace Solana stack;
- add five infrastructure systems;
- redesign web app;
  all at once.

Good:

- new contract + fixture + parser + tests;
- world tile builder + tests;
- mission reward + tests;
- marketplace instruction + client + tests.

## CI target

Preserve current gates and add:

```text
python -m unittest discover -s tests/autonomy -p "test_*.py"
python -m qvet_autonomy.cli --help
pnpm test:marketplace:local
```

Later:

- schema validation;
- MCAP replay determinism;
- web autonomy smoke test.

## Milestone completion definition

An evaluator should be able to see:

```text
physical observation
-> useful world intelligence
-> explicit customer demand
-> paid mapping mission
-> WorldGraph improvement
-> Solana USDC reward
```

without reading internal code to understand why each layer exists.
