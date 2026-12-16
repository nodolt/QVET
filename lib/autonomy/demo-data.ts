// Generated deterministic autonomy demonstration data
// Source: 10-second multimodal MCAP session (session-3cd8859c9491127a)

import { latLngToCell } from "h3-js";

export const AUTONOMY_TARGET_H3_CELL = latLngToCell(41.7151, 44.8271, 9);

export type Point3 = readonly [number, number, number];

export interface WorldFeatureV1 {
  schema: "qvet.world_feature/1";
  schema_version: 1;
  feature_id: string;
  feature_type: string;
  coordinate_frame: "local_enu";
  geometry_xyz_m: readonly Point3[];
  first_seen_ns: number;
  last_seen_ns: number;
  observation_count: number;
  confidence: number;
  status: string;
  source_session_ids: readonly string[];
  source_chunk_ids: readonly string[];
}

export interface WorldTileV1 {
  schema: "qvet.world_tile/1";
  schema_version: 1;
  tile_id: string;
  version: number;
  parent_version: number | null;
  produced_at_ns: number;
  observation_from_ns: number;
  observation_to_ns: number;
  coordinate_frame: "local_enu";
  features: readonly WorldFeatureV1[];
  freshness_score: number;
  latest_useful_observation_ns: number | null;
  confidence: number;
  source_count: number;
  pipeline_version: string;
  input_session_ids: readonly string[];
  input_chunk_ids: readonly string[];
}

export interface BehaviorEventV1 {
  schema: "qvet.behavior_event/1";
  schema_version: 1;
  event_id: string;
  event_type: "ACCELERATE" | "DECELERATE" | "STOP" | "TURN";
  start_time_ns: number;
  end_time_ns: number;
  position_enu_m: Point3;
  confidence: number;
  metrics: {
    duration_s: number;
    peak_accel_mps2: number;
    speed_delta_mps: number;
    yaw_change_rad: number;
    turn_radius_m?: number;
    high_severity_braking?: number;
  };
  session_id: string;
  chunk_ids: readonly string[];
  algorithm_version: "behavior-rules/1.0.0";
}

export interface MappingMissionV1 {
  schema: "qvet.mapping_mission/1";
  schema_version: 1;
  mission_id: string;
  campaign_id: string;
  target_h3_cells: readonly string[];
  valid_from_ns: number;
  valid_until_ns: number;
  minimum_quality: number;
  currency: "USDC";
  budget_atomic: number;
  max_bounty_atomic: number;
  status: "DRAFT" | "OPEN" | "PAUSED" | "COMPLETED" | "CANCELLED";
  created_at_ns: number;
}

export interface RewardQuoteV1 {
  schema: "qvet.reward_quote/1";
  schema_version: 1;
  reward_quote_id: string;
  contribution_id: string;
  mission_id: string;
  session_id: string;
  chunk_ids: readonly string[];
  currency: "USDC";
  coverage_score: number;
  freshness_multiplier: number;
  quality_score: number;
  amount_atomic: number;
  pricing_version: string;
  created_at_ns: number;
  expires_at_ns: number;
}

export interface SettlementReceiptV1 {
  schema: "qvet.settlement_receipt/1";
  schema_version: 1;
  settlement_id: string;
  contribution_id: string;
  campaign_id: string;
  mission_id: string;
  recipient: string;
  mint: string;
  amount_atomic: number;
  network: string;
  transaction_signature: string | null;
  confirmation_status: "PENDING" | "SUBMITTED" | "CONFIRMED" | "FAILED";
  submitted_at_ns: number;
  confirmed_at_ns: number | null;
  idempotency_key: string;
  slot?: number | null;
}

export const AUTONOMY_SESSION_ID = "session-3cd8859c9491127a";
export const AUTONOMY_SESSION_START_NS = 1_800_000_000_000_000_000;
export const AUTONOMY_CHUNK_IDS: readonly string[] = Array.from(
  { length: 6 },
  (_, index) =>
    `${AUTONOMY_SESSION_ID}:chunk:${index.toString().padStart(6, "0")}`,
);

export const WORLD_TILE: WorldTileV1 = {
  schema: "qvet.world_tile/1",
  schema_version: 1,
  tile_id: AUTONOMY_TARGET_H3_CELL,
  version: 1,
  parent_version: null,
  produced_at_ns: 1_800_000_010_000_000_000,
  observation_from_ns: AUTONOMY_SESSION_START_NS,
  observation_to_ns: 1_800_000_010_000_000_000,
  coordinate_frame: "local_enu",
  freshness_score: 1,
  latest_useful_observation_ns: 1_800_000_010_000_000_000,
  confidence: 1,
  source_count: 1,
  pipeline_version: "autonomy-world/0.3.0",
  features: [
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:158acb844deb3e0f3cda",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000250000000,
      geometry_xyz_m: [[-5.001746, 89.906918, 0.449821]],
      last_seen_ns: 1800000009650000000,
      observation_count: 189,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:2f9fa058759167d66366",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[-5.0017, 29.978359, 0.499984]],
      last_seen_ns: 1800000003400000000,
      observation_count: 69,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:a634a8a49ccb5fc3f78d",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[-4.999903, 74.912423, 0.499832]],
      last_seen_ns: 1800000009300000000,
      observation_count: 187,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:78a5c813154a24ffe37f",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[-4.998861, 44.961916, 0.44996]],
      last_seen_ns: 1800000004650000000,
      observation_count: 94,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:42b15e317cabba6093e5",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[-4.998518, 59.946436, 0.399923]],
      last_seen_ns: 1800000005950000000,
      observation_count: 120,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:a4611eb7a53439f7fa37",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[-4.998315, 14.994331, 0.399997]],
      last_seen_ns: 1800000002150000000,
      observation_count: 44,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:bee2cc3379f29e5ecaee",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000250000000,
      geometry_xyz_m: [[4.999143, 89.909595, 0.499814]],
      last_seen_ns: 1800000010000000000,
      observation_count: 196,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:6cc46c199af3fa644d3c",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[5.000752, 29.97217, 0.399979]],
      last_seen_ns: 1800000010000000000,
      observation_count: 70,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:6514bb47d4629d407bbe",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[5.000802, 44.961335, 0.499953]],
      last_seen_ns: 1800000010000000000,
      observation_count: 96,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:5ea6b12b6d38d01d321d",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[5.00083, 74.910362, 0.399819]],
      last_seen_ns: 1800000010000000000,
      observation_count: 201,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:d33665320ca908b6e566",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[5.000845, 14.990812, 0.449989]],
      last_seen_ns: 1800000010000000000,
      observation_count: 45,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
    {
      confidence: 1,
      coordinate_frame: "local_enu",
      feature_id: "landmark:3da35833fd52b8538fa9",
      feature_type: "STATIC_RADAR_LANDMARK",
      first_seen_ns: 1800000000000000000,
      geometry_xyz_m: [[5.001419, 59.943667, 0.449907]],
      last_seen_ns: 1800000010000000000,
      observation_count: 127,
      schema: "qvet.world_feature/1",
      schema_version: 1,
      source_chunk_ids: [
        "session-3cd8859c9491127a:chunk:000000",
        "session-3cd8859c9491127a:chunk:000001",
        "session-3cd8859c9491127a:chunk:000002",
        "session-3cd8859c9491127a:chunk:000003",
        "session-3cd8859c9491127a:chunk:000004",
        "session-3cd8859c9491127a:chunk:000005",
      ],
      source_session_ids: ["session-3cd8859c9491127a"],
      status: "PUBLISHED",
    },
  ],
  input_session_ids: [AUTONOMY_SESSION_ID],
  input_chunk_ids: AUTONOMY_CHUNK_IDS,
};

export const BEHAVIOR_EVENTS: readonly BehaviorEventV1[] = [
  {
    schema: "qvet.behavior_event/1",
    schema_version: 1,
    event_id: "d9ed15f021c45665",
    event_type: "ACCELERATE",
    start_time_ns: AUTONOMY_SESSION_START_NS,
    end_time_ns: 1_800_000_002_000_000_000,
    confidence: 0.96,
    position_enu_m: [0.0, 4.12, 0.0],
    metrics: {
      duration_s: 2.0,
      peak_accel_mps2: 6.0,
      speed_delta_mps: 11.7,
      yaw_change_rad: 0.0,
    },
    session_id: AUTONOMY_SESSION_ID,
    chunk_ids: AUTONOMY_CHUNK_IDS,
    algorithm_version: "behavior-rules/1.0.0",
  },
  {
    schema: "qvet.behavior_event/1",
    schema_version: 1,
    event_id: "b87e2248a2cfeb37",
    event_type: "DECELERATE",
    start_time_ns: 1_800_000_005_500_000_000,
    end_time_ns: 1_800_000_007_500_000_000,
    confidence: 0.96,
    position_enu_m: [0.0, 61.79, 0.0],
    metrics: {
      duration_s: 2.0,
      high_severity_braking: 1,
      peak_accel_mps2: -6.0,
      speed_delta_mps: -12.0,
      yaw_change_rad: 0.0,
    },
    session_id: AUTONOMY_SESSION_ID,
    chunk_ids: AUTONOMY_CHUNK_IDS,
    algorithm_version: "behavior-rules/1.0.0",
  },
  {
    schema: "qvet.behavior_event/1",
    schema_version: 1,
    event_id: "7ebc1c0aac752de7",
    event_type: "TURN",
    start_time_ns: 1_800_000_008_500_000_000,
    end_time_ns: 1_800_000_010_000_000_000,
    confidence: 0.96,
    position_enu_m: [0.71, 66.52, 0.0],
    metrics: {
      duration_s: 1.5,
      peak_accel_mps2: 2.67,
      speed_delta_mps: 3.87,
      turn_radius_m: 2.21,
      yaw_change_rad: 1.52,
    },
    session_id: AUTONOMY_SESSION_ID,
    chunk_ids: AUTONOMY_CHUNK_IDS,
    algorithm_version: "behavior-rules/1.0.0",
  },
];

export const MAPPING_MISSION: MappingMissionV1 = {
  budget_atomic: 50000000,
  campaign_id: "urban-autonomy-pilot",
  created_at_ns: 1799913600000000000,
  currency: "USDC",
  max_bounty_atomic: 2500000,
  minimum_quality: 0.8,
  mission_id: "e06e0a1d3bfd01f2",
  schema: "qvet.mapping_mission/1",
  schema_version: 1,
  status: "OPEN",
  target_h3_cells: [AUTONOMY_TARGET_H3_CELL],
  valid_from_ns: 1800000000000000000,
  valid_until_ns: 1802592000000000000,
};

export const REWARD_QUOTE: RewardQuoteV1 = {
  amount_atomic: 2500000,
  chunk_ids: [
    "session-3cd8859c9491127a:chunk:000000",
    "session-3cd8859c9491127a:chunk:000001",
    "session-3cd8859c9491127a:chunk:000002",
    "session-3cd8859c9491127a:chunk:000003",
    "session-3cd8859c9491127a:chunk:000004",
    "session-3cd8859c9491127a:chunk:000005",
  ],
  contribution_id: "07978f98a3794bfb",
  coverage_score: 1,
  created_at_ns: 1800000010000000000,
  currency: "USDC",
  expires_at_ns: 1800003610000000000,
  freshness_multiplier: 1.250008595526,
  mission_id: "e06e0a1d3bfd01f2",
  pricing_version: "reward/1.0.0",
  quality_score: 1,
  reward_quote_id: "5f9b86a7b421c3fc",
  schema: "qvet.reward_quote/1",
  schema_version: 1,
  session_id: "session-3cd8859c9491127a",
};

export const SETTLEMENT_RECEIPT: SettlementReceiptV1 = {
  amount_atomic: 2500000,
  campaign_id: "urban-autonomy-pilot",
  confirmation_status: "CONFIRMED",
  confirmed_at_ns: 1800000010000000000,
  contribution_id: "07978f98a3794bfb",
  idempotency_key: "5f9b86a7b421c3fc",
  mint: "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
  mission_id: "e06e0a1d3bfd01f2",
  network: "mock://localnet",
  recipient: "7oC6fUPzwx7ESSwFYFLQLnqWcodRZra1zVkJwqi2sBdw",
  schema: "qvet.settlement_receipt/1",
  schema_version: 1,
  settlement_id: "374363a53f2d93b1",
  slot: 379532,
  submitted_at_ns: 1800000010000000000,
  transaction_signature:
    "2MYgokK5yBay1FdFNSfDUK23HgiUNY5xEcswVwrLZo559Jf6PRPe7KDQ5VAWtu8CFKYoV6gMckY494m2JdL7GrZT",
};
