export type Vector3 = readonly [number, number, number];

export interface DemoTrajectorySample {
  timestamp_ns: number;
  time_s: number;
  position_enu_m: Vector3;
  velocity_enu_mps: Vector3;
  speed_mps: number;
  acceleration_mps2: number;
  yaw_rad: number;
  yaw_rate_rps: number;
}

export interface DemoRadarPoint {
  range_m: number;
  azimuth_rad: number;
  elevation_rad: number;
  doppler_velocity_mps: number | null;
  snr_db: number | null;
  power_db: number | null;
  position_radar_m: Vector3;
}

export interface DemoRadarFrame {
  time_s: number;
  detections: readonly DemoRadarPoint[];
}

export interface DemoWorldFeature {
  feature_id: string;
  confidence: number;
  geometry_xyz_m: readonly Vector3[];
}

export type DemoViewMode = "bev" | "perspective";
export type DemoCoordinateFrame = "body" | "enu" | "worldgraph";
export type DemoSystemMode = "replay" | "campaign";
export interface DemoBehaviorEvent {
  event_type: string;
  start_time_ns: number;
  end_time_ns: number;
}

export interface DemoBundle {
  bundle_payload_sha256: string;
  session_metadata: {
    session_id: string;
    mcap_sha256: string;
    observation_from_ns: number;
    observation_to_ns: number;
    duration_s: number;
    total_messages: number;
    radar_detections: number;
    source_dataset: string | null;
    source_license: string | null;
    source_attribution: string | null;
    source_url: string | null;
    pose_source: string | null;
  };
  trajectory: readonly DemoTrajectorySample[];
  radar_frames: readonly DemoRadarFrame[];
  world_before: { version: number; freshness_score: number };
  world_after: {
    version: number;
    freshness_score: number;
    features: readonly DemoWorldFeature[];
  };
  behavior_events: readonly DemoBehaviorEvent[];
  target_h3_cell: {
    index: string;
    resolution: number;
    boundary_wgs84_deg: readonly (readonly [number, number])[];
    baseline_freshness: number;
    refreshed_freshness: number;
  };
  mission_and_reward: {
    mission: {
      mission_id: string;
      campaign_id: string;
      budget_atomic: number;
      max_bounty_atomic: number;
    };
    reward_quote: {
      reward_quote_id: string;
      contribution_id: string;
      mission_id: string;
      amount_atomic: number;
      created_at_ns: number;
      expires_at_ns: number;
    };
    fee_bps: number;
    fee_breakdown: {
      contributor_payout_atomic: number;
      treasury_fee_atomic: number;
    };
  };
}

type JsonRecord = Record<string, unknown>;

function record(value: unknown, field: string): JsonRecord {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new TypeError(`${field} must be an object`);
  }
  return Object.fromEntries(Object.entries(value));
}

function numberValue(value: unknown, field: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new TypeError(`${field} must be a finite number`);
  }
  return value;
}

function stringValue(value: unknown, field: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw new TypeError(`${field} must be a non-empty string`);
  }
  return value;
}

function nullableStringValue(value: unknown, field: string): string | null {
  if (value === null || value === undefined) return null;
  return stringValue(value, field);
}

function nullableNumberValue(value: unknown, field: string): number | null {
  if (value === null || value === undefined) return null;
  return numberValue(value, field);
}

function arrayValue(value: unknown, field: string): readonly unknown[] {
  if (!Array.isArray(value)) throw new TypeError(`${field} must be an array`);
  return value;
}

function vector(value: unknown, field: string): Vector3 {
  const items = arrayValue(value, field);
  if (items.length !== 3)
    throw new TypeError(`${field} must have three values`);
  return [
    numberValue(items[0], `${field}[0]`),
    numberValue(items[1], `${field}[1]`),
    numberValue(items[2], `${field}[2]`),
  ];
}

export function parseDemoBundle(value: unknown): DemoBundle {
  const root = record(value, "demo bundle");
  const session = record(root.session_metadata, "session_metadata");
  const worldBefore = record(root.world_before, "world_before");
  const worldAfter = record(root.world_after, "world_after");
  const target = record(root.target_h3_cell, "target_h3_cell");
  const market = record(root.mission_and_reward, "mission_and_reward");
  const mission = record(market.mission, "mission");
  const quote = record(market.reward_quote, "reward_quote");
  const fees = record(market.fee_breakdown, "fee_breakdown");
  return {
    bundle_payload_sha256: stringValue(
      root.bundle_payload_sha256,
      "bundle_payload_sha256",
    ),
    session_metadata: {
      session_id: stringValue(session.session_id, "session_id"),
      mcap_sha256: stringValue(session.mcap_sha256, "mcap_sha256"),
      observation_from_ns: numberValue(
        session.observation_from_ns,
        "observation_from_ns",
      ),
      observation_to_ns: numberValue(
        session.observation_to_ns,
        "observation_to_ns",
      ),
      duration_s: numberValue(session.duration_s, "duration_s"),
      total_messages: numberValue(session.total_messages, "total_messages"),
      radar_detections: numberValue(
        session.radar_detections,
        "radar_detections",
      ),
      source_dataset: nullableStringValue(
        session.source_dataset,
        "source_dataset",
      ),
      source_license: nullableStringValue(
        session.source_license,
        "source_license",
      ),
      source_attribution: nullableStringValue(
        session.source_attribution,
        "source_attribution",
      ),
      source_url: nullableStringValue(session.source_url, "source_url"),
      pose_source: nullableStringValue(session.pose_source, "pose_source"),
    },
    trajectory: arrayValue(root.trajectory, "trajectory").map(parseTrajectory),
    radar_frames: arrayValue(root.radar_frames, "radar_frames").map(
      parseRadarFrame,
    ),
    world_before: {
      version: numberValue(worldBefore.version, "world_before.version"),
      freshness_score: numberValue(
        worldBefore.freshness_score,
        "world_before.freshness_score",
      ),
    },
    world_after: {
      version: numberValue(worldAfter.version, "world_after.version"),
      freshness_score: numberValue(
        worldAfter.freshness_score,
        "world_after.freshness_score",
      ),
      features: arrayValue(worldAfter.features, "world_after.features").map(
        parseFeature,
      ),
    },
    behavior_events: arrayValue(root.behavior_events, "behavior_events").map(
      parseEvent,
    ),
    target_h3_cell: {
      index: stringValue(target.index, "target_h3_cell.index"),
      resolution: numberValue(target.resolution, "target_h3_cell.resolution"),
      boundary_wgs84_deg: arrayValue(
        target.boundary_wgs84_deg,
        "boundary_wgs84_deg",
      ).map((point, index) => {
        const values = arrayValue(point, `boundary[${index}]`);
        if (values.length !== 2)
          throw new TypeError("H3 boundary point must have two values");
        return [
          numberValue(values[0], "latitude"),
          numberValue(values[1], "longitude"),
        ];
      }),
      baseline_freshness: numberValue(
        target.baseline_freshness,
        "baseline_freshness",
      ),
      refreshed_freshness: numberValue(
        target.refreshed_freshness,
        "refreshed_freshness",
      ),
    },
    mission_and_reward: {
      mission: {
        mission_id: stringValue(mission.mission_id, "mission_id"),
        campaign_id: stringValue(mission.campaign_id, "campaign_id"),
        budget_atomic: numberValue(mission.budget_atomic, "budget_atomic"),
        max_bounty_atomic: numberValue(
          mission.max_bounty_atomic,
          "max_bounty_atomic",
        ),
      },
      reward_quote: {
        reward_quote_id: stringValue(quote.reward_quote_id, "reward_quote_id"),
        contribution_id: stringValue(quote.contribution_id, "contribution_id"),
        mission_id: stringValue(quote.mission_id, "reward_quote.mission_id"),
        amount_atomic: numberValue(quote.amount_atomic, "amount_atomic"),
        created_at_ns: numberValue(quote.created_at_ns, "created_at_ns"),
        expires_at_ns: numberValue(quote.expires_at_ns, "expires_at_ns"),
      },
      fee_bps: numberValue(market.fee_bps, "fee_bps"),
      fee_breakdown: {
        contributor_payout_atomic: numberValue(
          fees.contributor_payout_atomic,
          "contributor_payout_atomic",
        ),
        treasury_fee_atomic: numberValue(
          fees.treasury_fee_atomic,
          "treasury_fee_atomic",
        ),
      },
    },
  };
}

function parseTrajectory(value: unknown): DemoTrajectorySample {
  const item = record(value, "trajectory sample");
  return {
    timestamp_ns: numberValue(item.timestamp_ns, "timestamp_ns"),
    time_s: numberValue(item.time_s, "time_s"),
    position_enu_m: vector(item.position_enu_m, "position_enu_m"),
    velocity_enu_mps: vector(item.velocity_enu_mps, "velocity_enu_mps"),
    speed_mps: numberValue(item.speed_mps, "speed_mps"),
    acceleration_mps2: numberValue(item.acceleration_mps2, "acceleration_mps2"),
    yaw_rad: numberValue(item.yaw_rad, "yaw_rad"),
    yaw_rate_rps: numberValue(item.yaw_rate_rps, "yaw_rate_rps"),
  };
}

function parseRadarFrame(value: unknown): DemoRadarFrame {
  const item = record(value, "radar frame");
  return {
    time_s: numberValue(item.time_s, "radar time_s"),
    detections: arrayValue(item.detections, "detections").map((detection) => {
      const point = record(detection, "radar detection");
      return {
        range_m: numberValue(point.range_m, "range_m"),
        azimuth_rad: numberValue(point.azimuth_rad, "azimuth_rad"),
        elevation_rad: numberValue(point.elevation_rad, "elevation_rad"),
        doppler_velocity_mps: nullableNumberValue(
          point.doppler_velocity_mps,
          "doppler_velocity_mps",
        ),
        snr_db: nullableNumberValue(point.snr_db, "snr_db"),
        power_db: nullableNumberValue(point.power_db, "power_db"),
        position_radar_m: vector(point.position_radar_m, "position_radar_m"),
      };
    }),
  };
}

function parseFeature(value: unknown): DemoWorldFeature {
  const item = record(value, "world feature");
  return {
    feature_id: stringValue(item.feature_id, "feature_id"),
    confidence: numberValue(item.confidence, "confidence"),
    geometry_xyz_m: arrayValue(item.geometry_xyz_m, "geometry_xyz_m").map(
      (point) => vector(point, "geometry point"),
    ),
  };
}

function parseEvent(value: unknown): DemoBehaviorEvent {
  const item = record(value, "behavior event");
  return {
    event_type: stringValue(item.event_type, "event_type"),
    start_time_ns: numberValue(item.start_time_ns, "start_time_ns"),
    end_time_ns: numberValue(item.end_time_ns, "end_time_ns"),
  };
}
