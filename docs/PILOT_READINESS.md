# QVET Municipal Pilot Deployment Specification & Safety Verification Protocol

This document establishes the engineering specifications, safety verification gates, and deployment protocols for commissioning QVET edge nodes on municipal transit corridors.

---

## 1. Subsystem Verification & Commissioning Matrix

| Subsystem Layer              | Implementation Status                   | Verification Evidence                                                               | Field Deployment Criteria                                                                 |
| ---------------------------- | --------------------------------------- | ----------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| **77 GHz FMCW Radar**        | Physical ingest and perception pipeline | TI TLV, CAN/CAN FD target decoding, 100 Hz bounded ring buffer, DBSCAN, CV/CTRV EKF | Edge node link capture, vendor DBC mapping, site calibration, and packet-loss baseline    |
| **Radar Auto-Calibration**   | Implemented and unit tested             | Ground-plane RANSAC, lane-axis yaw, signed transform and approach polygons          | Capture site returns, pin the hardware signer, and approve residual error                 |
| **Camera-Radar Fusion**      | Implemented and unit tested             | GIoU + Mahalanobis Hungarian assignment, volatile buffer zeroization                | Ephemeral memory check (zero raw frames stored), optical-radar boresight alignment        |
| **Coordinated Max-Pressure** | Integrated into SUMO simulation         | Turning ratios, receiver capacity, 85% spillback threshold, transition matrix       | Ingestion of municipal corridor saturation flows and site-approved timing boundaries      |
| **Corridor MARL Engine**     | Deterministic training & evaluation     | Experience replay, decentralized Q-learning, IPPO actor-critic, offline evaluation  | Pre-trained corridor policy deployment operating inside the deterministic safety envelope |
| **Green-Wave Coordination**  | Implemented and unit tested             | Radar-measured platoon speed, travel-time arrival window, phase bias                | Corridor speed-limit calibration and progression band tuning across coordinated links     |
| **Inter-Node Peer Gossip**   | Validated UDP transport                 | Canonical serialization, monotonic sequence tracking, age checks, jitter fallback   | Encrypted municipal VLAN or direct wireless mesh (e.g. 5.8 GHz directional links)         |
| **NTCIP 1202 Gateway**       | Standards-aligned safety implementation | NTCIP 1202 v03B OIDs, SNMP/UDP integer transport, ring pairs, 500ms watchdog        | Hardware-in-the-Loop (HIL) test-bench validation with target NEMA TS2 / 2070 controller   |
| **Cabinet Relay & BIU I/O**  | Deterministic loopback implementation   | GPIO mapping, CRC-checked BIU frames, MMU interlock, accelerated 72-hour HIL        | Bind to approved isolated I/O hardware and repeat HIL against target cabinet              |
| **Solana DePIN State Layer** | Implemented and cross-language tested   | Bonded node accounts, live RPC client, mock ledger, challenge path, canonical roots | Hardware keypair provisioning, devnet node registration, and epoch state anchoring        |
| **Proof of Traffic Economy** | Deterministic accounting simulation     | Exact reward shares, adjacent-node volume checks, 20% slash, license burn model     | Municipal economic review, issuance policy, treasury controls, and on-chain authority     |
| **SUMO Corridor Simulation** | Microscopic benchmark runtime           | 4x4 grid and Ingolstadt corridor scenarios, fixed-time comparison, repeatable seeds | Municipal corridor network topology import and peak-hour traffic count calibration        |
| **Web Digital Twin & UI**    | Live local stream with replay fallback  | 10 Hz WebSocket gateway, validated client schema, 3D targets, responsive mesh view  | Secure edge-to-operator transport termination and deployed-node telemetry authorization   |

---

## 2. Safety Acceptance Gates

Before any edge node is connected to an active traffic signal controller cabinet, all six safety acceptance gates must pass:

1. **Timing Envelope Freeze**:
   - The municipal jurisdiction's approved signal timing sheet (minimum green, pedestrian clearance, speed-dependent yellow change, red clearance, and max green) is cryptographically locked into the controller configuration.
   - Under no circumstances can QVET decision outputs violate or shorten yellow change or red clearance intervals.

2. **Dual-Ring Barrier Interlock**:
   - The phase transition state machine enforces strict NEMA dual-ring barrier rules. Conflicting movements cannot be served simultaneously.
   - Pedestrian walk and clearance intervals take absolute precedence, holding conflicting vehicle phases.

3. **500 ms Watchdog and Fail-Safe Fallback**:
   - The NTCIP gateway requires a continuous heartbeat every 500 ms.
   - If a heartbeat is missed, or if the edge inference process encounters an error, all remote phase holds and omits are immediately released, reverting the intersection to cabinet-local coordination without interrupting traffic flow.

4. **Hardware-in-the-Loop (HIL) Bench Validation**:
   - The QVET Node connects to a bench-mounted traffic controller running identical firmware to the field target.
   - The test bench subjects the controller to 72 continuous hours of simulated peak-hour demand, emergency vehicle preemption, and edge network drops to verify zero conflict-monitor trips.
   - The accelerated software loopback must report zero MMU conflict trips and recovery of every injected heartbeat fault within 500 ms before cabinet-specific bench testing begins.

5. **Non-Intrusive Shadow Mode**:
   - The node is installed at the intersection with sensors active, running perception, state estimation, and queue-pressure optimization.
   - Signal recommendations are logged and compared against existing actuated controller decisions without writing commands to the cabinet.

6. **Municipal Traffic Engineering Sign-Off**:
   - Formal engineering review of shadow-mode performance telemetry, conflict monitor logs, and fail-safe rollback procedures with designated municipal operations staff.

---

## 3. Cybersecurity & Hardware Identity Protocol

- **Hardware-Rooted Node Identity**: Each physical QVET Node generates an Ed25519 keypair derived from its onboard secure cryptoprocessor, registering its unique hardware ID on Solana via `register_node`.
- **Isolated Control VLAN**: Controller communication occurs exclusively over an isolated, physically segregated Ethernet interface or IEEE 802.1Q tagged management VLAN.
- **Corridor Gossip Authenticity**: Inter-node UDP gossip packets carry monotonic sequence counters, timestamps, and node signature digests to eliminate replay attacks.
- **Fail-Safe Air-Gapping**: In the event of wide-area network partition or RPC endpoint unavailability, local intersection safety and edge-to-edge corridor coordination operate completely autonomously.

---

## 4. Edge Privacy Invariants

- **Volatile In-Memory Processing**: Camera frames are processed strictly in GPU/CPU volatile RAM. Bounding box crops containing human faces or license plates are never persisted to disk or transmitted across external networks.
- **Immediate Memory Zeroization**: Pixel buffers are zeroized upon completion of feature extraction.
- **Kinematic-Only Data Export**: Only aggregate vehicle counts, classified speed distributions, and lane queue densities are stored in telemetry logs or state commitments.

---

## 5. Verification Suite

The automated commissioning command is:

```bash
python -m qvet_demo.cli.qvet preflight --field --simulated-sensor --rpc mock://localnet --output outputs/preflight_report.json
```

This loopback command proves all six software gates and produces a signed report, but records `fieldReady: false`. Replace the simulated radar with `--radar-udp-host` and `--radar-udp-port`, select the field camera with `--camera-device`, use the approved RPC endpoint, and sign with the provisioned hardware keypair to produce field evidence. The preflight report does not override the separate cabinet-specific HIL and municipal sign-off gates.

All core software subsystems pass continuous verification:

```bash
# TypeScript, Solana Protocol, and Web Visualizer
npm run format:check
npm run lint
npm run typecheck
npm run test:solana
npm run build
npm run test:e2e:chromium

# Python Edge Intelligence, NTCIP Gateway, and SUMO Simulation
python -m unittest discover -s tests -p "test_*.py"
python -m qvet_demo.cli.qvet --help
python -m qvet_demo.cli.qvet simulate --scenario 4x4 --duration 60
python -m qvet_demo.cli.qvet attest --verify outputs/solana_epoch_commitment.json
python -m qvet_demo.cli.qvet solana register-node --rpc mock://localnet --intersection-id QVET-NODE-001 --mock
python -m qvet_demo.cli.qvet hil run --hours 72 --fail-safe-check
python -m qvet_demo.cli.qvet calibrate --mounting-height 7.0 --auto-align --output outputs/calibration_profile.json
python -m qvet_demo.cli.qvet tokenomics simulate --nodes 64 --epochs 1440 --municipal-burn 500
python -m qvet_demo.cli.qvet preflight --field --simulated-sensor --rpc mock://localnet
```
