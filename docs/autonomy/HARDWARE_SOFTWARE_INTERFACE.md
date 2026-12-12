# QVET Autonomy Hardware-Software Interface Specification

## Engineering Architecture for QVET Mobile Sensor Pods, On-Device Supervisor, Local Spool, and Cloud Intelligence Boundary

Status: Engineering specification for the QVET Autonomy track, October 2026.

This document establishes the hardware-to-software interface for **QVET Autonomy** (B2B environmental intelligence and autonomous mobility). It defines the physical sensor pod architecture, sensor-level DSP boundaries, multi-modal clock synchronization, coordinate frame transformations, local storage spooling, resilient cellular upload, open-source robotics integration, and cloud ingestion contracts.

For municipal intersection control and fixed roadside infrastructure, refer to `docs/HARDWARE_SOFTWARE_INTERFACE.md` (QVET Traffic).

See [multimodal research and device trust](MULTIMODAL_AND_DEVICE_TRUST.md) for radar-only and radar-plus-LiDAR validation gates, local inference evidence, and firmware/model update requirements.

---

## 1. System Boundary and Architectural Invariants

### 1.1 What QVET Mobile Does vs What QVET Cloud Does

The fundamental invariant of the QVET Autonomy architecture is:

> **QVET Mobile is a sensing, timestamping, buffering, and secure upload pod. QVET Cloud is the physical intelligence, localization, WorldGraph reconstruction, and economic settlement engine.**

```text
                   +-------------------------------------------------------+
                   |                      QVET MOBILE                      |
                   |                                                       |
                   |  76-81 GHz FMCW Radar Front-End                       |
                   |       | (Raw IF/ADC Signals)                          |
                   |       v                                               |
                   |  Radar SoC Mandatory DSP                              |
                   |  [Range FFT -> Doppler FFT -> CFAR -> Angle Est]      |
                   |       |                                               |
                   |       v (Point-Cloud Detections)                      |
                   |  Capture Supervisor (Zephyr RTOS / Embedded Linux)    |
                   |  + GNSS (PVT, PPS) + 6-DoF IMU + Health Telemetry    |
                   |       |                                               |
                   |       v (Timestamped, Checksummed Binary Frames)      |
                   |  Local High-Endurance Spool (Ring Buffer / MCAP)      |
                   |       |                                               |
                   |       v (Adaptive Chunked Cellular Uplink)            |
                   +-----------------------+-------------------------------+
                                           |
                                  LTE-M / 5G Sub-6 GHz
                                           |
                                           v
                   +-------------------------------------------------------+
                   |                      QVET CLOUD                       |
                   |                                                       |
                   |  Ingest Gateway (Schema & Lineage Validation)         |
                   |       |                                               |
                   |       v                                               |
                   |  Multi-Sensor Pose & Odometry Fusion (GTSAM / ENU)    |
                   |       |                                               |
                   |       v                                               |
                   |  Radar Perception & Static/Dynamic Separation         |
                   |       |                                               |
                   |       +-----------------------+                       |
                   |       |                       |                       |
                   |       v                       v                       |
                   |  WorldGraph Reconstruction   Behavior Extraction      |
                   |  (Geometry, Curbs, Lanes)    (Stops, Turns, Decel)    |
                   |       |                       |                       |
                   |       +-----------+-----------+                       |
                   |                   |                                   |
                   |                   v                                   |
                   |  H3 Spatial Indexing & Freshness Auditing             |
                   |       |                                               |
                   |       +-----------------------+                       |
                   |       |                       |                       |
                   |       v                       v                       |
                   |  B2B Customer API         Solana Settlement           |
                   |  (Autoware, Lanelet2,     (Missions, Contributor      |
                   |   ASAM OSI, x402 Paid)     USDC Rewards via Kora)     |
                   +-------------------------------------------------------+
```

### 1.2 The Radar SoC Processing Boundary

A critical physical reality of automotive radar is that raw analog-to-digital converter (ADC) samples generate data rates exceeding 100 to 400 megabytes per second per front-end:

$$\text{Data Rate} = N_{\text{RX}} \times N_{\text{samples}} \times N_{\text{chirps}} \times f_{\text{frame}} \times 2 \text{ (I/Q)} \times 2 \text{ bytes}$$

Streaming continuous raw ADC samples across cellular networks is technically and economically impossible for commercial vehicle fleets.

Therefore, QVET defines a strict distinction:

- **Mandatory Sensor Processing (On Radar SoC)**: Range FFT, Doppler FFT, digital beamforming / Angle-of-Arrival (AoA) estimation, and Constant False Alarm Rate (CFAR) peak detection are executed directly on the radar processor hardware accelerator. This produces sparse, calibrated point clouds with range, azimuth, elevation, Doppler velocity, Radar Cross Section (RCS), and Signal-to-Noise Ratio (SNR).
- **Physical Intelligence (In QVET Cloud)**: Spatial point-cloud clustering, multi-frame EKF tracking, static vs dynamic classification, radar-inertial odometry, WorldGraph tile reconstruction, and human driving behavior extraction are executed in the cloud.

---

## 2. Reference Hardware Block Architecture

QVET Mobile is packaged as a single external roof-mounted aerodynamic pod with no mandatory host-vehicle CAN bus connections or smartphone dependencies.

```text
 +-------------------------------------------------------------------------------+
 |                           QVET Mobile Sensor Pod                              |
 |                                                                               |
 |  +-----------------------+  +-----------------------+  +-------------------+  |
 |  | 76-81 GHz FMCW Radar  |  | Multi-Band GNSS       |  | 6-DoF Automotive  |  |
 |  | Front-End & DSP SoC   |  | Receiver (RTK/PPP)    |  | MEMS IMU          |  |
 |  | (e.g., TI AWR2944)    |  | (e.g., u-blox ZED-F9P)|  | (Accel + Gyro)    |  |
 |  +-----------+-----------+  +-----------+-----------+  +---------+---------+  |
 |              | SPI / CAN-FD             | UART (UBX) / PPS       | SPI        |
 |              v                          v                        v            |
 |  +-------------------------------------------------------------------------+  |
 |  |                    System Controller / Supervisor                       |  |
 |  |              Zephyr RTOS MCU / Low-Power Linux System                   |  |
 |  |  - Hardware Clocks & PPS Timestamping    - Sensor Configuration Hash    |  |
 |  |  - Power & Thermal State Supervisor      - Cryptographic Secure Element |  |
 |  +--------------------+--------------------------------+-------------------+  |
 |                       |                                |                      |
 |                       v SDIO / eMMC                    v UART / USB           |
 |         +---------------------------+    +---------------------------+        |
 |         | High-Endurance Local      |    | LTE Cat-4 / Cat-M1 / 5G   |        |
 |         | Storage Spool (eMMC Flash)|    | Cellular Modem + eSIM     |        |
 |         +---------------------------+    +-------------+-------------+        |
 |                                                        | RF                   |
 |  +---------------------------------------------------+ |                      |
 |  | Power Management IC (PMIC) & Smart BMS            | v Cellular Antenna     |
 |  | - High-Efficiency Multi-Rail DC-DC Regulators      |                        |
 |  | - Off-Car USB-C / Service Dock Charging Interface  |                        |
 |  | - Internal Li-ion / LiFePO4 Rechargeable Pack      |                        |
 |  +---------------------------------------------------+                        |
 +-------------------------------------------------------------------------------+
```

### 2.1 Subsystem Specifications

| Subsystem                | Reference Component                                                                                        | Interface to Host                              | Primary Operational Role                                                                                            |
| ------------------------ | ---------------------------------------------------------------------------------------------------------- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| **RF Radar Front-End**   | 76-81 GHz FMCW SoC (TI AWR2944 / AWR1843 class, 4TX/4RX or MIMO virtual array)                             | High-speed SPI, CAN-FD, or 100Base-T1 Ethernet | 10-20 Hz radar point clouds with range, Doppler velocity, azimuth, elevation, RCS, and SNR.                         |
| **Positioning & Timing** | Multi-constellation, multi-band GNSS receiver (u-blox ZED-F9P class, GPS L1/L2/L5, Galileo E1/E5, GLONASS) | UART (UBX protocol) + Hardware PPS interrupt   | 10 Hz PVT fix (latitude, longitude, ellipsoidal height, ground speed, heading) and nanosecond time synchronization. |
| **Inertial Measurement** | 6-DoF automotive-grade MEMS IMU (Bosch SMI230 or ST ASM330 class)                                          | Dedicated high-speed SPI bus (up to 10 MHz)    | 100-200 Hz 3-axis linear acceleration ($\pm 16g$) and 3-axis angular velocity ($\pm 2000^\circ/\text{s}$).          |
| **Capture Supervisor**   | 32-bit ARM Cortex-M7/M33 running Zephyr RTOS (or low-power automotive ARM64 Linux host)                    | Internal system bus                            | Time synchronization, capture buffering, local spool management, thermal monitoring, and upload scheduling.         |
| **Secure Element**       | NXP SE050E2 or SE051C2 evaluation candidates; exact applet and message mode require bench verification.    | I2C                                            | Device-local, non-exportable key for signing the canonical Ed25519 capture manifest. Boot trust is separate.        |
| **Local Spool**          | High-endurance automotive pSLC eMMC flash (8 GB to 32 GB sizing range).                                    | eMMC 5.1 / SDIO                                | Bounded signed queue with measured retention target; no verified 24-hour capacity or power-loss guarantee.          |
| **Cellular Uplink**      | Global LTE Cat-4 / Cat-M1 / 5G Sub-6 GHz modem with integrated GNSS LNA                                    | USB 2.0 / High-Speed UART                      | Resumable chunked upload, network health monitoring, and remote OTA firmware updates.                               |
| **Power Management**     | Smart BMS & PMIC with off-car USB-C PD / docking charger (5V to 20V DC)                                    | I2C telemetry                                  | Zero host-vehicle wiring: intelligent cell balancing, thermal protection, and fuel gauge reporting.                 |
| **Internal Battery**     | Rechargeable pack candidate. Size in usable Wh at the tested voltage, temperature, and duty cycle.         | Integrated fuel gauge (I2C)                    | Independent supply; verify peak current, charger limits, runtime, and safe shutdown on the actual rig.              |
| **Physical Enclosure**   | Polycarbonate/aluminum enclosure and mechanically retained mount to validate.                              | Exterior roof mounting candidate               | Ingress protection, thermal performance, RF attenuation, vibration, and vehicle speed limits remain design targets. |

---

## 3. Sensor Capture Profiles

To prevent bandwidth saturation while supporting laboratory R&D, QVET Mobile implements three explicit capture profiles:

| Profile      | Output Data Streams                                                                                                                     | Bandwidth / Storage                                                                               | Primary Application                                                                                                              |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `NORMAL`     | Sparse 76-81 GHz radar detection points + 10 Hz GNSS pose + 100 Hz IMU samples + 1 Hz device health telemetry.                          | Design assumption: 15 to 45 kB/s compressed, or 54 to 162 MB/h before request and retry overhead. | Observation-only radar/GNSS/IMU capture; no mandatory LiDAR.                                                                     |
| `DIAGNOSTIC` | Normal streams + intermediate radar Doppler profile summaries, noise floors, GNSS satellite signal-to-noise figures, and modem metrics. | 50 to 120 KB/s compressed.                                                                        | Commissioning runs, firmware validation, and contested data quality audits.                                                      |
| `RAW_BENCH`  | Raw uncompressed ADC samples or full 3D radar data cubes collected via high-speed lab interface (DCA1000 or PCIe).                      | 100 to 400 MB/s uncompressed.                                                                     | Controlled laboratory R&D, chirp profile optimization, and OpenRadar reference comparisons. **Never transmitted over cellular.** |

---

## 4. Multi-Modal Time Synchronization Model

Every observation chunk, radar detection, and vehicle pose sample must be anchored to an unambiguous temporal reference.

```text
 +--------------------------+          +--------------------------+
 | GNSS Satellite Network   |          | Local Crystal Oscillator |
 +------------+-------------+          +------------+-------------+
              |                                     |
              v Timepulse PPS Interrupt             v Free-Running Counter
 +----------------------------------------------------------------+
 |                  Capture Supervisor Clock                      |
 |                                                                |
 |  1. Hardware PPS triggers capture of local counter value.     |
 |  2. GNSS UBX-NAV-PVT message supplies UTC epoch (nanoseconds). |
 |  3. Linear regression computes continuous frequency offset:   |
 |       UTC_ns(t) = UTC_base + (t - t_base) * (1 + drift_ppm)    |
 |  4. Explicit uncertainty is tracked: utc_uncertainty_ns.       |
 +----------------------------------------------------------------+
```

### 4.1 Timestamp Invariants

1. **`device_monotonic_ns` (Primary Local Order)**: Unsigned 64-bit monotonic nanosecond integer derived from a high-resolution hardware timer. It never regresses, steps backwards, or jumps across leap seconds.
2. **`utc_ns` (Global Temporal Reference)**: Nanoseconds since Unix Epoch (1970-01-01T00:00:00Z). It is populated only when the GNSS receiver achieves a valid time-of-day fix.
3. **`utc_uncertainty_ns` (Precision Bound)**: 1-sigma uncertainty of the UTC estimate in nanoseconds. Under RTK/3D lock with PPS, uncertainty is typically <50 ns. During dead reckoning or GNSS denial, uncertainty grows monotonically.
4. **Explicit Confidence**: When GNSS fix is lost, `utc_confidence` decays toward 0.0, and the system relies strictly on `device_monotonic_ns` with local IMU propagation.

---

## 5. Coordinate Frame Hierarchy and Kinematic Transformations

Spatial observations must specify their coordinate frame explicitly. Hidden coordinate assumptions are strictly forbidden.

```text
                       [WGS84 Global Ellipsoid]
                                  ^
                                  | Global Positioning (lat, lon, alt)
                                  v
                        [Local ENU Tangent Plane]
                                  ^
                                  | Vehicle Localization (T_enu_vehicle)
                                  v
                      [Vehicle Body Reference Frame]
                      (Center of Rear Axle at Ground)
                                  ^
                                  | Extrinsic Pod Mount (T_vehicle_device)
                                  v
                       [Device Body Reference Frame]
                       (Center of Pod Base Plate)
                                  ^
                                  | Sensor Calibrated Offset (T_device_radar)
                                  v
                         [Radar Sensor Frame]
                        (Phase Center of Antenna)
```

### 5.1 Frame Definitions

| Coordinate Frame | Origin                                                                  | Axis Conventions                                                         | Transformation Authority                                        |
| ---------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------ | --------------------------------------------------------------- |
| `radar_sensor`   | Geometric center of radar antenna array.                                | X: Right, Y: Boresight forward, Z: Up (Right-Handed).                    | Factory calibration parameters stored in device secure storage. |
| `device_body`    | Center of bottom magnetic mounting plate of the pod.                    | X: Right, Y: Forward along pod nose, Z: Up orthogonal to base.           | Mechanical CAD reference and pod assembly tolerances.           |
| `vehicle_body`   | Projection of vehicle rear axle center onto flat road surface.          | X: Right (starboard), Y: Forward along vehicle longitudinal axis, Z: Up. | User/operator vehicle mounting offset calibration profile.      |
| `local_enu`      | Local Cartesian East-North-Up tangent plane anchored at session origin. | X: East, Y: North, Z: Up (Geodetic normal).                              | GeographicLib / PROJ geodetic conversions from WGS84 base.      |
| `wgs84`          | Earth-Centered, Earth-Fixed (ECEF) / WGS84 Ellipsoid.                   | Latitude (deg), Longitude (deg), Height above ellipsoid (m).             | GNSS PVT receiver output.                                       |

### 5.2 Covariance Representation Invariant

Upper-triangular 3x3 spatial and orientation covariance matrices are serialized as typed 6-element tuples:

$$\mathbf{\Sigma} = \begin{bmatrix} \sigma_{xx} & \sigma_{xy} & \sigma_{xz} \\ \cdot & \sigma_{yy} & \sigma_{yz} \\ \cdot & \cdot & \sigma_{zz} \end{bmatrix} \implies [\sigma_{xx}, \sigma_{xy}, \sigma_{xz}, \sigma_{yy}, \sigma_{yz}, \sigma_{zz}]$$

The diagonal variance elements are located strictly at indices **0**, **3**, and **5**. Every contract validator must confirm:

$$\sigma_{xx} \ge 0, \quad \sigma_{yy} \ge 0, \quad \sigma_{zz} \ge 0$$

---

## 6. Sensor Contracts and Data Normalization

### 6.1 Radar Point and Frame Contract (`RadarFrameSI`)

```python
@dataclass(frozen=True, slots=True)
class RadarPointSI:
    x_m: float                  # Cartesian lateral displacement (meters)
    y_m: float                  # Cartesian forward displacement (meters)
    z_m: float                  # Cartesian vertical displacement (meters)
    radial_velocity_mps: float  # Doppler velocity (+ moving away, - approaching)
    rcs_dbsm: float             # Radar Cross Section in dBsm (-30 to +40 dBsm)
    snr_db: float               # Signal-to-Noise Ratio (0 to 60 dB)
    confidence: float           # Detection probability [0.0, 1.0]

@dataclass(frozen=True, slots=True)
class RadarFrameSI:
    sensor_id: str              # Unique sensor serial/identifier
    frame_seq: int              # Monotonically increasing frame sequence
    sensor_time_ns: int         # Sensor timestamp in monotonic nanoseconds
    coordinate_frame: str       # "radar_sensor"
    frequency_band_ghz: str     # "76-81"
    points: tuple[RadarPointSI, ...]
    confidence: float           # Overall frame validity [0.0, 1.0]
```

### 6.2 Mobile Pose Contract (`MobilePoseV1`)

Conforms to Draft 2020-12 schema `schemas/autonomy/qvet.mobile_pose.v1.json`:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class MobilePoseV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.mobile_pose/1"
    session_id: str
    seq: int
    device_monotonic_ns: int
    utc_ns: int | None
    utc_uncertainty_ns: int | None
    utc_confidence: float
    lat_deg: float | None
    lon_deg: float | None
    alt_m: float | None
    position_confidence: float
    orientation_enu_xyzw: tuple[float, float, float, float] | None
    orientation_confidence: float
    velocity_enu_mps: tuple[float, float, float] | None
    velocity_confidence: float
    position_covariance_m2: tuple[float, float, float, float, float, float] | None
    orientation_covariance_rad2: tuple[float, float, float, float, float, float] | None
    source: str                 # "gnss_rtk", "gnss_dr", "imu_integrated", etc.
```

### 6.3 Device Health and Telemetry Contract

Broadcast at 1 Hz to monitor field operational status:

```python
@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceHealthV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.device_health/1"
    session_id: str
    seq: int
    monotonic_ns: int
    battery_soc_pct: float      # Battery state of charge (0.0 to 100.0%)
    battery_voltage_mv: int     # Terminal battery voltage in millivolts
    charging_active: bool       # True when external USB-C or charging dock is attached
    board_temp_c: float         # Supervisor MCU board temperature (Celsius)
    radar_temp_c: float         # Radar RF front-end temperature (Celsius)
    spool_used_bytes: int       # Local storage spool bytes occupied
    spool_total_bytes: int      # Total storage spool capacity in bytes
    unuploaded_chunks: int      # Count of chunks waiting in local spool
    cellular_rsrp_dbm: int      # LTE/5G Reference Signal Received Power
    network_rat: str            # "LTE-M", "LTE-Cat4", "5G-NR-FR1", "NO_SERVICE"
    radar_dropped_frames: int   # Counter of frames dropped due to buffer backpressure
```

---

## 7. Local Spool and Durable Upload Protocol

Vehicle-mounted sensors constantly travel through cellular dead zones (tunnels, underground parkades, rural corridors). The pod must never discard data due to network unavailability.

```text
 +---------------------+
 | Incoming Chunk      |
 | (ObsChunkV1)        |
 +----------+----------+
            |
            v
 +---------------------------------------------------------------+
 | Local eMMC Storage Spool (Append-Only WAL Queue)              |
 |                                                               |
 |  [Chunk 001: PENDING] -> [Chunk 002: PENDING] -> [Chunk 003]  |
 |  (Guaranteed atomic write + fsync before transmission)        |
 +------------------------------+--------------------------------+
                                |
                                v
               +---------------------------------+
               | Network Connection Available?   |
               +----------------+----------------+
                                |
             +------------------+------------------+
             | YES                                 | NO
             v                                     v
 +-----------------------+             +-----------------------+
 | HTTPS Chunk Upload    |             | Retain in Spool       |
 | (Digest SHA-256)      |             | Backoff Retry Timer   |
 +-----------+-----------+             +-----------------------+
             |
             v
 +-----------------------+
 | 200 OK + ACK Received |
 +-----------+-----------+
             |
             v
 +-----------------------+
 | Mark Chunk COMMITTED  |
 | Reclaim Spool Space   |
 +-----------------------+
```

### 7.1 Upload Spool Specifications

1. **Durability Guarantee**: Every chunk is written to non-volatile eMMC storage and synced (`fsync` / WAL journal) before network transmission is initiated.
2. **Chunk Sizing**: Chunks aggregate 1 to 5 seconds of capture (typically 20 to 100 KB compressed with Zstandard).
3. **Capacity and Eviction**: The host spool refuses new sealed captures at its configured request-byte limit and reports refused bytes; it does not evict an unacknowledged capture. Track SQLite journal, storage reserve, retries, and diagnostic retention separately. At the `NORMAL` design range, 24 hours requires 1.30 to 3.89 GB for compressed data alone. Confirm usable retention and write endurance with measurements, not flash capacity alone.
4. **Wire Format Evolution**:
   - _Phase 1_: `ObservationChunkV1` JSON payload with base64-encoded inner stream.
   - _Production_: Multipart binary HTTP POST containing a typed JSON manifest header and raw Zstandard-compressed binary body (`application/octet-stream`), eliminating base64 overhead.

---

### 7.2 Signed host capture pilot

Export a bounded QVET MCAP from the supported radar and GNSS/INS capture profile. The host command consumes MCAP; it does not control a radar, drive a vehicle or configure unsupported LiDAR hardware. The capture requires one initial configuration record, contiguous sequence numbers, synchronized device and reference time, and a measured calibration pinned in the worker.

`prepare` and the worker apply the same geometry checks. Each radar timestamp needs an exact synchronized GNSS pose or a bracketing pair no more than 250 ms apart. A recording that ends after its last fix fails before signing. Keep recording GNSS until the last retained radar sample has pose support. The worker separately checks the enrolled calibration and configured sensor identities. The operational profile records raw IMU but does not fuse it or admit LiDAR for commercial publication. The same MCAP, spool and worker accept a signed research profile with pinned LiDAR extrinsics. This does not certify compatibility with a particular physical pod.

```sh
python -m qvet_autonomy.collection.field_capture prepare capture.mcap capture-package --tenant TENANT --device DEVICE --epoch EPOCH --boot BOOT --calibration-sha256 CALIBRATION_DIGEST --clock-uncertainty-ns MEASURED_NANOSECONDS
python -m qvet_autonomy.collection.field_capture enqueue capture-package --public-key ENROLLED_PUBLIC_KEY --signature CAPTURE_SIGNATURE --db spool.sqlite --limit-bytes SPOOL_BYTES
python -m qvet_autonomy.collection.spool --db spool.sqlite --limit-bytes SPOOL_BYTES upload-one SERVICE_ORIGIN
```

Sign the exact `capture-package/signing-message.bin` bytes with the enrolled Ed25519 key, outside this tool. Pass the base58 signature. Keep the device credential in the approved secret store, configure it as `QVET_DEVICE_API_TOKEN` for upload, and keep the signing key off the spool host if the device supports a protected signer. Reuse the same spool after an interrupted upload. Run the capture worker with the matching calibration profile and verify tenant-visible status, input lineage and dataset digest.

The [ATECC608B product specification](https://www.microchip.com/en-us/product/ATECC608B) lists P-256 ECDSA/ECDH, not Ed25519. Do not select it for this signer. [PSIRT-150](https://www.microchip.com/en-us/solutions/technologies/embedded-security/how-to-report-potential-product-security-vulnerabilities/security-advisory-to-psirt-150-atecc608b-secure-element) separately covers physical, device-specific key recovery under lab conditions. It is not a remote compromise. [NXP identifies SE050E2 and SE051C2](https://community.nxp.com/t5/Secure-Authentication/EdgeLock-SE050-SE051-Capability-Inquiry-for-Ed25519-X25519-Based/m-p/2385108) as candidates. On the exact part and applet, generate a non-exportable test key, sign the full canonical message with pure Ed25519, and verify with the unchanged enrollment and upload APIs. Test maximum message length, signing latency, reboot and revocation before selecting a part. Do not substitute Ed25519ph or P-256, share keys across devices, or store settlement authority on the pod. Treat the vendor recommendation as procurement evidence, not device proof.

Bench checklist:

1. Obtain installation and recording approval. Mount the selected radar and GNSS/INS without interfering with the vehicle. Measure radar-to-device and device-to-vehicle transforms and verify axes on a known target.
2. Check clock offset and drift against GNSS PPS or an independent time reference. Confirm each radar record has a valid bracketing pose. Record sequence gaps, loss counters, boot identity, calibration and firmware. Do not fill missing Doppler or LiDAR with substitute values.
3. Log compressed bytes/h, worst write and modem current, temperature, and duty cycle, then measure usable Wh and storage reserve. Rehearse cellular loss, process restart, storage refusal, and supervised power interruption. Keep independent reference poses and any labels separate from estimator inputs. A LiDAR reference rig is optional validation equipment, not the base pod.
4. Record at least two mapping passes and a distinct evaluation pass. Agree on pose error, wrong-localization rate, coverage, freshness, latency and cost with the operator before collection. Log any planned sensor interruption as a distinct condition. No field or vehicle safety approval follows from host replay.
5. Assign a qualified mount and electrical reviewer. Validate mount retention, vibration, operating temperature, enclosure ingress, charging and shutdown, radome loss, recalibration and service access before any vehicle test. Use the target platform's verified-boot and recovery facilities. [MCUboot](https://docs.mcuboot.com/design.html) is an MCU candidate after target selection; host model signature tests do not verify firmware boot or rollback protection.

## 8. Power and Thermal Management State Machines

### 8.1 Power State Machine

```text
               +------------------+
               |    POWER_OFF     |
               +--------+---------+
                        | Power Button Press OR Dock Charger Attached
                        v
               +------------------+
               |   BOOT_SECURE    | (MCUboot Signature Verification)
               +--------+---------+
                        | Self-Test OK
                        v
        +----->+------------------+
        |      | STANDBY_SENSING  | (GNSS/IMU low-power, Radar sleep: <0.1 W)
        |      +--------+---------+
        | Stationary    | IMU Motion Threshold Exceeded (>0.5 m/s)
        | >5 Minutes    v
        |      +------------------+
        +------+  ACTIVE_CAPTURE  | (Radar 20 Hz, GNSS 10 Hz, IMU 100 Hz: ~2.5-3.5 W)
               +--------+---------+
                        | Battery Critical (SOC <10%)
                        v
               +------------------+
               |  BATTERY_FLUSH   | (Flush Local Spool to Cloud via Cellular: ~4.5 W)
               +--------+---------+
                        | Battery Exhausted OR Spool Flushed
                        v
               +------------------+
               |  CLEAN_SHUTDOWN  | (Zero volatile memory, sync flash, deep sleep)
               +------------------+
```

### 8.2 Thermal Derating State Machine

Automotive roof pods encounter direct solar radiation and extreme ambient temperatures.

| Operating Zone       | Board Temperature ($T$)                     | Hardware Action                                                                                                                  |
| -------------------- | ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| **Normal**           | $T < 65^\circ\text{C}$                      | Full 20 Hz radar capture, continuous cellular upload.                                                                            |
| **Warm Derate**      | $65^\circ\text{C} \le T < 75^\circ\text{C}$ | Reduce radar frame rate to 10 Hz; defer non-essential diagnostic uploads.                                                        |
| **Hot Throttle**     | $75^\circ\text{C} \le T < 85^\circ\text{C}$ | Reduce radar frame rate to 5 Hz; throttle cellular modem duty-cycle to 25%.                                                      |
| **Thermal Shutdown** | $T \ge 85^\circ\text{C}$                    | Disable radar RF transmissions immediately; flush critical state to flash; enter low-power sleep until $T \le 60^\circ\text{C}$. |

---

## 9. Canonical Replay Container: MCAP and Foxglove Tooling

Rather than inventing a bespoke recording container, QVET standardizes on **MCAP** (developed by Foxglove) as the canonical multimodal robotics log format for real hardware capture, simulation traces, and test benches.

### 9.1 MCAP Topic Layout

```text
/qvet/mobile/session_00281.mcap
  ├── /radar/points              (qvet.RadarFrameSI / ROS radar_msgs.RadarScan)
  ├── /gnss/nav_pvt              (qvet.MobilePoseV1 / NavSatFix)
  ├── /imu/raw                   (sensor_msgs.Imu: accel, gyro)
  ├── /device/health             (qvet.DeviceHealthV1)
  ├── /device/config             (Chirp profile hash, firmware version)
  └── /device/time_sync          (PPS clock offset and drift metrics)
```

### 9.2 Engineering Advantages of MCAP

- **Self-Contained Schemas**: Embeds JSON Schema or Protobuf definitions directly inside the file header, ensuring files remain readable decades later without external dependencies.
- **Indexed Seeking**: Fast random access and temporal scrubbing without reading the entire dataset into memory.
- **ASAM OSI 3.8 Alignment**: Aligns with the 2026 ASAM Open Simulation Interface standard for trace logging.
- **Foxglove Studio Integration**: Enables immediate 3D visualization, radar point-cloud playback, vehicle trajectory plotting, and diagnostics in Foxglove Studio without building custom GUI oscilloscopes.

---

## 10. Open-Source Ecosystem Strategy

QVET categorizes open-source projects into three strictly isolated tiers to protect venture proprietary value while avoiding commodity reinventing:

```text
 +-----------------------------------------------------------------------------------+
 | 1. PRODUCTION DEPENDENCY (Permissively licensed components integrated into core)   |
 |    - MCAP (Foxglove)       : Multimodal robotics container for capture and replay.  |
 |    - GeographicLib / PROJ  : Rigorous WGS84, ECEF, and local ENU coordinate math. |
 |    - Uber H3               : Discrete global hexagonal indexing for spatial data. |
 |    - @solana/kit           : Official modern TypeScript Solana client.             |
 |    - Kora                  : Fee sponsorship and gasless USDC rewards on Solana.   |
 |    - Hypothesis            : Property-based testing for packet decoders & contracts.|
 +-----------------------------------------------------------------------------------+
 | 2. INTEROPERABILITY TARGET (Adapters and exporters for customer ecosystem pull)   |
 |    - ROS radar_msgs        : Standardized FMCW radar return/scan/track interfaces. |
 |    - Lanelet2 / OpenDRIVE  : HD-map export formats for AV simulator ingestion.     |
 |    - ASAM OSI              : Open Simulation Interface for automated driving data. |
 |    - Autoware Foundation   : Consumer emulator testing QVET WorldGraph in AV stack.|
 |    - CARLA / ScenarioRunner: Simulation runtime feeding synthetic ObservationChunks.|
 +-----------------------------------------------------------------------------------+
 | 3. BENCHMARK & REFERENCE HARNESS (External baselines; strictly non-production)    |
 |    - OpenRadar (Apache-2.0): Independent TI mmWave DSP oracle for CFAR/FFT tests. |
 |    - GTSAM (BSD-3)         : Factor-graph reference for radar-inertial odometry.  |
 |    - RIO / HERO (Research) : Academic radar-inertial odometry benchmark harnesses. |
 |    - CityFlow / RESCO      : Independent multi-intersection traffic benchmarks.    |
 |    - Public Radar Datasets : (nuScenes, VoD, K-Radar) External validation ONLY.    |
 +-----------------------------------------------------------------------------------+
```

---

## 11. Hardware-in-the-Loop (HIL) Bench Validation and Acceptance Gates

Prior to firmware deployment or release tagging, the complete mobile capture stack must satisfy five automated acceptance gates:

| Gate                       | Validation Target                                                                        | Acceptance Threshold                                                                                                 | Failure Action         |
| -------------------------- | ---------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | ---------------------- |
| **G1: Checksum Integrity** | 100,000 synthetic / recorded radar and pose packets decoded.                             | **Zero** unhandled exceptions; 100% rejection of corrupted CRC-32C/SHA-256 packets.                                  | Reject build; halt CI. |
| **G2: Clock Monotonicity** | Continuous 72-hour accelerated timestamp stress test.                                    | **Zero** monotonic clock regressions; UTC uncertainty bounded within $\pm 100 \text{ ns}$ under simulated GNSS lock. | Fail timing gate.      |
| **G3: Spool Durability**   | Unannounced power cutoff during active flash spool write transaction.                    | **Zero** corrupted records upon reboot; automated SQLite/journal recovery.                                           | Reject flash driver.   |
| **G4: Thermal Derating**   | Environmental thermal chamber test ramp from $-20^\circ\text{C}$ to $+85^\circ\text{C}$. | Frame rate gracefully derated at $70^\circ\text{C}$; RF disabled cleanly at $85^\circ\text{C}$ without memory leak.  | Quarantine hardware.   |
| **G5: Boundary Isolation** | Static AST inspection (`tests/autonomy/test_boundary.py`).                               | **Zero** imports of `qvet_demo.integration`, `decision_engine`, or traffic controller code.                          | Hard CI failure.       |
