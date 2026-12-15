# QVET

QVET builds radar-powered environment intelligence for autonomous machines. The autonomy pipeline turns mobile sensor observations into versioned WorldGraph landmarks, ego-motion summaries, and geographic coverage exports. Solana owns campaign escrow and contributor payouts; sensor data stays off-chain.

Open the [autonomy demo](https://www.qvet.ai/autonomy/demo) for a deterministic replay, without a wallet. Rebuild its capture digest, quote and fee split with Python 3.12:

```bash
python -m pip install -r requirements-autonomy.txt
python -m scripts.verify_autonomy_demo
```

The command reports `deterministic_browser_fixture`, a SHA-256 capture digest and a 2,500,000-atomic-unit quote without signing or submitting a transaction. Run `pnpm test:marketplace:local` with Node 22, pnpm 11.17.0 and the [local validator prerequisites](docs/autonomy/RELEASE.md) to execute end-to-end settlement and corridor fulfillment against an isolated validator using an ephemeral SPL mint.

To see what buyers received before and after a synthetic refresh, [download the corridor review](docs/autonomy/RELEASE.md#download-the-corridor-review) from a successful [main workflow run](https://github.com/z12ob/qvet/actions/workflows/autonomy.yml). Compare both GeoJSON deliveries and their freshness counts without Node, Agave or a wallet.

---

## 1. Core Architecture: Environment Intelligence for Autonomous Machines

Autonomous vehicles and delivery robots face a massive physical data bottleneck: expanding into new cities requires extensive, expensive local environment knowledge that rapidly becomes stale.

QVET solves this through a closed-loop Physical AI data and settlement network:

```text
QVET Mobile Sensor Pod
76-81 GHz FMCW Radar + GNSS / IMU
        │
        ▼
Binary MCAP Stream (5 Canonical Channels)
        │
        ▼
Cloud Tangent Plane Geodesy & Doppler Landmark Clustering
Pure Python WGS84 -> ENU Projection + SLERP Pose Interpolation
        │
        ▼
WorldGraph Tile Builder (WorldTileV1)
Stationary Reflections, Geometric Boundaries, Micro-Bandwidth Off-Chain Storage
        │
        ▼
Trajectory Kinematics & Behavior Extraction (BehaviorEventV1)
Deterministic STOP, TURN, and ACCELERATION Event Classification
        │
        ▼
Temporal Freshness Decay Engine
Exponential Decay Model F(t) = 2^(-t / T_half) [Default Half-Life = 7 Days]
        │
        ▼
Customer-Funded Mapping Missions (MappingMissionV1)
Enterprise USDC Escrow for Stale Spatial Cells & High-Value Corridors
        │
        ▼
Deterministic Contributor Reward Quoting (RewardQuoteV1)
Zero Floating-Point Financial Leakage: Integer Atomic Units (6-Decimal USDC)
        │
        ▼
Solana Marketplace Smart Contract (solana/programs/qvet_marketplace/)
Anchor 1.2.0 USDC Escrow Vaults, Replay-Protected Claim PDAs, and Payouts
```

---

## 2. Why RF Radar Over Optical Cameras

- **Pixel-Free Capture Profile**: Records range, bearing, and radial Doppler without optical frames, faces, or license plates.
- **All-Weather Illumination Independence**: 76-81 GHz millimeter-wave sensing operates without ambient light and through rain, fog, dust, or glare.
- **Direct Kinematic Doppler**: Native radial velocity measurements feed ego-motion compensation and static landmark extraction.
- **Structured Spatial Exports**: Compact point clouds and versioned WorldGraph landmarks separate capture replay, spatial coverage, and geographic dataset delivery.

---

## 3. Platform Architecture and Monorepo Layout

QVET is structured into two isolated tracks sharing core RF perception and Solana settlement mechanics:

1. **QVET Autonomy (`qvet_autonomy/`, `solana/programs/qvet_marketplace/`)**: The primary commercial platform providing mobile RF sensing, WorldGraph environment intelligence, behavior extraction, and Solana USDC marketplace settlement.
2. **QVET Traffic Foundation (`qvet_demo/`, `solana/programs/qvet_protocol/`)**: Separate edge perception, deterministic simulation, controller adapters, and corridor state attestation. The Autonomy evidence release does not include field actuation.

```text
app/ and components/                    Next.js Digital Twin & Operator Console (3D WebGL visualizer & Corridor Explorer)
lib/solana/marketplace/                 TypeScript PDA derivation helpers and settlement client
lib/solana/                             TypeScript commitment codecs and corridor Merkle verification
qvet_autonomy/contracts/                Typed mobile RF, pose, world tile, behavior, and mission contracts
qvet_autonomy/ingest/                   MCAP to ObservationChunkV1 lineage ingestion pipeline
qvet_autonomy/localization/             Pure Python WGS84 to ENU projection and quaternion pose interpolation
qvet_autonomy/perception/               Mobile 76-81 GHz FMCW radar adapter and static landmark extraction
qvet_autonomy/behavior/                 Trajectory kinematics, rolling median smoothing, and event classifiers
qvet_autonomy/freshness/                Exponential temporal freshness decay and spatial scoring
qvet_autonomy/missions/                 Customer-funded mapping campaign manager and mission generation
qvet_autonomy/rewards/                  Deterministic contributor reward quoting and on-chain settlement
qvet_autonomy/replay/                   Multimodal MCAP writer, validated reader, and fixture generator
qvet_autonomy/world/                    Deterministic WorldGraph tile builder and feature aggregation
qvet_autonomy/adapters/                 ROS 2 radar_msgs and WGS84 GeoJSON distribution adapters
qvet_autonomy/cli/                      Autonomy environment intelligence CLI dispatcher
qvet_demo/                              Preserved municipal edge perception, MARL, and NTCIP 1202 gateway
schemas/autonomy/                       Draft 2020-12 JSON schemas for WorldGraph, behavior, and missions
solana/programs/qvet_marketplace/       Anchor 1.2.0 program for USDC campaign escrow and contributor payouts
solana/programs/qvet_protocol/          Preserved Anchor protocol for municipal corridor state attestation
tests/autonomy/                         Comprehensive autonomy test suite across all 6 phases
tests/                                  Python, Solana client, and browser verification tests
deploy/                                 Hardened edge container, Compose, and systemd units
```

---

## 4. Implemented Capabilities Matrix

| Capability                          | Module                                         | Verification Status                                                                    |
| :---------------------------------- | :--------------------------------------------- | :------------------------------------------------------------------------------------- |
| **Multimodal MCAP Pipeline**        | `qvet_autonomy/replay/`                        | 5 canonical channels, CRC validation, binary serialization                             |
| **Geodetic Tangent Plane**          | `qvet_autonomy/localization/geo.py`            | Pure Python WGS84 to local ENU tangent plane (zero C-deps)                             |
| **Pose Interpolation**              | `qvet_autonomy/localization/pose.py`           | SLERP quaternion pose alignment and temporal bounding                                  |
| **Doppler Ego-Motion Compensation** | `qvet_autonomy/perception/static_landmarks.py` | Static reflection separation and DBSCAN clustering                                     |
| **WorldGraph Tile Builder**         | `qvet_autonomy/world/tile_builder.py`          | Versioned `WorldTileV1`, chunk lineage, Draft 2020-12 valid                            |
| **Trajectory Kinematics**           | `qvet_autonomy/behavior/kinematics.py`         | ENU projection, rolling median smoothing, yaw-rate math                                |
| **Behavior Classifiers**            | `qvet_autonomy/behavior/classifiers.py`        | Deterministic `STOP`, `TURN`, `ACCELERATE`, `DECELERATE`                               |
| **Spatial Freshness Decay**         | `qvet_autonomy/freshness/decay.py`             | $F(t) = 2^{-t / T_{\text{half}}}$ ($T_{\text{half}} = 7\text{ days}$), spatial gain    |
| **Mapping Mission Dispatch**        | `qvet_autonomy/missions/manager.py`            | Deterministic `MappingMissionV1`, integer atomic USDC budgeting                        |
| **Deterministic Reward Quoting**    | `qvet_autonomy/rewards/quoter.py`              | Decimal math, max-bounty clamping, chunk lineage tracking                              |
| **Solana Marketplace Program**      | `solana/programs/qvet_marketplace/`            | Anchor 1.2.0, USDC escrow vaults, replay protection PDAs                               |
| **TypeScript Client & Tests**       | `lib/solana/marketplace/`                      | Typed PDA derivations, unit tests, deployed-program local-validator settlement         |
| **x402 V2 Paid WorldGraph Route**   | `app/api/autonomy/v1/world/tiles/[tileId]/`    | Exact atomic USDC challenge, Solana settlement, bounded replay protection              |
| **ROS 2 Radar Export**              | `qvet_autonomy/adapters/ros_radar.py`          | `RadarScan` and `RadarTracks` JSON with explicit six-element covariance                |
| **GeoJSON WorldGraph Export**       | `qvet_autonomy/adapters/geojson_export.py`     | Local ENU to WGS84 FeatureCollection conversion with tile lineage                      |
| **Persistent Workflow State**       | `qvet_autonomy/workflow/`                      | Durable submitted, confirmed, failed, and finalized settlement state with reservations |
| **Enterprise Autonomy API**         | `qvet_autonomy/api/app.py`                     | Versioned OpenAPI, hashed API keys, role scopes, tenant isolation, bounded pagination  |
| **Resumable Capture Ingestion**     | `qvet_autonomy/api/store.py`                   | Checksummed chunks, retry replay, sequence checks, immutable files, processing lineage |
| **CLI Dispatcher**                  | `qvet_autonomy/cli/main.py`                    | Capture, intelligence, settlement, and distribution commands                           |

---

## 5. Quickstart & Autonomy CLI Walkthrough

The edge and autonomy engine runs on Python 3.12. The web platform uses Node.js 22.x.

### Environment Setup

```bash
# Node dependencies
pnpm install --frozen-lockfile

# Python virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-autonomy.txt
```

### End-to-End Autonomy Demonstration Pipeline

Execute the full data collection, environment intelligence, and settlement loop:

```bash
# 1. Generate deterministic 5-channel multimodal sensor capture session (.mcap)
python -m qvet_autonomy.cli.main capture-fixture --output outputs/autonomy/sample_session.mcap

# 2. Replay and verify binary sensor stream integrity
python -m qvet_autonomy.cli.main replay --input outputs/autonomy/sample_session.mcap

# 3. Build versioned WorldGraph tile with Doppler-compensated static landmarks
python -m qvet_autonomy.cli.main build-world --input outputs/autonomy/sample_session.mcap --output outputs/autonomy/sample_tile.json

# 4. Extract kinematic driving behavior events and spatial profiles
python -m qvet_autonomy.cli.main extract-behavior --input outputs/autonomy/sample_session.mcap --output outputs/autonomy/sample_behavior.json

# 5. Dispatch customer-funded mapping mission with atomic USDC escrow budget
python -m qvet_autonomy.cli.main dispatch-mission --budget-atomic 50000000 --max-bounty-atomic 2500000 --output outputs/autonomy/sample_mission.json

# 6. Calculate coverage, freshness gain, and quote deterministic contributor reward
python -m qvet_autonomy.cli.main quote-reward --input outputs/autonomy/sample_session.mcap --mission outputs/autonomy/sample_mission.json --output outputs/autonomy/sample_reward_quote.json

# 7. Create a deterministic local settlement receipt with explicit campaign lineage
python -m qvet_autonomy.cli.main settle-reward --quote outputs/autonomy/sample_reward_quote.json --campaign-id qvet-demo-campaign --mock --output outputs/autonomy/sample_settlement_receipt.json

# 8. Export replayed radar observations as ROS 2 radar_msgs JSON
python -m qvet_autonomy.cli export-ros --input outputs/autonomy/sample_session.mcap --output outputs/autonomy/sample_ros_radar.json

# 9. Export the WorldGraph tile as WGS84 GeoJSON
python -m qvet_autonomy.cli export-geojson --input-tile outputs/autonomy/sample_tile.json --output outputs/autonomy/sample_tile.geojson

# 10. Verify the canonical artifact consumed by /autonomy/demo
python -m scripts.verify_autonomy_demo

# 11. Execute and persist the complete local mission-to-settlement workflow
python -m qvet_autonomy.cli run-workflow --input outputs/autonomy/sample_session.mcap --state-db outputs/autonomy/workflow.sqlite3 --output outputs/autonomy/workflow.json

# 12. Read the persisted campaign state without recomputing the session
python -m qvet_autonomy.cli workflow-status --state-db outputs/autonomy/workflow.sqlite3 --campaign-id qvet-demo-campaign
```

`run-workflow` executes the deterministic mission-to-settlement pipeline and persists the resulting receipt. Repeating the command returns the prior receipt and marks the execution as replayed instead of allocating funds twice. The SQLite state file preserves contribution lineage and updates campaign accounting in one transaction.

### Enterprise API and device ingestion

The Python service exposes persistent WorldGraph, capture datasets, and campaigns through tenant-scoped API keys. Its capture worker validates completed uploads and publishes radar landmarks and ego-vehicle behavior.

```powershell
$env:QVET_AUTONOMY_STATE_DIR = '.tmp/autonomy-api'
python -m qvet_autonomy.api create-tenant tenant-a 'Tenant A'
python -m qvet_autonomy.api register-device tenant-a device-a
python -m qvet_autonomy.api issue-key tenant-a CONTRIBUTOR captures:read,captures:write device-a --output .tmp/device-a-key.json
python -m qvet_autonomy.api serve --host 127.0.0.1 --port 8080
```

The credential command writes the token once to an exclusive file and does not print it. Transfer that file through the organization secret manager, then remove the local copy. Run `process-captures` in a separate terminal with the same state paths and a registered calibration manifest. See the [enterprise API guide](docs/autonomy/ENTERPRISE_API.md) for worker setup, datasets, and mission quotes.

### Solana marketplace settlement

The browser uses fixture replay and simulated escrow so visitors do not spend real funds. Wallet connection stays separate from funding, and `pnpm solana:demo:preflight` inspects finalized cluster program and campaign state without signing. See the [release guide](docs/autonomy/RELEASE.md) for local verification and Devnet configuration gates.

### Paid WorldGraph route

The Next.js WorldGraph fixture endpoint only accepts deterministic demo payment credentials. Persistent corridor releases and local payment fulfillment use the [enterprise API](docs/autonomy/ENTERPRISE_API.md#pinned-corridor-releases).

---

## 6. Verification and Validation Suite

Run the full validation suite locally:

```bash
# 1. Autonomy & Traffic Python Test Suite
python -m unittest discover -s tests -p "test_*.py"

# 2. Solana TypeScript Marketplace, x402, and Protocol Tests
pnpm test:solana

# 3. Build and exercise qvet_marketplace on an isolated local validator
# Use a native POSIX validator or Windows with WSL.
pnpm test:marketplace:local

# 4. Code formatting, linter, and typecheck gates
pnpm format:check
pnpm lint
pnpm typecheck
pnpm build
```

`test:marketplace:local` uploads a synthetic MCAP to the enterprise API, publishes and retrieves its WorldGraph dataset, and issues a reward for verified mission coverage. It funds a marketplace campaign with an ephemeral six-decimal SPL mint, settles that quote, verifies exact balances, rejects a duplicate claim, and reconciles the original contribution against finalized local-validator evidence. It never contacts devnet or mainnet.

Run a bounded reconciliation batch against a configured RPC endpoint with:

```bash
python -m qvet_autonomy.cli reconcile-settlements --state-db <path> --rpc-url <url> --worker-id <stable-id>
```

This command reads chain state. It does not sign or submit transactions.

---

## 7. Web Application and Digital Twin

```bash
pnpm dev
```

The browser application is built with Next.js 16.4.5 and React 19.2.8. It provides an interactive 3D WebGL digital twin, corridor state explorer, and real-time telemetry streaming interface.

The operator-facing autonomy cockpit is `/autonomy/demo`. It switches between a driver-facing Tbilisi MapLibre city view and a system-proof replay with authentic H3 freshness polygons, coverage campaign planning, x402 WorldGraph access, and Solana USDC settlement.

[QVET Demo v1.5.0](https://github.com/z12ob/qvet/releases/tag/v1.5.0) provides the desktop distribution. The [Autonomy evidence package](docs/autonomy/RELEASE.md) bundles canonical MCAP replay, proof manifests, and generated Anchor IDL interfaces for offline verification and dataset inspection.

---

## 8. License & Commercial Information

QVET is developed by QVET Intelligence Inc. For enterprise partnerships, sensor pod integration, and data access, contact `contact@qvet.ai`.
