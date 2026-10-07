# QVET

QVET (Quantum Verse Elevated Traffic) is the decentralized Physical AI and environment-intelligence network for modern mobility, grounded in 76-81 GHz FMCW radar sensing, spatial-temporal point cloud processing, and Solana DePIN economics.

QVET operates a unified technology foundation across two complementary commercial vectors:

- **B2G Vector (QVET Traffic)**: Edge-computed signal optimization, coordinated green waves, and NEMA TS2 / NTCIP 1202 controller gateways for municipal corridors and departments of transportation (`qvet_demo/`, `solana/programs/qvet_protocol/`).
- **B2B Vector (QVET Autonomy)**: Mobile vehicle-mounted RF observation, cloud WorldGraph, human driving behavior extraction, and a mapping data marketplace for autonomous vehicles, delivery robots, and fleet operators (`qvet_autonomy/`, planned `solana/programs/qvet_marketplace/`).

Both vectors share the identical core RF perception models, coordinate geometry transformations, Draft 2020-12 data contracts, and cryptographic settlement on Solana.

Each municipal QVET Node senses traffic, estimates local state, and makes time-critical decisions at the edge. Neighboring nodes exchange low-latency corridor state. Selected 60-second state, action, and telemetry commitments can be anchored through the Solana protocol for shared identity and verifiable history.

Solana is not used to execute traffic-light timing. Local cabinet safety and edge operation continue if corridor networking, cloud services, or Solana are unavailable.

## System map

```text
77 GHz radar + volatile camera inference
  -> clutter filtering, DBSCAN, and EKF tracking
  -> privacy-safe camera-radar fused tracks
  -> lane queues, arrivals, speed, and receiver capacity
  -> coordinated max-pressure and optional local MARL policy
  -> ring-barrier and clearance safety envelope
  -> NTCIP controller transport or SUMO simulation

Adjacent QVET Nodes
  <-> signed city-mesh pressure and platoon messages
  -> dynamic arterial discovery and decentralized green-wave progression
  -> local fallback when messages are stale or jittery

Selected 60-second epoch state
  -> canonical JSON and SHA-256 commitments
  -> domain-separated multi-node corridor Merkle root
  -> Solana node identity and verifiable audit history
```

## Implemented capabilities

| Capability                                                | Status                                                                    |
| --------------------------------------------------------- | ------------------------------------------------------------------------- |
| 77 GHz radar point model and clutter filtering            | Implemented                                                               |
| Deterministic DBSCAN radar clustering                     | Implemented and unit tested                                               |
| Four-state CV and CTRV EKF tracking                       | Implemented and unit tested                                               |
| Seeded clear, rain, snow, and fog radar generator         | Implemented and unit tested                                               |
| Camera-radar Hungarian association                        | Implemented and unit tested                                               |
| Volatile pixel-buffer zeroization                         | Implemented and unit tested                                               |
| Coordinated max-pressure with turning ratios              | Implemented and connected to SUMO                                         |
| Receiver spillback avoidance above 85 percent storage     | Implemented and unit tested                                               |
| Green-wave progression windows from platoon speed         | Implemented and unit tested                                               |
| Decentralized Q-learning and independent PPO primitives   | Implemented with deterministic evaluation                                 |
| UDP peer gossip and local-control degradation             | Implemented and unit tested                                               |
| NTCIP 1202 phase objects and SNMP/UDP controller gateway  | Implemented (dual-ring & clearance envelope)                              |
| Minimum green, yellow, red clearance, pedestrian holdoff  | Implemented and unit tested                                               |
| 500 ms decision heartbeat watchdog                        | Implemented and unit tested                                               |
| Python and TypeScript Solana commitment parity            | Implemented with shared test vectors                                      |
| Solana bonded node and commitment accounts                | Implemented in `solana/programs/qvet_protocol/`                           |
| SPL token vault custody and on-chain collateral movement  | Implemented with PDA-owned token accounts                                 |
| On-chain corridor Merkle inclusion verification           | Implemented with domain-separated hashing                                 |
| Epoch verification credits and conflict challenges        | Implemented in the Anchor protocol                                        |
| Live RPC submitter and deterministic mock ledger          | Implemented and end-to-end tested                                         |
| Browser corridor commitment explorer                      | Implemented with canonical root verification                              |
| Browser operator wallet actions                           | Implemented for Phantom, Solflare, and local test burners                 |
| City-scale graph and signed mesh gossip                   | Implemented for grid, arterial, irregular roads                           |
| Four-tier hierarchical edge decision pipeline             | Implemented and unit tested                                               |
| Signed emergency route preemption                         | Implemented with replay protection                                        |
| Multi-node corridor Merkle accumulator                    | Implemented with Python and TypeScript proofs                             |
| Interactive 16/64-node city mesh console                  | Implemented with reduced-motion behavior                                  |
| Ground-plane radar auto-calibration and signed profiles   | Implemented and unit tested                                               |
| GPIO relay, BIU frame, and MMU cabinet loopback adapter   | Implemented with accelerated 72-hour HIL                                  |
| Proof of Traffic reward and slash settlement model        | Implemented with exact atomic-unit accounting                             |
| Municipal license buy-and-burn model                      | Implemented as deterministic economic simulation                          |
| TI mmWave TLV and CAN/CAN FD radar packet ingestion       | Implemented and unit tested                                               |
| CRC-protected physical radar binary fixture               | Implemented with exact vector assertions                                  |
| Bounded 100 Hz radar ring buffer and drop accounting      | Implemented and unit tested                                               |
| Signed six-gate field commissioning report                | Implemented with bench and field evidence modes                           |
| 10 Hz WebSocket digital-twin telemetry gateway            | Implemented with deterministic radar fallback                             |
| Industrial edge container and boot stack                  | Implemented for ARM64 and x86_64 Linux hosts                              |
| Mobile 76-81 GHz FMCW radar ingestion adapter             | Implemented in `qvet_autonomy/perception/`                                |
| Typed mobile pose, chunk, and behavior event contracts    | Implemented in `qvet_autonomy/contracts/`                                 |
| Draft 2020-12 schemas for WorldGraph and mapping missions | Implemented in `schemas/autonomy/`                                        |
| Architectural boundary guard enforcing traffic isolation  | Implemented and unit tested in `tests/autonomy/`                          |
| Deterministic multimodal MCAP capture and replay pipeline | Implemented with 5 canonical channels and full CRC validation             |
| Geodetic WGS84 to local ENU and pose interpolation        | Implemented in `qvet_autonomy/localization/` (pure Python, zero C-deps)   |
| Doppler ego-motion compensation and static landmarks      | Implemented in `qvet_autonomy/perception/static_landmarks.py`             |
| Versioned WorldGraph tile construction and lineage        | Implemented in `qvet_autonomy/world/tile_builder.py`                      |
| Autonomy CLI dispatcher (status, capture, replay, world)  | Implemented in `qvet_autonomy/cli/` (status, capture, replay, world live) |

## Repository layout

```text
app/ and components/                    Next.js Digital Twin & Operator Console (3D WebGL visualizer & Corridor Explorer)
lib/solana/                             TypeScript commitment and PDA utilities
qvet_autonomy/contracts/                Typed mobile RF, pose, world tile, and behavior contracts
qvet_autonomy/ingest/                   MCAP to ObservationChunkV1 lineage ingestion pipeline
qvet_autonomy/localization/             Pure Python WGS84 to ENU projection and quaternion pose interpolation
qvet_autonomy/perception/               Mobile 76-81 GHz FMCW radar adapter and static landmark extraction
qvet_autonomy/replay/                   Multimodal MCAP writer, validated reader, and fixture generator
qvet_autonomy/world/                    Deterministic WorldGraph tile builder and feature aggregation
qvet_autonomy/cli/                      Autonomy environment intelligence CLI dispatcher
qvet_demo/decision_engine/              Max-pressure, green wave, MARL, SUMO adapter
qvet_demo/decision_engine/asi/          Four-tier edge, corridor, and macro control
qvet_demo/perception/radar/             Physical packet drivers, point clouds, DBSCAN, EKF, synthetic streams
qvet_demo/perception/fusion/            Metadata fusion and volatile-frame boundary
qvet_demo/network/                      Corridor messages, peer health, UDP gossip
qvet_demo/network/mesh/                 City graphs, signed gossip, corridor discovery
qvet_demo/integration/ntcip/            OIDs, SNMP/UDP transport, safety gateway
qvet_demo/integration/hardware/         GPIO contacts, BIU frames, MMU interlock, HIL
qvet_demo/simulation/                   SUMO scenarios and runners
qvet_demo/telemetry/                    Live stream, metrics, Solana attestation, Proof of Traffic
schemas/autonomy/                       Draft 2020-12 JSON schemas for WorldGraph and behavior events
solana/programs/qvet_protocol/          Anchor on-chain protocol
tests/                                  Python, Solana client, and browser tests
tests/autonomy/                         Autonomy boundary guard and contract test suite
deploy/                                 Hardened edge container, Compose, and systemd units
```

## Setup

The web application uses Node.js 22.x. The edge software is validated with Python 3.12.

```bash
npm ci
python -m venv .venv
```

PowerShell:

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS or Linux:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The full requirements include SUMO, computer vision, dashboard, and learning dependencies. The small algorithmic unit suite needs only NumPy and PyYAML.

`sumo-rl==1.4.5` is pinned in `requirements.txt`. The checked-in `vendor/sumo-rl/` directory is an incomplete reference snapshot and is not used as an editable dependency.

## Operator CLI

```bash
python -m qvet_demo.cli.qvet --help
python -m qvet_demo.cli.qvet simulate --scenario 4x4 --duration 60
python -m qvet_demo.cli.qvet simulate --mode fixed --scenario 4x4 --duration 60
python -m qvet_demo.cli.qvet decision-replay
python -m qvet_demo.cli.qvet dashboard
python -m qvet_demo.cli.qvet attest --verify outputs/solana_epoch_commitment.json
python -m qvet_demo.cli.qvet solana register-node --rpc mock://localnet --intersection-id QVET-NODE-001 --mock
python -m qvet_demo.cli.qvet solana commit-epoch --rpc mock://localnet --artifact outputs/solana_epoch_commitment.json --mock
python -m qvet_demo.cli.qvet solana verify-onchain --rpc mock://localnet --node <NODE_PUBKEY> --epoch 104 --mock
python -m qvet_demo.cli.qvet mesh run --nodes 64 --topology grid --duration 120
python -m qvet_demo.cli.qvet mesh benchmark-scalability --nodes 16,32,64,128
python -m qvet_demo.cli.qvet mesh emergency-demo --route "NODE-01,NODE-05,NODE-09,NODE-13"
python -m qvet_demo.cli.qvet solana commit-corridor --nodes 16 --artifact outputs/corridor_mesh_commitment.json --mock
python -m qvet_demo.cli.qvet hil run --hours 72 --fail-safe-check
python -m qvet_demo.cli.qvet calibrate --mounting-height 7.0 --auto-align --output outputs/calibration_profile.json
python -m qvet_demo.cli.qvet tokenomics simulate --nodes 64 --epochs 1440 --municipal-burn 500
python -m qvet_demo.cli.qvet preflight --field --simulated-sensor --rpc mock://localnet --output outputs/preflight_report.json
python -m qvet_demo.cli.qvet stream --port 8765 --scenario 4x4 --simulated-sensor
```

`4x4` is a stable CLI alias for the short 4x4 grid scenario. Adaptive mode is the default. Every simulation uses the scenario seed unless an explicit seed is supplied.

The `qvet solana` command also accepts HTTP RPC endpoints and a local Solana CLI keypair path for devnet, testnet, or local validators. Every live transaction is simulated with signature verification before submission. `--mock` persists deterministic confirmed records in `outputs/solana_mock_ledger.json`; `--dry-run` builds the same operation without changing the ledger.

`qvet preflight --field` executes the sensor link, optical zeroization, cabinet loopback, peer gossip, confirmed-slot RPC, and MMU interlock gates. It writes an Ed25519-signed `qvet.field-preflight.v1` artifact. A commissioning-loopback run can pass all functional gates while retaining `fieldReady: false`; hardware evidence from the radar, camera, and live RPC gates is required for field-ready status.

`qvet stream` binds a local WebSocket endpoint and broadcasts transformed radar targets, active phase, and normalized corridor pressure at 10 Hz. Use `--radar-udp-host` and `--radar-udp-port` for a physical TI packet feed. Without an attached sensor, the gateway uses the seeded adverse-weather radar generator at 100 Hz and downsamples its privacy-safe state for the browser stream.

## Web application

```bash
npm run dev
```

The browser application is built with Next.js 16.2.10 and React 19.2.7. It remains isolated from Python, OpenCV, SUMO, and controller transports.

The corridor explorer reads the public Solana devnet RPC by default. Set `NEXT_PUBLIC_QVET_SOLANA_RPC_URL` to a browser-accessible RPC endpoint when operating a dedicated devnet gateway. Phantom and Solflare are discovered through Wallet Standard. Local burner signers are created only for localhost validators and remain in volatile browser memory. Configure the public mint, token account, reserve, and audited conflict-evidence addresses listed in `.env.example` to enable node registration and audit challenge actions. These values are public account addresses and must never contain keypair material or seed phrases.

The QVET Node and City Mesh visualizers expose a keyboard-operable Live Radar Feed toggle. The browser attempts `ws://localhost:8765`, validates every telemetry field before rendering it, and switches to deterministic replay when the local edge gateway is unavailable. Raw point-cloud packets and camera buffers never cross this interface.

## Validation

Run the complete repository gates:

```bash
npm run format:check
npm run lint
npm run typecheck
npm run test:solana
npm run build
npm run test:e2e:chromium
python -m unittest discover -s tests -p "*.py"
python -m qvet_demo.cli.qvet --help
python -m qvet_demo.cli.qvet simulate --scenario 4x4 --duration 60
```

The Python tests cover pressure math, spillback, progression windows, replay determinism, decentralized policies, TI TLV and CAN radar packet decoding, 100 Hz fallback generation, bounded ingest buffering, clustering, tracking, ground-plane calibration, sensor fusion, privacy zeroization, signed commissioning reports, WebSocket framing, NTCIP safety, cabinet GPIO and BIU loopback, watchdog fallback, corridor message health, Proof of Traffic settlement, CLI compatibility, and Solana hash parity.

## Solana commitment contract

The governed vectors are in `tests/fixtures/commitment-vectors.json`. Python and TypeScript both serialize compact UTF-8 JSON with recursively sorted object keys, then hash the exact bytes with SHA-256. Raw radar points and raw camera frames are never commitment payloads.

Epoch commitments anchor deterministic state roots, action digests, performance telemetry, and a corridor Merkle root on Solana via the `qvet_protocol` Anchor program. Registration transfers SPL collateral into a PDA token account controlled by the node account. Verified epochs accrue uptime credits. Authorized municipal operators or active adjacent nodes can submit governed conflict evidence. A valid first challenge moves 20 percent of tracked collateral from the vault, allocates the configured bounty share to the challenger, transfers the remainder of that slash to protocol reserves, and moves the node to `Degraded`. Repeated violations or collateral below the minimum move it to `Suspended`.

City mesh runs sort node state roots by node identity, domain-separate leaves and parent nodes, and duplicate the final hash at odd tree levels. The resulting 32-byte corridor root represents every participating node while inclusion proofs keep individual node verification logarithmic.

The `verify_corridor_leaf` Anchor instruction recomputes that inclusion path inside the program with a maximum proof depth of 32. Python, TypeScript, and Rust use the same leaf ordering, domain bytes, sibling order, and odd-node duplication rule.

`ProofOfTrafficEngine` deterministically scores verified node work from epoch uptime, adjacent-node reconciled vehicle counts, and progression efficiency. State discrepancies or invalid transition claims apply one 20 percent collateral slash per settlement. Municipal license fees are represented as a fiat or stablecoin buy-and-burn calculation in integer token atomic units. The current CLI and console expose this as a reproducible economic simulation; no live token issuance is performed by the simulator.

## Safety and Operational Guarantees

- **Asynchronous Edge Decoupling**: Traffic signal timing operates strictly at the physical edge; transitions never block on blockchain latency or cloud network availability.
- **Fail-Safe Fallback**: A missed decision heartbeat releases remote NTCIP phase controls to cabinet-local coordination within 500 ms.
- **Ring-Barrier Constraints**: Adaptive actions strictly respect NEMA/FHWA dual-ring barrier, minimum green, clearance intervals, and pedestrian holdoffs.
- **Edge Privacy**: Camera frames are processed in volatile memory with immediate zeroization. Only aggregate vehicle kinematics and lane densities leave the perception stage.
- **Corridor Fault Tolerance**: Stale or jittery inter-node gossip packets gracefully degrade control to autonomous local max-pressure.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/PILOT_READINESS.md](docs/PILOT_READINESS.md) for complete engineering and pilot deployment specifications.

## Operator console deployment

- Production domain: `https://qvet.ai`
- Runtime: Node.js 22.x
- Build command: `npm run build`

The operator console and digital twin deployment is independent from the edge node, controller, gossip, and Solana signer runtimes.

## Industrial edge deployment

`deploy/Dockerfile.edge` builds the same non-root Python 3.12 runtime for ARM64 and x86_64 industrial Linux computers. The runtime includes headless OpenCV libraries and SocketCAN utilities. `deploy/docker-compose.yml` starts the radar and cabinet control daemon beside the 10 Hz telemetry stream, drops ambient capabilities, keeps the root filesystem read-only, places volatile buffers on tmpfs, and exposes `can0` through host networking. The serial radar is restricted to `/dev/ttyUSB0` with an explicit device rule.

```bash
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml up
```

Install `deploy/qvet-node.service` at `/etc/systemd/system/qvet-node.service` on the field computer and place the repository at `/opt/qvet`. The edge daemon emits a systemd watchdog heartbeat every 250 ms. On shutdown or a missed process heartbeat, cabinet calls are released to local control before automatic restart.
