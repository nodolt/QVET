export const NodeStatus = {
  Active: 0,
  Degraded: 1,
  Maintenance: 2,
  Suspended: 3,
  EmergencyPriority: 4,
} as const;

export type NodeStatus = (typeof NodeStatus)[keyof typeof NodeStatus];

export const DecisionRuleCode = {
  QueuePressureAdaptive: 1,
  EmergencyCorridorPreemption: 2,
  MinimumGreenExtension: 3,
  PedestrianClearance: 4,
  FixedTimeFallback: 5,
} as const;

export type DecisionRuleCode =
  (typeof DecisionRuleCode)[keyof typeof DecisionRuleCode];

export interface NetworkConfig {
  admin: string;
  operatorAuthority: string;
  stakeMint: string;
  protocolReserve: string;
  totalRegisteredNodes: bigint;
  totalCommitments: bigint;
  createdAt: number;
  version: number;
  bump: number;
}

export interface NodeAccount {
  authority: string;
  nodePubkey: string;
  hardwareIdHash: Uint8Array;
  jurisdictionId: Uint8Array;
  intersectionId: Uint8Array;
  latitudeScaled: bigint;
  longitudeScaled: bigint;
  firmwareVersion: number;
  status: NodeStatus;
  totalEpochsRecorded: bigint;
  lastEpochTimestamp: number;
  registeredAt: number;
  stakeAmount: bigint;
  stakeMint: string;
  uptimeCredits: bigint;
  slashCount: number;
  bump: number;
  vaultBump: number;
}

export interface CorridorStateCommitment {
  nodeAccount: string;
  epochIndex: bigint;
  timestamp: number;
  slot: bigint;
  stateRoot: Uint8Array;
  actionDigest: Uint8Array;
  telemetryDigest: Uint8Array;
  corridorRoot: Uint8Array;
  decisionRuleCode: number;
  isVerified: boolean;
  verifiedBy: string;
  verifiedAt: number;
  challengeCount: number;
  challengedRoot: Uint8Array;
  bump: number;
}

export interface ChallengeCommitmentArgs {
  conflictingStateRoot: Uint8Array;
}

export interface RegisterNodeAccounts {
  config: string;
  nodeAccount: string;
  vault: string;
  stakeMint: string;
  authorityStakeAccount: string;
  nodeSigner: string;
  authority: string;
  tokenProgram: string;
  systemProgram: string;
}

export interface ChallengeCommitmentAccounts {
  config: string;
  commitment: string;
  nodeAccount: string;
  vault: string;
  challenger: string;
  challengerTokenAccount: string;
  protocolReserve: string;
  stakeMint: string;
  challengerNode: string | null;
  challengerCommitment: string | null;
  tokenProgram: string;
}

export interface VerifyCorridorLeafArgs {
  leafHash: Uint8Array;
  proof: readonly Uint8Array[];
  index: number;
}

export interface NormalizedTrafficStatePayload {
  intersectionId: string;
  timestamp: number;
  approachQueueLengths: Record<string, number>;
  approachDensities: Record<string, number>;
  activePhaseIndex: number;
  totalVehiclesTracked: number;
  confidenceScore: number;
}

export interface CorridorActionPlanPayload {
  intersectionId: string;
  epochIndex: number;
  selectedPhaseIndex: number;
  allocatedGreenSeconds: number;
  ruleCode: DecisionRuleCode;
  transitionReason: string;
}

export interface EpochTelemetryPayload {
  intersectionId: string;
  epochIndex: number;
  meanWaitSeconds: number;
  totalThroughputVehicles: number;
  maxQueueImbalanceRatio: number;
}
