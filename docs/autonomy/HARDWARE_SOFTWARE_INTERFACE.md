# Hardware and software interface

This page owns the boundary between QVET's sensor device and the software that receives its captures. QVET Pod, QVET Mobile and QVET Node are names for the same multi-fusion radar sensor device.

QVET has a working hardware prototype. The capture format, signing, upload spool and worker are implemented and tested on a host computer. The component, power, temperature and enclosure figures below are specifications, not measurements.

See the [architecture](ARCHITECTURE.md) for the whole system and [device trust](MULTIMODAL_AND_DEVICE_TRUST.md) for registration, signed updates and field release gates.

## Boundary

| On the device                                           | Off the device                                         |
| ------------------------------------------------------- | ------------------------------------------------------ |
| Radar signal processing: range, Doppler, angle and CFAR | Validation, time alignment and coordinate transforms   |
| GNSS, IMU and health sampling                           | Static landmarks, WorldGraph tiles and behavior events |
| Timestamps, sequence numbers and configuration digests  | Freshness, missions and reward quotes                  |
| Capture signing, local spool and resumable upload       | Buyer access and settlement                            |

Radar signal processing stays on the radar chip because raw ADC samples run at 100 to 400 MB/s per front end. The pod uploads sparse detections with position, radial velocity, radar cross section and signal-to-noise ratio.

The pod needs no CAN connection to the vehicle and no phone.

## Components

The table lists the component options for each subsystem. A part is approved for field use when it passes the bench checks below on the selected rig.

| Subsystem          | Options                                                  | Role                                                                  |
| ------------------ | -------------------------------------------------------- | --------------------------------------------------------------------- |
| Radar              | 76-81 GHz FMCW SoC, TI AWR2944 or AWR1843 class          | 10 to 20 Hz detections                                                |
| Position and time  | Multi-band GNSS receiver, u-blox ZED-F9P class, with PPS | 10 Hz pose and UTC                                                    |
| Motion             | 6-axis automotive IMU, Bosch SMI230 or ST ASM330 class   | 100 to 200 Hz acceleration and angular rate                           |
| Capture supervisor | Cortex-M7/M33 with Zephyr, or a low-power Linux host     | Timing, buffering, health and upload                                  |
| Secure element     | NXP SE050E2 or SE051C2                                   | Non-exportable Ed25519 capture key                                    |
| Storage            | 8 to 32 GB high-endurance eMMC                           | Upload spool                                                          |
| Uplink             | LTE Cat-M1, Cat-4 or 5G modem                            | Resumable upload                                                      |
| Power              | Rechargeable pack with off-vehicle USB-C charging        | Independent supply; capacity follows from measured duty cycle         |
| Enclosure          | Roof-mounted polycarbonate and aluminium pod             | Protection; bench checks cover ingress, temperature, RF and vibration |

### Secure element selection

The capture format needs pure Ed25519. The [ATECC608B](https://www.microchip.com/en-us/product/ATECC608B) supports P-256 ECDSA and ECDH, so it cannot sign captures. [NXP lists SE050E2 and SE051C2](https://community.nxp.com/t5/Secure-Authentication/EdgeLock-SE050-SE051-Capability-Inquiry-for-Ed25519-X25519-Based/m-p/2385108) as Ed25519 candidates.

On the exact part and applet, generate a non-exportable test key, sign a full canonical message and verify it through the existing enrollment and upload APIs. Measure the maximum message length and signing latency, and test reboot and revocation. Do not substitute Ed25519ph or P-256, share keys between devices or keep a settlement key on the pod.

## Capture profiles

| Profile      | Streams                                                                       | Specified data rate                  |
| ------------ | ----------------------------------------------------------------------------- | ------------------------------------ |
| `NORMAL`     | Radar detections, 10 Hz pose, 100 Hz IMU and 1 Hz health                      | 15 to 45 kB/s, or 54 to 162 MB/h     |
| `DIAGNOSTIC` | `NORMAL` plus Doppler summaries, noise floors, satellite and modem statistics | 50 to 120 kB/s                       |
| `RAW_BENCH`  | Raw ADC samples or radar cubes over a lab interface                           | 100 to 400 MB/s, never sent over LTE |

The `NORMAL` and `DIAGNOSTIC` rates are compressed and exclude request and retry overhead.

## Recording format

A capture is an MCAP file. Each channel embeds its JSON Schema. The [schema table](DATA_CONTRACTS.md#schemas) lists the fields.

| Channel               | Content                                                    |
| --------------------- | ---------------------------------------------------------- |
| `/qvet/radar`         | Radar frames with detections in `radar_sensor`             |
| `/qvet/gnss`          | Position, orientation, velocity, covariance and confidence |
| `/qvet/imu`           | Raw acceleration and angular rate                          |
| `/qvet/device_health` | Battery, temperature, spool, modem and dropped frames      |
| `/qvet/device_config` | Firmware version, configuration digest and capture profile |
| `/qvet/lidar`         | Optional LiDAR returns for signed research captures        |

Positive radial velocity means the target is moving away.

## Time

- `device_monotonic_ns` orders every sample on one device and never moves backwards.
- `utc_ns` is present only with a valid time fix. `utc_uncertainty_ns` and `utc_confidence` travel with it.
- The device clock is specified to follow GNSS PPS. When the fix is lost, uncertainty grows and confidence falls.

## Coordinate frames

Every spatial value names its frame. All frames are right-handed.

| Frame          | Origin                                   | Axes                           |
| -------------- | ---------------------------------------- | ------------------------------ |
| `radar_sensor` | Radar antenna centre                     | X right, Y boresight, Z up     |
| `device_body`  | Centre of the pod base plate             | X right, Y forward, Z up       |
| `vehicle_body` | Rear axle centre projected onto the road | X right, Y forward, Z up       |
| `local_enu`    | Session or tile origin                   | X east, Y north, Z up          |
| `wgs84`        | WGS84 ellipsoid                          | Latitude, longitude and height |

The calibration manifest carries the measured radar-to-device and device-to-vehicle transforms and is pinned by digest. `qvet_autonomy/localization/geo.py` converts WGS84 to local ENU.

A 3x3 covariance is stored as six values in the order `xx, xy, xz, yy, yz, zz`. The variances at positions 0, 3 and 5 cannot be negative.

## Spool and upload

1. The spool commits every signed request to disk before sending it.
2. It advances only after the server acknowledges the intended session.
3. It refuses a new capture when it reaches its byte limit, and counts the refused bytes. It never deletes a capture to make room.
4. Uploaded captures stay in the spool as retained copies and count toward the limit.
5. An interrupted upload resumes from the same database.

At the `NORMAL` rate, 24 hours of compressed data takes 1.30 to 3.89 GB before journals, retries and reserve. The [collection guide](INTELLIGENCE.md#pilot-operator-workflow) owns the operator steps.

## Signed host capture pilot

Export an MCAP recording from the supported radar and GNSS/INS profile. The recording needs one initial configuration record, contiguous sequence numbers, synchronized device and reference time, and a measured calibration pinned in the worker.

Each radar timestamp needs an exact GNSS pose or a bracketing pair at most 250 ms apart. `prepare` and the worker apply the same check, so a recording that ends after its last fix fails before signing. Keep recording GNSS until the last radar sample has pose support.

The operational profile records raw IMU data without fusing it and does not admit LiDAR for sale. A signed research profile accepts LiDAR with pinned extrinsics.

```sh
python -m qvet_autonomy.collection.field_capture prepare capture.mcap capture-package --tenant TENANT --device DEVICE --epoch EPOCH --boot BOOT --calibration-sha256 CALIBRATION_DIGEST --clock-uncertainty-ns MEASURED_NANOSECONDS
python -m qvet_autonomy.collection.field_capture enqueue capture-package --public-key ENROLLED_PUBLIC_KEY --signature CAPTURE_SIGNATURE --db spool.sqlite --limit-bytes SPOOL_BYTES
python -m qvet_autonomy.collection.spool --db spool.sqlite --limit-bytes SPOOL_BYTES upload-one SERVICE_ORIGIN
```

Sign the exact bytes of `capture-package/signing-message.bin` with the enrolled Ed25519 key outside this tool, and pass the base58 signature. Keep the device credential in a secret store and set it as `QVET_DEVICE_API_TOKEN` for the upload. Then run the capture worker with the matching calibration and check the published status, lineage and dataset digest.

### Bench checklist

1. Get approval for the installation and the recording. Mount the radar and GNSS/INS without interfering with the vehicle. Measure both transforms and check the axes on a known target.
2. Check clock offset and drift against PPS or an independent reference. Confirm a bracketing pose for every radar record. Log sequence gaps, loss counters, boot identity, calibration and firmware. Leave missing Doppler or LiDAR values missing.
3. Log compressed bytes per hour, peak write and modem current, temperature and duty cycle. Measure usable Wh and storage reserve. Rehearse cellular loss, process restart, storage refusal and supervised power cuts.
4. Record at least two mapping passes and a separate evaluation pass. Agree on limits for pose error, wrong localization, coverage, freshness, latency and cost before collecting. Keep reference poses and labels out of the estimator inputs.
5. Have a qualified reviewer approve the mount and electrical design. Test mount retention, vibration, temperature, ingress, charging, shutdown and radome loss before any vehicle test. Use the platform's verified boot; [MCUboot](https://docs.mcuboot.com/design.html) is a candidate for microcontrollers.

A vehicle test needs the approvals in steps 1 and 5.

## Power and temperature limits

| State          | Behavior                                                               | Specified power |
| -------------- | ---------------------------------------------------------------------- | --------------- |
| Secure boot    | Verify firmware and run a self-test                                    |                 |
| Standby        | Radar asleep, GNSS and IMU at low power; wake on motion above 0.5 m/s  | Below 0.1 W     |
| Active capture | Radar 20 Hz, GNSS 10 Hz, IMU 100 Hz; return to standby after 5 minutes | 2.5 to 3.5 W    |
| Battery flush  | Below 10% charge, stop capture and upload the spool                    | About 4.5 W     |
| Clean shutdown | Sync storage and power down                                            |                 |

| Board temperature | Action                                                                  |
| ----------------- | ----------------------------------------------------------------------- |
| Below 65 C        | Full 20 Hz radar capture and continuous upload                          |
| 65 C to 75 C      | Reduce radar to 10 Hz and defer diagnostic uploads                      |
| 75 C to 85 C      | Reduce radar to 5 Hz and limit the modem to a 25% duty cycle            |
| 85 C and above    | Stop radar transmission, sync storage and sleep until the board is 60 C |

## Hardware acceptance targets

| Gate             | Test                                  | Target                                                           |
| ---------------- | ------------------------------------- | ---------------------------------------------------------------- |
| Packet integrity | Decode 100,000 radar and pose packets | Every corrupted packet rejected, no unhandled error              |
| Clock            | 72-hour accelerated timestamp test    | No backwards step; UTC uncertainty within 100 ns under GNSS lock |
| Spool durability | Power cuts during active writes       | No corrupted record after reboot                                 |
| Temperature      | Chamber ramp from -20 C to 85 C       | Radar rate reduced at 65 C and transmission stopped at 85 C      |

## Interoperability

`export-ros` writes ROS 2 `radar_msgs` JSON and `export-geojson` writes WGS84 GeoJSON. MCAP recordings open in any tool that supports the format.
