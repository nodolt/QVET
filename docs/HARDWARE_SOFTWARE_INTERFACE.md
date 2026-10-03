# QVET Hardware-Software Interface Specification

## Recommended architecture for the QVET Node and the boundary to Quantum Verse

Status: engineering design proposal based on the current QVET repository documentation, October 2026.

This document intentionally keeps Quantum Verse itself out of scope. It defines everything around it: sensing hardware, edge compute, calibration, perception, state normalization, controller feedback, inter-node networking, safety gateway, hardware identity, telemetry, audit, data contracts, timing, failure behavior, and a repo implementation plan.

---

## 1. Core architectural rule

Quantum Verse must never know which radar vendor, packet format, traffic controller brand, or cabinet type is installed.

The physical system should be split into five contracts:

1. Sensor transport -> canonical perception frames.
2. Perception -> canonical intersection state.
3. Canonical intersection state -> Quantum Verse.
4. Quantum Verse -> control proposal.
5. Control proposal -> deterministic safety gateway -> controller-specific adapter.

This separation is the most important software decision for QVET. It lets the team replace radar hardware, add cameras, support new controller standards, and deploy in different countries without retraining or rewriting the decision engine.

---

## 2. Recommended physical QVET Node

### 2.1 Standard four-leg intersection

| Subsystem                 | Recommended pilot architecture                                                                                                                         | Purpose                                                                         |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
| Radar sensing             | 4 x 76-81 GHz FMCW radar heads, one oriented toward each approach                                                                                      | Full intersection coverage with overlapping sectors                             |
| Radar silicon             | TI IWR2944-class for production exploration; IWR/AWR1843-class EVMs remain useful for early traffic-monitoring experiments                             | 4TX/4RX radar, on-sensor DSP/HWA, industrial interfaces                         |
| Edge computer             | Jetson Orin NX 16 GB class for pilot; industrialized module/carrier for field use                                                                      | Multi-radar fusion, tracking, optional vision, state aggregation, Quantum Verse |
| Rugged production compute | Consider Jetson AGX Orin Industrial or an equivalent industrial Linux computer when -40 C class operation, ECC memory, and long lifecycle are required | Harsh outdoor deployments                                                       |
| Safety gateway            | Separate minimal controller-gateway process plus independent watchdog/I/O controller                                                                   | Prevent ML/runtime failures from becoming cabinet failures                      |
| Secure identity           | Secure element with Ed25519 support, e.g. NXP EdgeLock SE050-class                                                                                     | Device identity, calibration signing, peer message signing                      |
| Networking                | Managed industrial Ethernet switch, VLAN support, PTP hardware timestamp support; optional cellular backhaul                                           | Separate sensor, controller, peer, and management traffic                       |
| Controller interface      | Ethernet NTCIP/other vendor protocol first; isolated detector/relay/BIU adapter only when required                                                     | Retrofit existing controllers                                                   |
| Time source               | IEEE 1588 PTP on the intersection LAN; GNSS/PPS optional for corridor grandmaster                                                                      | Consistent multi-sensor and multi-node timestamps                               |
| Storage                   | Industrial NVMe/eMMC for software, calibration, aggregate logs and replay fixtures                                                                     | No raw camera persistence                                                       |
| Power                     | Cabinet AC -> industrial 24/48 V DC PSU, surge protection, grounding, backup ride-through                                                              | Stable roadside operation                                                       |
| Enclosure                 | IP66/IP67 sensor enclosures and weatherproof edge enclosure with thermal management                                                                    | Rain, dust, heat, cold, condensation                                            |
| Optional camera           | One or more IP/CSI cameras, local volatile inference only                                                                                              | Classification/validation, not required for radar-primary control               |

A "QVET Node" should mean one intersection edge system. It may contain several radar heads. The software should never assume one physical radar equals one QVET Node.

### 2.2 Range and field-of-view reality

Do not encode "300 m, 360 degrees" as a hardware invariant.

A TI traffic-monitoring reference design using IWR1843-class radar demonstrates roughly 100 degree field of view and 5 m to 180 m range. 360-degree coverage is therefore naturally a multi-radar problem.

For QVET, define two sensing zones:

| Zone                      | Goal                                                                   | Suggested hardware behavior                                                  |
| ------------------------- | ---------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Intersection / queue zone | High-confidence detection from stop line through the main queue region | Wide sector, higher angular resolution, 0-120/180 m class                    |
| Approach / platoon zone   | Earlier arrival and platoon ETA for green-wave coordination            | Optional narrower long-range profile/head; validate 180-300 m experimentally |

If 300 m becomes a product requirement, it should be proven with the exact antenna, chirp profile, mounting height, target RCS, weather, and roadside geometry. Do not make the decision engine depend on 300 m availability.

---

## 3. Physical data path

```text
Radar RF
  -> ADC
  -> range / Doppler / angle processing on radar SoC
  -> CFAR detections / point cloud
  -> vendor transport (Ethernet TLV or CAN-FD)
  -> QVET sensor adapter
  -> RadarFrameV1
  -> calibration transform
  -> clutter rejection
  -> clustering
  -> per-sensor tracking
  -> multi-radar association and de-duplication
  -> TrackFrameV1
  -> lane / movement map matching
  -> queue + arrival + capacity aggregation
  -> IntersectionStateV1
  -> Quantum Verse

Quantum Verse
  -> ControlProposalV1
  -> deterministic SafetyEnvelope
  -> ControllerCommandV1
  -> NTCIP / OCIT / vendor adapter / isolated legacy I/O
  -> traffic controller

Traffic controller
  -> ControllerFeedbackV1
  -> IntersectionStateV1
```

Raw radar packets and raw camera frames are hardware/perception concerns. Quantum Verse should never consume them.

---

## 4. Radar input contract

### 4.1 Vendor-native transport

For TI-style point-cloud output, the native wire data commonly contains a packet/frame header and TLVs. Point-cloud data can provide x/y/z Cartesian position and radial velocity, with side information such as SNR and noise.

QVET should support multiple adapters:

- TI TLV over UART/serial.
- TI/custom TLV over UDP/Ethernet.
- CAN-FD object/target frames.
- Replay fixture from binary capture.
- Future commercial radar vendor adapters via DBC, protobuf, SDK, or Ethernet API.

Do not make `TiMmWavePacketDecoder` the system-wide data model. It is only one adapter.

### 4.2 Canonical `RadarPointV1`

```json
{
  "sensor_id": "RADAR-NORTH-01",
  "frame_seq": 248811,
  "sensor_time_ns": 1780662000123456789,
  "host_rx_monotonic_ns": 9023810238123,
  "x_m": 14.23,
  "y_m": -3.41,
  "z_m": 0.62,
  "radial_velocity_mps": -8.42,
  "snr_db": 18.6,
  "noise_db": 4.1,
  "rcs_dbsm": 7.2,
  "quality_flags": 3
}
```

Every physical adapter must convert its vendor data into SI units before the rest of QVET sees it.

### 4.3 Canonical `RadarFrameV1`

```json
{
  "schema": "qvet.radar_frame/1",
  "sensor_id": "RADAR-NORTH-01",
  "frame_seq": 248811,
  "sensor_time_ns": 1780662000123456789,
  "host_rx_monotonic_ns": 9023810238123,
  "clock_uncertainty_us": 85,
  "calibration_id": "cal:NORTH:2026-10-03:4",
  "points": [],
  "packet_loss_since_last": 0,
  "decoder_errors_since_last": 0,
  "sensor_health": "ok"
}
```

Use monotonic time for local control logic. Use synchronized UTC/PTP time for cross-node correlation and audit.

---

## 5. Time synchronization

Multi-radar fusion without a shared concept of time will create false duplicates and position errors.

At 30 m/s, a 10 ms timestamp error equals 0.30 m of vehicle movement. That is already meaningful near stop lines and during track-to-track fusion.

Recommended policy:

| Boundary                         | Target                                                                                     |
| -------------------------------- | ------------------------------------------------------------------------------------------ |
| Radar heads within one node      | <= 1 ms relative timestamp error if hardware supports it; otherwise measure and compensate |
| Edge node to controller feedback | <= 10 ms timestamp consistency target                                                      |
| Adjacent QVET nodes              | <= 5 ms preferred; <= 20 ms acceptable for platoon-level coordination                      |
| Audit/cloud                      | Millisecond accuracy is sufficient; never use cloud time for control                       |

PTP should be the preferred intersection/corridor synchronization method. Record `clock_offset_us` and `clock_uncertainty_us` in health telemetry. If uncertainty exceeds a threshold, reduce confidence in cross-sensor and cross-node fusion rather than silently using bad timestamps.

---

## 6. Calibration and coordinate frames

Every radar head needs a signed calibration profile. A profile should contain:

| Field                      | Meaning                                 |
| -------------------------- | --------------------------------------- |
| `sensor_id`                | immutable hardware identity             |
| `intersection_id`          | installation identity                   |
| `mount_xyz_m`              | mounting position in intersection frame |
| `roll_pitch_yaw_rad`       | sensor orientation                      |
| `T_sensor_to_intersection` | 4x4 rigid transform                     |
| `ground_plane`             | fitted road plane                       |
| `approach_polygons`        | spatial polygons for each approach      |
| `lane_polygons`            | lane geometry                           |
| `stop_lines`               | stop-line segments                      |
| `crosswalk_polygons`       | pedestrian zones                        |
| `valid_range_m`            | accepted sensing range                  |
| `valid_azimuth_rad`        | accepted sector                         |
| `residual_error_m`         | post-calibration error                  |
| `created_at`               | calibration time                        |
| `firmware_version`         | radar firmware used                     |
| `signer_pubkey`            | hardware/commissioning signer           |
| `signature`                | profile integrity                       |

Use one local Cartesian frame per intersection, preferably ENU-like: x east, y north, z up. Do not run control math in latitude/longitude.

The decision engine should receive only calibrated intersection-frame state.

---

## 7. Multi-radar fusion: a missing production layer

The current architecture already defines radar tracking and camera-radar fusion, but a physical 360-degree QVET Node requires an explicit multi-radar fusion layer.

Recommended pipeline:

```text
Radar A -> cluster -> track -> transform \
Radar B -> cluster -> track -> transform  \
Radar C -> cluster -> track -> transform   -> MultiRadarFusion -> canonical tracks
Radar D -> cluster -> track -> transform  /
```

Use time-gated Mahalanobis association plus spatial overlap rules. Track identity must survive handoff between sectors. Do not simply concatenate tracks from four radars or the same vehicle will be counted twice in overlapping fields of view.

Each fused track should carry covariance/uncertainty, sensor provenance, age, and confidence.

---

## 8. Canonical object track contract

```json
{
  "schema": "qvet.track/1",
  "track_id": "T-00023812",
  "ts_monotonic_ns": 9023810238123,
  "x_m": 41.8,
  "y_m": -2.6,
  "vx_mps": -12.4,
  "vy_mps": 0.3,
  "speed_mps": 12.4,
  "heading_rad": 3.117,
  "length_m": 4.6,
  "width_m": 1.9,
  "class": "vehicle",
  "class_confidence": 0.88,
  "track_confidence": 0.96,
  "position_covariance": [0.12, 0.01, 0.01, 0.18],
  "approach_id": "N",
  "lane_id": "N_THR_1",
  "distance_to_stopline_m": 41.9,
  "source_mask": ["RADAR-NORTH-01", "RADAR-EAST-01"],
  "age_ms": 12
}
```

Quantum Verse normally should not require track-level objects. Tracks are used to derive stable lane and movement state. Keep track access available for specialized modules such as emergency-route logic, debugging, and future safety analytics.

---

## 9. Map matching and traffic state extraction

The bridge between perception and Quantum Verse is not a point cloud. It is a traffic-state estimator.

For every controlled lane or lane group, compute:

| Feature               | Unit / range | Why Quantum Verse needs it                                           |
| --------------------- | ------------ | -------------------------------------------------------------------- |
| Queue count           | vehicles     | Direct pressure input                                                |
| Queue length          | meters       | Spillback and storage                                                |
| Occupancy             | 0-1          | Congestion state                                                     |
| Mean speed            | m/s          | Flow condition                                                       |
| Arrival rate          | veh/s        | Near-term demand                                                     |
| Discharge rate        | veh/s        | Saturation / service rate                                            |
| Storage capacity      | vehicles     | Normalize queue and predict spillback                                |
| Downstream fill ratio | 0-1          | Prevent sending traffic into blocked receiver                        |
| Turning ratios        | 0-1          | Movement demand                                                      |
| Platoon size          | vehicles     | Green-wave coordination                                              |
| Platoon ETA           | seconds      | Progression window                                                   |
| Pedestrian demand     | 0-1 or count | Timing demand, never used to cancel an authoritative pedestrian call |
| Confidence            | 0-1          | Degrade gracefully                                                   |
| State age             | ms           | Reject stale state                                                   |

Queue estimation should combine low speed, distance to stop line, inter-vehicle spacing, and persistence, not simply "number of visible cars."

---

## 10. The single contract Quantum Verse should consume

Create `IntersectionStateV1` as the only production input to Quantum Verse.

```json
{
  "schema": "qvet.intersection_state/1",
  "node_id": "QVET-ALM-0001",
  "intersection_id": "ALM_ABAY_001",
  "seq": 881023,
  "ts_monotonic_ns": 9023810238123,
  "ts_utc_ns": 1780662000123456789,
  "state_age_ms": 18,
  "calibration_hash": "sha256:...",
  "map_hash": "sha256:...",
  "controller": {
    "stage_id": "STAGE_NS_THR",
    "stage_elapsed_ms": 18200,
    "mode": "adaptive_remote",
    "pedestrian_active": false,
    "fault": false,
    "feedback_age_ms": 20
  },
  "lane_groups": [
    {
      "id": "N_THR",
      "queue_veh": 8,
      "queue_m": 53.4,
      "occupancy": 0.61,
      "mean_speed_mps": 3.2,
      "arrival_rate_vps": 0.42,
      "discharge_rate_vps": 0.31,
      "storage_veh": 18,
      "downstream_fill_ratio": 0.44,
      "confidence": 0.95,
      "age_ms": 15
    }
  ],
  "movements": [
    {
      "from": "N_THR",
      "to": "S_OUT",
      "turn_ratio": 0.72,
      "receiver_fill_ratio": 0.44
    }
  ],
  "pedestrian_zones": [
    {
      "id": "CW_EAST",
      "demand": 0.18,
      "authoritative_call": false,
      "confidence": 0.81
    }
  ],
  "neighbors": [
    {
      "node_id": "QVET-ALM-0002",
      "active_stage_id": "STAGE_EW_THR",
      "outgoing_platoon_size": 11,
      "platoon_eta_s": 8.4,
      "mean_speed_mps": 12.1,
      "backpressure": 0.38,
      "message_age_ms": 24,
      "jitter_ms": 4.2,
      "authenticated": true
    }
  ],
  "health": {
    "radars_online": 4,
    "radars_expected": 4,
    "sensor_packet_loss_ratio": 0.001,
    "clock_offset_us": 73,
    "clock_uncertainty_us": 95,
    "edge_cpu_pct": 32.4,
    "edge_temp_c": 58.1,
    "degraded": false
  },
  "constraints_ref": "sha256:..."
}
```

Important: encode missing data explicitly. Never use zero to mean "unknown." Use a mask or nullable field plus a confidence/age field.

---

## 11. Controller model: do not hard-code NEMA into Quantum Verse

The current repo correctly contains a NEMA TS2 / NTCIP path, but QVET targets regions where NEMA is not universal.

Internally, use a country-neutral stage/movement model:

```json
{
  "schema": "qvet.signal_plan/1",
  "intersection_id": "ALM_ABAY_001",
  "stages": [
    {
      "stage_id": "STAGE_NS_THR",
      "movements": ["N_THR>S_OUT", "S_THR>N_OUT"],
      "min_green_ms": 8000,
      "max_green_ms": 45000,
      "yellow_ms": 3500,
      "all_red_ms": 1500
    }
  ],
  "conflicts": [["N_THR>S_OUT", "E_THR>W_OUT"]],
  "pedestrian_clearance": {},
  "hash": "sha256:..."
}
```

Then implement controller backends:

| Backend               | Market/use                               |
| --------------------- | ---------------------------------------- |
| `Ntcip1202Backend`    | North America and compatible controllers |
| `OcitOBackend`        | European OCIT environments               |
| `VendorBackend`       | City/controller-specific APIs            |
| `DetectorCallBackend` | Legacy detector-call integration         |
| `RelayBiuBackend`     | Last-resort approved isolated I/O        |
| `SimBackend`          | SUMO/HIL                                 |

Quantum Verse sees `stage_id`, movement demand, and constraints. It never sees SNMP OIDs, ring numbers, BIU frames, or vendor registers.

---

## 12. Quantum Verse output contract

Quantum Verse should not emit cabinet commands. It should emit a proposal.

```json
{
  "schema": "qvet.control_proposal/1",
  "node_id": "QVET-ALM-0001",
  "input_seq": 881023,
  "proposal_seq": 22119,
  "ts_monotonic_ns": 9023811240000,
  "action": "REQUEST_STAGE",
  "target_stage_id": "STAGE_EW_THR",
  "desired_hold_ms": 0,
  "horizon_ms": 5000,
  "ttl_ms": 1000,
  "policy_version": "quantum-verse/0.3.0",
  "confidence": 0.91,
  "reason_code": "QUEUE_PRESSURE",
  "expected_effect": {
    "queue_delta_veh": -5.2,
    "spillback_risk_delta": -0.18
  }
}
```

The safety gateway independently validates that proposal against the frozen signal plan, active controller feedback, pedestrian state, clearance intervals, conflict matrix, watchdog state, and jurisdiction rules.

If the proposal is invalid, stale, or impossible, it is rejected. Quantum Verse never gets the ability to bypass safety.

---

## 13. Controller feedback is mandatory input

Do not infer actual signal state from what QVET last requested.

Read the controller back and publish a canonical `ControllerFeedbackV1`:

```json
{
  "schema": "qvet.controller_feedback/1",
  "controller_id": "CTRL-001",
  "seq": 129912,
  "ts_monotonic_ns": 9023810230000,
  "active_stage_id": "STAGE_NS_THR",
  "green_movements": ["N_THR>S_OUT", "S_THR>N_OUT"],
  "yellow_movements": [],
  "red_movements": ["E_THR>W_OUT"],
  "pedestrian_walk": [],
  "pedestrian_clearance": [],
  "remote_control_active": true,
  "cabinet_fallback": false,
  "fault_codes": [],
  "source_age_ms": 15
}
```

This prevents software state from drifting away from the physical cabinet.

---

## 14. Timing and update rates

Use different rates for different layers. Do not make one global loop.

| Layer                             | Recommended cadence                                                                     |
| --------------------------------- | --------------------------------------------------------------------------------------- |
| Radar native producer             | Device-dependent; design ingest for up to 100 Hz as current repo does                   |
| Per-radar tracking                | 20-50 Hz typical target                                                                 |
| Multi-radar fusion                | 20 Hz target                                                                            |
| Lane/intersection state           | 10 Hz                                                                                   |
| Quantum Verse observation         | Latest 10 Hz state                                                                      |
| Quantum Verse decision evaluation | 1-2 Hz is enough for signal strategy; phase transitions remain safety/event constrained |
| Safety gateway loop               | 20-50 Hz                                                                                |
| Liveness heartbeat                | 250 ms                                                                                  |
| Fail-safe timeout                 | 500 ms                                                                                  |
| Neighbor state gossip             | 5-10 Hz                                                                                 |
| Digital twin                      | 10 Hz                                                                                   |
| Health telemetry                  | 1 Hz                                                                                    |
| Audit epoch                       | 60 s                                                                                    |

The heartbeat is not the same thing as a new traffic-light decision. A healthy decision engine can refresh liveness four times per second while only reconsidering stage strategy once per second.

---

## 15. Inter-node state contract

The current QVET architecture already uses node ID, microsecond timestamp, sequence, active phase, elapsed phase, platoon size/ETA/speed, receiver backpressure, and emergency status.

Recommended `CorridorSyncV1`:

```json
{
  "schema": "qvet.corridor_sync/1",
  "node_id": "QVET-ALM-0001",
  "seq": 22391,
  "ts_utc_ns": 1780662000123456789,
  "stage_id": "STAGE_NS_THR",
  "stage_elapsed_ms": 18200,
  "outgoing": [
    {
      "segment_id": "SEG_001_002",
      "platoon_size": 11,
      "eta_s": 8.4,
      "mean_speed_mps": 12.1
    }
  ],
  "receiver_backpressure": 0.38,
  "emergency": false,
  "state_confidence": 0.94,
  "signature": "..."
}
```

For the pilot, canonical JSON over UDP is acceptable and matches the repo. For larger deployments, consider a versioned binary schema such as Protobuf over QUIC or a similarly authenticated low-latency transport. Keep canonical JSON separately for deterministic hashing and audit.

---

## 16. Failure modes Quantum Verse must be told about

| Failure                   | What the hardware/software bridge should expose                | Control behavior                                                                                             |
| ------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| One radar offline         | `radars_online < expected`, affected approaches low confidence | Continue only if minimum sensing coverage remains; otherwise local cabinet fallback                          |
| All radar unavailable     | state invalid                                                  | Release adaptive control                                                                                     |
| Packet loss high          | loss ratio + stale age                                         | Lower confidence; stop cross-sensor fusion if threshold exceeded                                             |
| Clock unsynchronized      | clock uncertainty high                                         | Disable precise multi-radar/neighbor fusion                                                                  |
| Calibration invalid       | signed profile failure / residual too large                    | Sensor excluded                                                                                              |
| Neighbor stale            | message age/jitter                                             | Local-only control                                                                                           |
| Controller feedback stale | feedback age high                                              | No phase transition request                                                                                  |
| Quantum Verse crash       | missing 250 ms heartbeat                                       | Safety gateway releases remote control before/at 500 ms                                                      |
| WAN/cloud/Solana down     | audit unavailable                                              | No effect on traffic control                                                                                 |
| Edge reboot               | boot mode                                                      | Cabinet-local control until perception, calibration, clock, controller readback and safety gates are healthy |
| Conflicting proposal      | safety validation failure                                      | Reject proposal                                                                                              |
| Camera unavailable        | optional source missing                                        | Radar-primary operation continues                                                                            |

---

## 17. Security boundary

Use three logical networks even if they share a managed switch:

| Network             | Devices                                         |
| ------------------- | ----------------------------------------------- |
| Sensor LAN          | Radar heads, optional cameras, edge compute     |
| Control VLAN        | Safety gateway and traffic controller only      |
| Management/backhaul | Municipal operations, updates, audit, dashboard |

Do not permit the public internet, dashboard, Solana RPC, or remote operator UI to route directly to the controller VLAN.

Hardware identity keys should never be readable as raw private key bytes by normal application code. A secure element should sign calibration profiles, peer messages, field-preflight evidence and audit commitments.

---

## 18. Power, enclosure and roadside engineering

Software must expose hardware conditions because roadside failures often look like software failures.

Track at minimum:

| Metric                         | Reason                              |
| ------------------------------ | ----------------------------------- |
| enclosure temperature          | thermal throttling / heater failure |
| radar temperature              | calibration drift / device health   |
| supply voltage                 | brownout detection                  |
| edge CPU/GPU temperature       | throttling                          |
| storage health                 | telemetry reliability               |
| link state per NIC             | sensor/controller connectivity      |
| CAN error counters             | wiring/EMI issues                   |
| packet loss per radar          | sensing reliability                 |
| clock offset                   | fusion quality                      |
| enclosure tamper / door switch | physical security                   |
| reboot reason                  | root-cause analysis                 |

The enclosure design should include surge protection, proper grounding, EMC planning, water/condensation management and RF-transparent radomes. These are not UI details: they affect perception quality.

---

## 19. Camera policy

The current repo contains camera-radar fusion, while QVET is often presented commercially as radar-first/radar-only.

Resolve this explicitly:

- Production control must work radar-only.
- Cameras are optional validation/classification sensors.
- Raw camera frames never leave volatile memory.
- Quantum Verse must not require camera-derived fields.
- If camera confidence disappears, the state contract remains valid with radar-only provenance.
- Existing pedestrian pushbuttons/controller calls remain authoritative for pedestrian safety until radar pedestrian detection is validated by the municipality.

---

## 20. Simulation-to-real contract

SUMO, replay fixtures and real hardware must all emit the same `IntersectionStateV1`.

```text
SUMOAdapter --------\
RadarNodeAdapter ----> IntersectionStateV1 -> Quantum Verse
ReplayAdapter -------/
```

This is how QVET avoids a "demo AI" and a separate "field AI."

The policy should train/evaluate against the exact same field names, units, masks, stage IDs, topology data and safety constraints that physical deployments use.

---

## 21. Repo changes recommended before expanding Quantum Verse

### New packages/files

```text
docs/
  HARDWARE_SOFTWARE_INTERFACE.md
  SENSOR_CALIBRATION_SPEC.md
  CONTROLLER_ADAPTER_SPEC.md
  FIELD_DATA_CONTRACTS.md

qvet_demo/
  contracts/
    radar.py
    tracks.py
    intersection_state.py
    controller.py
    corridor.py
    control_proposal.py
    health.py
  perception/
    radar/
      adapters/
        ti_tlv.py
        canfd.py
        replay.py
      multi_radar_fusion.py
      map_match.py
  time/
    clock.py
    ptp_health.py
  state/
    intersection_aggregator.py
    validity.py
  integration/
    controller/
      base.py
      ntcip1202.py
      ocit.py
      sim.py
    safety_gateway.py
  health/
    node_health.py

schemas/
  qvet.radar_frame.v1.json
  qvet.track.v1.json
  qvet.intersection_state.v1.json
  qvet.controller_feedback.v1.json
  qvet.control_proposal.v1.json
  qvet.corridor_sync.v1.json
  qvet.signal_plan.v1.json
```

Do not allow Quantum Verse to import from `perception/radar/` or `integration/ntcip/`. It should import only the canonical contracts.

---

## 22. Required test fixtures before field control

| Fixture/test                  | Must prove                                                      |
| ----------------------------- | --------------------------------------------------------------- |
| Valid TI TLV capture          | deterministic decode                                            |
| Truncated/corrupt TLV         | rejected before state buffer                                    |
| CAN-FD target stream          | exact DBC/unit mapping                                          |
| Four-radar overlap            | one physical car becomes one fused track                        |
| Sensor clock skew             | predictable fusion degradation                                  |
| Radar dropout                 | confidence/missing mask propagates                              |
| Calibration signature failure | sensor excluded                                                 |
| Lane-boundary case            | stable lane assignment                                          |
| Queue spillback               | downstream fill propagates                                      |
| Controller feedback mismatch  | no unsafe action                                                |
| Pedestrian active             | phase safety preserved                                          |
| Stale neighbor                | local-only fallback                                             |
| Reordered gossip              | rejected                                                        |
| Quantum Verse process crash   | controller release <= 500 ms                                    |
| Edge reboot                   | cabinet-local control until all gates pass                      |
| Network/Solana outage         | zero impact on local control                                    |
| Replay run                    | byte-for-byte or tolerance-bounded deterministic state sequence |

---

## 23. Hardware commissioning order

```text
Bench radar
-> physical packet capture
-> decoder parity
-> single-radar calibration
-> multi-radar time sync
-> multi-radar overlap fusion
-> static lane mapping
-> live lane/queue state
-> controller read-only integration
-> shadow-mode Quantum Verse
-> HIL safety gateway
-> cabinet-specific failover test
-> municipal engineering sign-off
-> limited live control
-> corridor expansion
```

Do not skip directly from SUMO to active controller writes.

---

## 24. Important gaps in the current architecture

The current QVET documentation is already unusually strong for a prototype, but these items should be closed before treating the node as field architecture:

| Gap                                                            | Why it matters                                                                     |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| No exact radar SKU is frozen                                   | Decoder, antenna, range, thermal, power and regulatory assumptions remain abstract |
| Multi-radar physical fusion is not a first-class contract      | 360-degree hardware will double-count objects without it                           |
| 300 m coverage is not experimentally proven                    | Must not become a software assumption                                              |
| Clock synchronization contract is missing                      | Multi-radar and neighbor fusion need explicit timing quality                       |
| NEMA dual-ring logic is too market-specific                    | Georgia/Kazakhstan/EU controllers may use other stage models                       |
| Controller feedback is not prominent enough in the AI contract | Requested state is not the same as physical state                                  |
| Hardware-health state is not part of the main observation      | AI needs age/confidence/degradation context                                        |
| Radar-only vs optional camera positioning is ambiguous         | Product and code should agree on which sensor is required                          |
| Regulatory RF profile is not represented in node config        | 76-81 GHz availability/power rules differ by jurisdiction                          |
| Sensor-to-QV schema is not frozen/versioned                    | AI and hardware can drift independently                                            |

---

## 25. Recommended pilot BOM direction

For the next physical pilot, the engineering target should be:

```text
4 x 76-81 GHz IWR2944-class radar heads
        |
        | Ethernet/CAN-FD + synchronized timestamps
        v
Industrial managed switch with VLAN/PTP
        |
        v
Rugged Jetson Orin NX 16GB class edge computer
        |
        +--> Secure element (Ed25519)
        +--> Optional local camera
        +--> 5G/fiber municipal backhaul
        |
        v
Independent QVET safety gateway
        |
        +--> NTCIP/standards adapter
        +--> isolated legacy detector/BIU adapter
        |
        v
Existing traffic controller + cabinet safety hardware
```

For cold-climate/high-reliability production, benchmark an industrial-temperature compute module such as Jetson AGX Orin Industrial or a lower-power industrial x86/ARM alternative after the actual perception workload is measured.

---

## 26. Design principle for Quantum Verse

The best hardware-software bridge is one where Quantum Verse can be tested with no hardware present and the exact same Quantum Verse binary can later run with real hardware.

That requires four invariants:

1. Same `IntersectionStateV1` in simulation and field.
2. Same `ControlProposalV1` in simulation and field.
3. Controller/safety adapter outside the AI.
4. Every input has timestamp, age, confidence, provenance, and schema version.

If these four invariants are maintained, QVET can change radar silicon, compute platforms, controller vendors, countries and network transports without rebuilding the AI architecture.

---

## 27. External engineering references used

- Texas Instruments, IWR2944 product/datasheet: 76-81 GHz industrial FMCW radar, 4TX/4RX, DSP/R5F/HWA, CAN-FD/Ethernet-class interfaces.
- Texas Instruments TIDEP-0090: traffic monitoring object detection/tracking reference design; approximately 100-degree FoV and 5-180 m demonstrated sensing range.
- Texas Instruments mmWave SDK: TLV point cloud coordinate/velocity and SNR/noise side information formats.
- NTCIP 1202 v03B: actuated signal controller interface and phase-control/status objects.
- FHWA Traffic Signal Timing Manual: minimum green, yellow, red clearance and pedestrian timing constraints.
- IEEE 1588-2019: Precision Time Protocol for networked measurement/control systems.
- NXP EdgeLock SE050: secure element family with Edwards25519 support.
- NVIDIA Jetson Orin documentation: Orin NX/AGX compute and AGX Orin Industrial environmental specifications.
- OCIT: controller/field-device interoperability standard used in European traffic-control environments.
