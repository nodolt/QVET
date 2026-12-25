# Data contracts

QVET exchanges versioned JSON contracts. The JSON Schemas in `schemas/autonomy/` are the source of truth, and the Python classes in `qvet_autonomy/contracts/` and `qvet_autonomy/replay/records.py` validate the same fields. This page owns the shared rules and the schema list.

## Rules

- Every contract has a stable name and an integer version. A published version never changes meaning; a new meaning gets a new version.
- Unknown values are `null`. Producers do not fill gaps with estimates.
- Arrays are bounded, and malformed input is rejected rather than filtered.
- Contracts carry no driver identity, vehicle VIN, network address or traffic-signal fields.
- Contributor identity never appears in a customer product.

## Schemas

<!-- generated:data-schemas -->

| Schema file                                                                                   | Identifier                              | Python class          | Required fields                                                                                                                                                                                                                                                                                                    |
| --------------------------------------------------------------------------------------------- | --------------------------------------- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [qvet.behavior_event.v1.json](../../schemas/autonomy/qvet.behavior_event.v1.json)             | `qvet.behavior_event/1`                 | `BehaviorEventV1`     | `event_id`, `event_type`, `start_time_ns`, `end_time_ns`, `position_enu_m`, `confidence`, `metrics`, `session_id`, `chunk_ids`, `algorithm_version`                                                                                                                                                                |
| [qvet.capture_dataset.v1.json](../../schemas/autonomy/qvet.capture_dataset.v1.json)           | `qvet.capture_dataset/1`                |                       | `tile_id`, `tile_version`, `data_sha256`, `data`                                                                                                                                                                                                                                                                   |
| [qvet.capture_manifest.v1.json](../../schemas/autonomy/qvet.capture_manifest.v1.json)         | Envelope                                |                       | `manifest`, `signature`                                                                                                                                                                                                                                                                                            |
| [qvet.device_config.v1.json](../../schemas/autonomy/qvet.device_config.v1.json)               | `qvet.device_config/1`                  | `DeviceConfigV1`      | `session_id`, `configured_at_ns`, `sensor_config_hash`, `firmware_version`, `capture_profile`, `radar_frequency_band_ghz`, `source_dataset`, `source_license`, `source_attribution`, `source_url`                                                                                                                  |
| [qvet.device_health.v1.json](../../schemas/autonomy/qvet.device_health.v1.json)               | `qvet.device_health/1`                  | `DeviceHealthV1`      | `session_id`, `seq`, `device_monotonic_ns`, `battery_soc_pct`, `battery_voltage_mv`, `charging_active`, `board_temp_c`, `radar_temp_c`, `spool_used_bytes`, `spool_total_bytes`, `unuploaded_chunks`, `cellular_rsrp_dbm`, `network_rat`, `modem_connected`, `radar_dropped_frames`, `confidence`                  |
| [qvet.imu_sample.v1.json](../../schemas/autonomy/qvet.imu_sample.v1.json)                     | `qvet.imu_sample/1`                     | `ImuSampleV1`         | `session_id`, `seq`, `device_monotonic_ns`, `utc_ns`, `coordinate_frame`, `acceleration_mps2`, `acceleration_confidence`, `angular_velocity_rps`, `angular_velocity_confidence`                                                                                                                                    |
| [qvet.lidar_frame.v1.json](../../schemas/autonomy/qvet.lidar_frame.v1.json)                   | `qvet.lidar_frame/1`                    |                       | `session_id`, `sensor_id`, `frame_seq`, `utc_ns`, `clock_uncertainty_ns`, `coordinate_frame`, `points`                                                                                                                                                                                                             |
| [qvet.maintenance_registry.v1.json](../../schemas/autonomy/qvet.maintenance_registry.v1.json) | `qvet.maintenance_registry/1`           |                       | `subsystems`                                                                                                                                                                                                                                                                                                       |
| [qvet.mission.v1.json](../../schemas/autonomy/qvet.mission.v1.json)                           | `qvet.mapping_mission/1`                | `MappingMissionV1`    | `mission_id`, `campaign_id`, `target_h3_cells`, `valid_from_ns`, `valid_until_ns`, `minimum_quality`, `currency`, `budget_atomic`, `max_bounty_atomic`, `status`, `created_at_ns`                                                                                                                                  |
| [qvet.mobile_observation.v1.json](../../schemas/autonomy/qvet.mobile_observation.v1.json)     | `qvet.mobile_observation/1`             | `MobileObservationV1` | `session_id`, `observation_id`, `time_ns`, `pose_ref`, `pose_confidence`, `sensor_id`, `coordinate_frame`, `radar_frame_ref`, `radar_confidence`, `clock_confidence`, `quality_confidence`                                                                                                                         |
| [qvet.mobile_pose.v1.json](../../schemas/autonomy/qvet.mobile_pose.v1.json)                   | `qvet.mobile_pose/1`                    | `MobilePoseV1`        | `session_id`, `seq`, `device_monotonic_ns`, `utc_ns`, `utc_uncertainty_ns`, `utc_confidence`, `lat_deg`, `lon_deg`, `alt_m`, `position_confidence`, `orientation_enu_xyzw`, `orientation_confidence`, `velocity_enu_mps`, `velocity_confidence`, `position_covariance_m2`, `orientation_covariance_rad2`, `source` |
| [qvet.observation_chunk.v1.json](../../schemas/autonomy/qvet.observation_chunk.v1.json)       | `qvet.observation_chunk/1`              | `ObservationChunkV1`  | `session_id`, `chunk_id`, `sequence_start`, `sequence_end`, `capture_start_ns`, `capture_end_ns`, `sensor_config_hash`, `firmware_version`, `codec`, `checksum_sha256`, `payload_base64`, `uncompressed_size_bytes`, `compressed_size_bytes`, `confidence`                                                         |
| [qvet.perception_research.v1.json](../../schemas/autonomy/qvet.perception_research.v1.json)   | `qvet.worldgraph.perception_research/1` |                       | `status`, `evidence_class`, `input_manifest_sha256`, `source`, `partitions`, `models`, `registration`, `track_frame`, `track_algorithm`, `track_uncertainty`, `tracks`                                                                                                                                             |
| [qvet.radar_observation.v1.json](../../schemas/autonomy/qvet.radar_observation.v1.json)       | Envelope                                |                       | `observation`, `radar_frame`                                                                                                                                                                                                                                                                                       |
| [qvet.reward_quote.v1.json](../../schemas/autonomy/qvet.reward_quote.v1.json)                 | `qvet.reward_quote/1`                   | `RewardQuoteV1`       | `reward_quote_id`, `contribution_id`, `mission_id`, `session_id`, `chunk_ids`, `currency`, `coverage_score`, `freshness_multiplier`, `quality_score`, `amount_atomic`, `pricing_version`, `created_at_ns`, `expires_at_ns`                                                                                         |
| [qvet.settlement_receipt.v1.json](../../schemas/autonomy/qvet.settlement_receipt.v1.json)     | `qvet.settlement_receipt/1`             | `SettlementReceiptV1` | `settlement_id`, `contribution_id`, `campaign_id`, `mission_id`, `recipient`, `mint`, `amount_atomic`, `network`, `transaction_signature`, `confirmation_status`, `submitted_at_ns`, `confirmed_at_ns`, `idempotency_key`                                                                                          |
| [qvet.world_tile.v1.json](../../schemas/autonomy/qvet.world_tile.v1.json)                     | `qvet.world_tile/1`                     | `WorldTileV1`         | `version`, `tile_id`, `parent_version`, `produced_at_ns`, `observation_from_ns`, `observation_to_ns`, `coordinate_frame`, `features`, `freshness_score`, `latest_useful_observation_ns`, `confidence`, `source_count`, `pipeline_version`, `input_session_ids`, `input_chunk_ids`                                  |

<!-- /generated:data-schemas -->

`Envelope` files wrap other contracts and carry no identifier of their own.

## Units and frames

- Distances are metres, speeds are metres per second and internal angles are radians. An angle in degrees says so in its field name.
- Timestamps are integer nanoseconds. `device_monotonic_ns` orders samples on one device. `utc_ns` is set only when a valid time fix exists, with its uncertainty beside it.
- Exports encode nanosecond values as decimal strings.
- WGS84 latitude and longitude apply at the global boundary. Geometry uses a local East-North-Up frame.
- Money is a positive integer in atomic units, within both the JavaScript safe-integer range and the unsigned 64-bit range used on-chain.

## Identifiers and lineage

Identifiers are SHA-256 prefixes over canonical JSON, so the same input always produces the same ID.

- A behavior event ID covers the session, event type and start time.
- A mission ID covers every field that defines the mission.
- A contribution ID covers the session and its ordered chunk list.
- A reward quote ID covers the contribution, mission, amount, pricing factors, pricing version and validity window.

Pricing factors use exact decimals before the atomic multiplication. Derived records keep the session and chunk IDs they came from. Each settlement ID pays at most once.

## Contract notes

### World tiles

`WorldGraphStore` keeps every `WorldTileV1` version in full. A consumer reads the latest version or a named earlier version and computes differences locally.

### Behavior events

The classifier emits `STOP`, `ACCELERATE`, `DECELERATE` and `TURN` for the ego vehicle.

### LiDAR frames

The optional `/qvet/lidar` channel uses [qvet.lidar_frame/1](../../schemas/autonomy/qvet.lidar_frame.v1.json). It carries an immutable sensor ID, increasing scan sequence, UTC scan timestamp and up to 1,024 XYZ returns in signed integer millimetres in `lidar_sensor`. Return offsets are signed integer nanoseconds in the preceding 150 ms. The worker rejects more than 32,768 returns per capture, out-of-bracket points, conflicting sensor IDs, and unauthenticated or uncalibrated LiDAR. A configured LiDAR that disappears is an error. Unknown clock uncertainty is explicit and restricted to attributed research.

### Settlement receipts

A mock receipt tests local idempotency and serialization. No on-chain transfer takes place.

### Recorded short-horizon motion

The optional `capture_dataset` field `research_motion` contains short-horizon motion estimates from signed Boreas-RT recordings, on radar scan-completion and LiDAR sweep timestamps. The recorded DMU41 sensor defines `device_body`, and the signed calibration pins its transform to the vehicle reference origin. The worker takes the initial local displacement and velocity from one published INS pose and uses no later INS pose as input. Radar and LiDAR set the query times and supply no motion correction. The mapped geometry remains INS-assisted. A missing initial pose, an IMU gap over 40 ms or the three-second horizon produces null motion, and covariance remains unknown. The field is research only and does not affect paid admission.

## Recordings

Captures and replays use MCAP. `qvet_autonomy/replay/channel_registry.py` defines the channels, and each recording embeds their JSON Schemas. The LiDAR channel is optional.
