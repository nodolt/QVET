import { createHash } from "node:crypto";

export const NETWORK_CONFIG_SEED = Buffer.from("network_config");
export const NODE_SEED = Buffer.from("node");
export const STATE_COMMITMENT_SEED = Buffer.from("state_commitment");
export const VAULT_SEED = Buffer.from("vault");
export const QVET_PROGRAM_ID = "7tpuVFvxNC5axdj2SQMF1jXoFbJxS2bAXpoMau3h2usF";

export interface PdaResult {
  pdaSeedDigest: string;
  seedsHex: string[];
}

export function encodeU64Le(value: bigint | number): Buffer {
  const buf = Buffer.alloc(8);
  buf.writeBigUInt64LE(BigInt(value));
  return buf;
}

export function deriveNetworkConfigSeedDigest(): string {
  const hash = createHash("sha256");
  hash.update(NETWORK_CONFIG_SEED);
  hash.update(Buffer.from(QVET_PROGRAM_ID));
  return hash.digest("hex");
}

export function deriveNodeSeedDigest(nodePubkey: string): string {
  const hash = createHash("sha256");
  hash.update(NODE_SEED);
  hash.update(Buffer.from(nodePubkey));
  hash.update(Buffer.from(QVET_PROGRAM_ID));
  return hash.digest("hex");
}

export function deriveStateCommitmentSeedDigest(
  nodePubkey: string,
  epochIndex: bigint | number,
): string {
  const hash = createHash("sha256");
  hash.update(STATE_COMMITMENT_SEED);
  hash.update(Buffer.from(nodePubkey));
  hash.update(encodeU64Le(epochIndex));
  hash.update(Buffer.from(QVET_PROGRAM_ID));
  return hash.digest("hex");
}

export function deriveVaultSeedDigest(nodePda: string): string {
  const hash = createHash("sha256");
  hash.update(VAULT_SEED);
  hash.update(Buffer.from(nodePda));
  hash.update(Buffer.from(QVET_PROGRAM_ID));
  return hash.digest("hex");
}
