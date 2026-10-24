# QVET System Architecture

QVET is an edge-computed traffic intelligence system. Each intersection remains capable of local sensing and safe local control. Adjacent nodes exchange short-lived corridor state for coordination, while selected 60-second epoch records can be committed to Solana for shared identity and auditability.

Solana is not in the safety-critical control loop. A traffic phase transition never waits for a block, transaction, RPC endpoint, or public network response.

## Runtime boundaries

```mermaid
flowchart TB
    RADAR[77 GHz radar point cloud] --> CLUSTER[Clutter filter and DBSCAN]
    CLUSTER --> TRACK[CV or CTRV EKF tracking]
    CAMERA[Volatile camera inference] --> FUSION[Calibrated metadata fusion]
    TRACK --> FUSION
    FUSION --> STATE[Lane and corridor state]

    STATE --> PRESSURE[Coordinated max-pressure]
    PEERS[Neighbor gossip state] --> PRESSURE
    PRESSURE --> SAFETY[Ring-barrier safety envelope]
    SAFETY --> CABINET[NTCIP or detector-rack cabinet transport]

    STATE --> EPOCH[60-second epoch builder]
    PRESSURE --> EPOCH
    EPOCH --> HASH[Canonical JSON and SHA-256]
    HASH --> SOLANA[Solana state commitment]

    CABINET -. heartbeat timeout .-> LOCAL[Local actuated or fixed-time fallback]
    PEERS -. stale or jittery .-> PRESSURE
```

The implementation is split into independent packages so that heavy perception or simulation dependencies do not enter the web client or the on-chain program.

| Boundary                        | Package                                     | Responsibility                                                                                                      |
| ------------------------------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Radar perception                | `qvet_demo/perception/radar/`               | TI TLV and CAN packet drivers, bounded ingest, clustering, synthetic streams, CV and CTRV EKF tracking              |
| Camera-radar fusion             | `qvet_demo/perception/fusion/`              | GIoU and Mahalanobis costs, Hungarian assignment, privacy-safe fused tracks                                         |
| Decision engine                 | `qvet_demo/decision_engine/`                | Coordinated max-pressure, receiver storage penalties, green-wave windows, Q-learning and independent PPO primitives |
| Corridor network                | `qvet_demo/network/`                        | Validated canonical messages, asynchronous UDP broadcast, peer age and jitter health                                |
| City mesh topology              | `qvet_demo/network/mesh/`                   | Grid, arterial, irregular graphs, signed gossip, packet fault simulation, dynamic corridor discovery                |
| Hierarchical intelligence       | `qvet_demo/decision_engine/asi/`            | Hardware reflex, local edge policy, green-wave mesh, macro spillback balancing, signed emergency routes             |
| Controller integration          | `qvet_demo/integration/ntcip/`              | NTCIP 1202 objects, SNMP/UDP transport, dual-ring phase envelope, clearance timing, watchdog                        |
| Cabinet hardware I/O            | `qvet_demo/integration/hardware/`           | GPIO detector calls, logical BIU SDLC frames, MMU conflict interlock, accelerated HIL loopback                      |
| Hardware-software interface     | `docs/HARDWARE_SOFTWARE_INTERFACE.md`       | Canonical multi-radar fusion, IntersectionStateV1, ControlProposalV1, and safety gateway contracts                  |
| Simulation                      | `qvet_demo/simulation/`                     | Deterministic SUMO scenarios and fixed-time comparison                                                              |
| Attestation                     | `qvet_demo/telemetry/solana_attestation.py` | Canonical epoch payloads, SHA-256 commitments, local artifact audit                                                 |
| On-chain protocol               | `solana/programs/qvet_protocol/`            | Node registration, epoch commitment storage, audit verification state                                               |
| Operator console & digital twin | `app/`, `components/`, `lib/`               | Interactive 3D visualizer, validated radar stream client, Solana explorer, and TypeScript DePIN utilities           |
| Live telemetry gateway          | `qvet_demo/telemetry/stream_server.py`      | RFC 6455 handshake, 10 Hz privacy-safe snapshots, physical radar state, deterministic replay                        |

## Perception pipeline

### Radar

`RadarPoint` represents the native FMCW target dimensions used by the processing pipeline:

- range in meters
- azimuth and elevation in radians
- radial Doppler velocity in meters per second
- radar cross section and signal-to-noise ratio

`TiMmWavePacketDecoder` validates the TI synchronization word, fixed frame header, declared packet length, TLV boundaries, object counts, Cartesian point records, side information, and optional QVET RCS extension before creating a `RadarFrame`. Corrupt or truncated packets are rejected before entering perception. `TiSerialPacketSource` frames an asynchronous UART byte stream, while `TiUdpPacketSource` accepts one complete packet per Ethernet datagram. `RadarBinaryCaptureDecoder` reads the governed physical fixture container with TI TLV, Classical CAN, and CAN FD sub-block tags, monotonic sensor timestamps, bounded payload lengths, and CRC32 integrity checks.

`CanRadarDecoder` accepts Linux SocketCAN records from Classical CAN or CAN FD. CAN FD carries a complete target in one frame. Classical CAN uses paired kinematic and quality frames keyed by target ID. The QVET CAN target profile covers range, azimuth, elevation, Doppler velocity, SNR, and RCS; field integrations map the radar vendor's governed DBC into this profile. `SocketCanRadarSource` preserves the Linux 16-byte CAN and 72-byte CAN FD ABI boundaries.

`RadarIngestDriver` stores decoded packets in a fixed-capacity circular deque. It counts sequence gaps reported by the sensor separately from local overwrites caused by a slow consumer. The ingest path performs no polling sleep and supports a 100 Hz producer. `SyntheticRadarFrameSource` supplies seeded heavy-rain clutter at the same 100 Hz boundary when physical transport is absent.

`RadarDbscan` rejects configurable low-SNR, ground-level, and out-of-range returns before deterministic density clustering. `MultiObjectTracker` estimates `[x, y, vx, vy]` with a four-state Kalman filter. It supports constant-velocity and constant-turn-rate prediction and exposes the lifecycle `tentative -> confirmed -> coasted -> deleted`.

`SyntheticRadarGenerator` accepts an explicit seed and generates repeatable target clouds plus rain, snow, fog, and clear-weather clutter profiles to validate algorithms and edge perception resilience across severe operational environments.

`RadarAutoCalibrator` uses deterministic RANSAC and singular-value refinement over stationary returns. The known mast height disambiguates the road surface from parallel raised clutter. The recovered ground normal provides pitch and roll; the dominant non-ground lane axis provides yaw. The resulting rigid transform projects spherical radar measurements into intersection coordinates and is serialized with a ground homography, approach polygons, Ed25519 signer identity, and signature in `calibration_profile.json`.

### Camera-radar fusion and privacy

The fusion boundary accepts camera detections and radar tracks that have already been projected through a calibrated camera-radar transform. It builds a global cost matrix from generalized IoU and Mahalanobis distance, then applies deterministic Hungarian assignment.

The output is a metadata-only `FusedTrack`: track ID, 3D centroid, bounding volume, approach lane, velocity, class, confidence, and association cost. Pixel buffers are not accepted by the fusion API. `VolatilePixelBuffer` explicitly zeroizes a mutable frame when its inference scope closes and rejects serialization.

## Quantum Verse decision path

For movement from incoming lane `l` to receiver lane `k`, phase pressure is:

```text
incoming_weight * incoming_queue
  - outgoing_weight * outgoing_queue * turning_ratio
```

The controller sums movement pressure for each phase. If a receiver lane exceeds the configured 85 percent storage threshold, a continuous spillback penalty reduces the phase score. The phase selector then applies the allowed transition matrix and optional corridor progression bias before choosing an action.

The SUMO adaptive runtime uses this capacity-aware implementation. The earlier observation-only heuristic remains as a compatibility fallback when a simulation adapter does not expose controlled-link and lane-capacity data.

### Multi-agent learning contracts

`CorridorObservation` contains local queues, upstream arrivals, phase elapsed time, neighbor phases, and neighbor message ages. The repository includes:

- seeded experience replay
- decentralized tabular Q-learning
- an independent clipped actor-critic update exposed as `IndependentPpoPolicy`
- a deterministic offline evaluation report
- a multi-objective reward for delay, wait-time variance, emissions proxy, and progression coherence

These algorithmic primitives provide reproducible training and offline policy evaluation environments for corridor agents operating within the deterministic safety envelope.

### Green-wave coordination

`GreenWaveCoordinator` derives travel time from radar-measured platoon speed and corridor distance. It maps the predicted arrival into a virtual progression window within the signal cycle. The resulting bias can influence safe phase selection but cannot bypass minimum green, pedestrian clearance, yellow, all-red, or ring-barrier constraints.

### Four-tier city decision path

`HierarchicalAsiEngine` executes four ordered boundaries at every intersection. Tier 1 releases control when the 500 ms heartbeat expires and preserves minimum phase timing. Tier 2 fuses radar-weighted and optical kinematics into local capacity-aware pressure control. Tier 3 derives progression offsets from authenticated neighbor velocities. Tier 4 backpropagates downstream saturation into a feeder metering factor before receiver storage crosses into gridlock.

Emergency routes use deterministic Ed25519 priority tokens issued by a trusted municipal authority. The coordinator verifies signature, validity interval, route integrity, and one-time nonce before activating each route node in sequence. Once the last node reports clearance, ordinary decentralized coordination is restored without retaining camera frames or vehicle imagery.

## Corridor gossip

`CorridorSyncMessage` carries:

- node ID, microsecond timestamp, and monotonic sequence
- active phase pair and phase elapsed time
- outgoing platoon size, ETA, and mean speed
- normalized receiver backpressure
- emergency preemption status

Messages use strictly validated canonical JSON over asynchronous UDP. Boolean values,
numeric strings, and fractional values are rejected from integer fields. `PeerStateTable`
rejects reordered packets and monitors age and exponentially weighted jitter. Missing,
stale, or over-jitter peers switch the decision mode to `local_max_pressure`; local
sensing and cabinet safety continue.

The direct `CorridorSyncMessage` UDP path does not authenticate peers and remains an
isolated-network prototype. The separate deterministic `GossipMeshSimulator` signs and
verifies packets with Ed25519 node identities. Do not treat simulation signatures as
authentication for the UDP transport.

`CityGraph` supports square grids, linear arterials, and explicitly supplied irregular road networks. Directed segments carry coordinates, lane capacity, lane count, speed limit, distance, and derived travel time. `GossipMeshSimulator` uses seeded packet loss and 5 to 50 ms latency distributions so results remain reproducible. Nodes discover temporary coordinated corridors by connecting neighbors whose platoon velocities remain correlated and whose pressure gradient stays within the configured operating band.

## NTCIP controller gateway

The gateway implements integer GET and SET operations over an SNMPv1 UDP transport for the NTCIP 1202 v03B phase status and phase control groups. It models phase omit, hold, force-off, vehicle call, and pedestrian call objects.

The command state machine enforces:

- configured concurrent phase pairs for a dual-ring cabinet
- minimum green before termination
- speed-adjusted yellow bounded by configured minimum and maximum values
- red clearance before the next green pair
- pedestrian clearance holdoff
- release of every remote control object after a 500 ms heartbeat timeout

Starting the gateway seeds the watchdog from the monotonic clock. A stale command request,
a heartbeat gap at or beyond the configured threshold, or clock regression releases every
remote phase control and declares `local_fallback`. Cabinet configuration, not QVET,
determines the local actuated or fixed-time plan that then operates.

The gateway targets municipal NEMA TS2 and Type 170/2070 traffic controller cabinets via
NTCIP 1202 protocols. Repository tests cover deterministic and loopback behavior. Physical
cabinet compatibility and live commissioning remain external verification requirements.

### Cabinet relay and BIU adapter

`CabinetIoAdapter` maps an approved concurrent phase pair to isolated detector-rack contact closures and a CRC-validated logical BIU detector-call frame. The MMU-style interlock validates the complete phase pair before changing any contact. A conflicting request is counted as an interlock prevention and leaves the prior safe state unchanged. If a write-back check ever observes an invalid asserted pair, every contact is released and the event is counted as an MMU conflict trip.

Both loopback and field drivers implement the same `CabinetBackend` contract. `FieldCabinetBackend` accepts jurisdiction-approved GPIO contact and serial transport callables, while `InMemoryCabinetBackend` records the identical writes for deterministic tests. The interlock and watchdog therefore remain above vendor-specific I/O drivers.

The hardware watchdog evaluates the last edge heartbeat against an exact 500 ms boundary. Expiry releases all GPIO contacts, transmits an empty BIU call mask, and marks cabinet-local fallback active. `qvet hil run --hours 72 --fail-safe-check` advances virtual time through 4,320 minute-resolution control cycles, seeded sensor noise, packet loss, injected conflicts, and watchdog faults without waiting 72 wall-clock hours.

## Solana attestation

Python and TypeScript use the same governed commitment vectors in `tests/fixtures/commitment-vectors.json`. Payload keys are sorted by ordinal string order, values use compact UTF-8 JSON, and SHA-256 produces a 32-byte digest for state, action, and telemetry payloads.

The CLI verifies artifacts locally and can submit the same governed bytes through Solana JSON-RPC:

```bash
python -m qvet_demo.cli.qvet attest --verify outputs/solana_epoch_commitment.json
python -m qvet_demo.cli.qvet solana register-node --rpc mock://localnet --intersection-id QVET-NODE-001 --mock
python -m qvet_demo.cli.qvet solana commit-epoch --rpc mock://localnet --artifact outputs/solana_epoch_commitment.json --mock
```

Local verification confirms payload-to-digest integrity, which anchors to the Solana DePIN program (`solana/programs/qvet_protocol/`) for on-chain node registration, state commitment recording, and verifiable municipal auditing. The Python client derives protocol PDAs, constructs Anchor instruction bytes, simulates signed live operations before sending, waits for confirmed status, and verifies account ownership plus the Anchor discriminator before decoding on-chain data.

Node registration creates an SPL token vault at `[b"vault", node_account]`, transfers collateral from the operator token account, and records the mint and vault bump in `NodeAccount`. Conflict verification moves the bounded slash through signed token-program CPI calls to the challenger and protocol reserve accounts. Corridor commitments include a 32-byte aggregate root. `verify_corridor_leaf` checks ordered sibling proofs on-chain with the same domain-separated parent hash used by Python and TypeScript.

Each registered node records bonded collateral, verified-epoch uptime credits, and a slash counter. `challenge_commitment` accepts a conflicting 32-byte state root from the municipal operator authority or an active adjacent node. A commitment can be challenged once. The protocol transfers a 20 percent slash to the configured operator authority and moves the target node to `Degraded` or `Suspended` according to its strike count and remaining collateral.

The web corridor explorer uses the same account layout and canonical SHA-256 rules. Demo Replay provides deterministic edge payloads for one-click root recomputation. Devnet Live polls confirmed program accounts and their latest transaction signatures without importing signer code into the browser.

## Commissioning preflight and live digital twin

`qvet preflight --field` runs six isolated gates: radar link metadata, volatile optical memory, cabinet GPIO and SDLC loopback, adjacent-node UDP latency, Solana confirmed-slot latency, and MMU conflict rejection. Every gate records measurements plus an explicit evidence mode. The canonical report is signed with Ed25519 and written to `outputs/preflight_report.json`; signature verification fails if any measurement or status changes.

`DigitalTwinStreamServer` uses `asyncio.start_server` to complete an RFC 6455 browser handshake and broadcast compact JSON snapshots at 10 Hz. Each snapshot contains only transformed target coordinates, scalar velocity, active signal phase, and normalized corridor pressure. `RadarTelemetryState` accepts a parsed `RadarFrame`, never a raw packet or camera buffer. The React client validates the schema and every numeric target field before updating either the 3D node scene or city-mesh radar view. A failed local connection transitions visibly to seeded deterministic replay.

The browser corridor explorer uses Wallet Standard discovery for Phantom and Solflare. It reads the connected operator balance and derived node account, builds Anchor account metas from public deployment configuration, presents a transaction review, and delegates signing to the wallet. Local burner keys are available only against a localhost validator and never leave volatile browser memory.

For city-scale epochs, `CorridorMerkleTree` sorts node leaves by node ID, hashes each node ID and 32-byte state root with a leaf domain, and hashes child pairs with a distinct parent domain. Odd levels duplicate the final hash. Python and TypeScript implement the same construction and verify inclusion paths against one 32-byte corridor root. The mock Solana ledger records the aggregate root, node count, epoch, confirmed signature, and slot for deterministic offline demonstrations.

`deploy/Dockerfile.edge`, `deploy/docker-compose.yml`, and `deploy/qvet-node.service` define the field runtime boundary. The image runs as UID 10001 on a read-only root filesystem, uses tmpfs for volatile buffers, restricts serial access to `/dev/ttyUSB0`, and accesses `can0` as a Linux network interface. The edge daemon emits systemd readiness and 250 ms watchdog notifications, while its in-process 500 ms cabinet watchdog releases phase calls before restart.

### Proof of Traffic settlement

`ProofOfTrafficEngine` reconciles self-reported cleared traffic with adjacent-node counts by accepting the lower verified count. It combines that value with consecutive epoch uptime and corridor progression efficiency using governed decimal weights. Daily emissions are allocated in integer atomic units with a deterministic largest-remainder pass, which guarantees the distributed total equals the configured emission exactly.

A state discrepancy or invalid transition claim makes the affected proof ineligible for that settlement and applies a single 20 percent collateral slash. The municipal license model converts a fiat or supported stablecoin fee at an explicit token reference price and reports the atomic units to burn. This module is a deterministic accounting and scenario engine. Actual token mint and burn authority remains an on-chain protocol concern and is not exercised by the simulator.

## Failure behavior

| Failure                                         | Required behavior                                                                    |
| ----------------------------------------------- | ------------------------------------------------------------------------------------ |
| Radar or fusion state unavailable               | Hold or return control according to the local safety policy                          |
| Neighbor packet stale or jitter above threshold | Continue with local max-pressure                                                     |
| Decision heartbeat older than 500 ms            | Release remote NTCIP controls and use cabinet-local operation                        |
| Conflicting detector-rack phase request         | Reject before changing GPIO or BIU outputs                                           |
| Solana RPC or network unavailable               | Continue traffic control locally and queue the audit record outside the control loop |
| Malformed gossip packet                         | Reject before it enters peer state                                                   |
| Malformed or truncated radar packet             | Reject before it enters the circular perception buffer                               |
| Radar producer outpaces consumer                | Overwrite the oldest bounded entry and increment local overflow telemetry            |
| Digital-twin stream unavailable                 | Keep edge operation unchanged and render deterministic browser replay                |
| Commitment payload changed                      | Local audit returns the mismatched digest name and a nonzero CLI status              |

## Authoritative references

- NTCIP published standards and NTCIP 1202 v03B: https://www.ntcip.org/document-numbers-and-status/
- NTCIP 1202 v03B object definitions: https://www.ntcip.org/file/2024/02/NTCIP-1202v03.35e-aspublished.pdf
- FHWA ring-and-barrier guidance: https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter4.htm
- FHWA clearance interval guidance: https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter5.htm
- FHWA Traffic Signal Program Handbook: https://ops.fhwa.dot.gov/publications/fhwahop23041/fhwahop23041.pdf
- Solana SPL Token burn semantics: https://solana.com/docs/tokens/basics/burn-tokens
- Helium burn-and-mint model: https://docs.helium.com/tokens/hnt-token/
- Hivemapper reward types: https://docs.hivemapper.com/honey-token/earning-honey/reward-types/
- TI mmWave TLV packet and point-cloud format: https://software-dl.ti.com/ra-processors/esd/MMWAVE-L-SDK/05_04_00_01/exports/api_guide_xwrL64xx/MMWAVE_DEMO.html
- Linux SocketCAN and CAN FD userspace ABI: https://docs.kernel.org/networking/can.html
- WebSocket browser API and connection lifecycle: https://developer.mozilla.org/en-US/docs/Web/API/WebSocket/WebSocket
- Python asynchronous stream server API: https://docs.python.org/3/library/asyncio-stream.html#asyncio.start_server
- Solana `getSlot` RPC method: https://solana.com/docs/rpc/http/getslot

## Related documentation

- [PILOT_READINESS.md](PILOT_READINESS.md)
- [DEMO_GUIDE.md](DEMO_GUIDE.md)
- [DEPIN_SPECIFICATION.md](DEPIN_SPECIFICATION.md)
