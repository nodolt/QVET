# QVET Autonomy: R&D Lineage, Sensor Bench History, and Monorepo Integration

This document records the engineering provenance and timeline of the QVET Autonomy track, tracing its development from early vehicle-mounted RF capture prototypes to its consolidation into the primary QVET monorepo.

---

## 1. Technological Heritage: One Core Platform, Two Commercial Vectors

QVET was founded on a unified physical perception thesis: high-frequency 76-81 GHz FMCW radar provides reliable, all-weather kinematic data that optical and lidar sensors fail to maintain under precipitation, dust, fog, or direct glare.

From inception, this core sensing engine supported two distinct commercial applications:

1. **B2G Vector (QVET Traffic)**: Fixed roadside infrastructure mounted on intersection mast-arms, running max-pressure algorithms, NEMA TS2 / NTCIP 1202 controller gateways, and corridor progression for municipal departments of transportation.
2. **B2B Vector (QVET Autonomy)**: Mobile vehicle-mounted sensor pods capturing dense RF reflections as vehicles navigate roads, building fresh WorldGraph maps and human driving behavior libraries for autonomous vehicles, delivery robots, and mapping providers.

Both products share the identical core radar point models, clutter rejection filters, constant-turn-rate EKF trackers, and coordinate geometry math, while deploying dedicated Solana settlement mechanisms tailored to each market vector.

---

## 2. Chronological Provenance and Engineering Milestones

### Phase A: Mobile RF Capture Feasibility (June - July 2026)

_Internal Research Track (`qvet-mobile-rf`)_

- **Vehicle Mount Kinematics**: Evaluated roof-mounted radar front-ends with integrated GNSS and 6-DoF MEMS IMU sensors. Modeled and benchmarked multipath reflections from vehicle hood surfaces and road spray.
- **Coordinate Transformation Chain**: Defined the formal transformation hierarchy: `radar_sensor` -> `device_body` -> `vehicle_body` (rear axle reference) -> local ENU (East-North-Up tangent plane) -> WGS84 global coordinates.
- **Benchmark Evaluation**: Analyzed point cloud characteristics against public automotive radar datasets (nuScenes radar, View-of-Delft, RadarScenes) to benchmark doppler velocity resolution and false-alarm rates.

### Phase B: Contract Formulation and Schema Freezing (August 2026)

_Contract-First Interface Design_

- **Typed Mobile Contracts**: Implemented canonical dataclasses for `MobilePoseV1`, `ObservationChunkV1`, and `MobileObservationV1` with nanosecond timestamp precision and strict confidence metrics.
- **Draft 2020-12 JSON Schemas**: Published formal JSON schemas ensuring validation parity across Python ingest pipelines and external consumer APIs.
- **Perception Adapter**: Implemented `QvetRadarAdapter` converting core `RadarFrame` points into standardized SI units without importing stationary traffic controller semantics.
- **Drive-Log Fixtures**: Generated seeded mobile RF session logs and bench fixtures validating chunk sequencing, CRC-32/SHA-256 payload checksums, and base64 transport encoding.

### Phase C: WorldGraph and Behavior Extraction Architecture (September 2026)

_Spatial Indexing and Economic Layer_

- **Discrete Global Grid Partitioning**: Integrated Uber H3 hierarchical hexagonal indexing for coverage tracking, freshness scoring, and mapping mission boundaries.
- **Behavior Intelligence**: Defined typed contracts for human driving telemetry (`BehaviorEventV1`), classifying trajectory patterns into explainable primitives: `STOP`, `ACCELERATE`, `DECELERATE`, and `TURN`.
- **Solana B2B Payments Architecture**: Designed `SOLANA_PAYMENTS.md` specifying stablecoin mission funding, contributor reward quotes, and atomic settlement receipts via `@solana/kit`.

### Phase D: Monorepo Consolidation and Boundary Guarding (October 2026)

_Unified Repository Integration_

- **Package Migration**: Merged the standalone research workspace into the primary QVET monorepo under `qvet_autonomy/`, `schemas/autonomy/`, and `tests/autonomy/`.
- **Architectural Boundary Enforcement**: Added AST-based static boundary guards (`tests/autonomy/test_boundary.py`) to verify that autonomy code never imports traffic controller abstractions, NEMA phases, NTCIP gateways, or cabinet loopback hardware.
- **Unified CLI Dispatcher**: Implemented `qvet-autonomy` CLI exposing `status`, `capture-fixture`, `replay`, `build-world`, and `missions`.

---

## 3. Repository Boundary Invariants

The integration of QVET Autonomy into the main monorepo enforces three immutable boundaries:

1. **Shared Perception, Isolated Decisions**: Autonomy reuses `qvet_demo.perception.radar.models.RadarFrame` and mathematical filters. It must never import `qvet_demo.decision_engine` or `qvet_demo.integration`.
2. **Zero Biometrics in Both Tracks**: Camera data (when present on municipal poles or mobile pods) exists only in volatile memory with immediate zeroization. Raw images, license plates, and face crops are never persisted.
3. **Dual Solana Roles**:
   - Traffic uses Solana Anchor programs (`qvet_protocol`) for node collateral bonding and 60-second corridor Merkle state roots.
   - Autonomy uses Solana (`qvet_marketplace`) for commercial stablecoin escrow, mapping mission payouts, and machine-to-machine data access receipts.
