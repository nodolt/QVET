import { createHash } from "node:crypto";

import {
  NodeStatus,
  type CorridorStateCommitment,
  type NodeAccount,
} from "./types.ts";

const NODE_ACCOUNT_SIZE = 250;
const COMMITMENT_ACCOUNT_SIZE = 254;

function assertBytes(value: Uint8Array, size: number, field: string): void {
  if (value.length !== size)
    throw new RangeError(`${field} must contain exactly ${size} bytes`);
}

function base58Encode(data: Uint8Array): string {
  const alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  const digits = [0];
  for (const byte of data) {
    let carry = byte;
    for (let index = 0; index < digits.length; index += 1) {
      carry += digits[index] * 256;
      digits[index] = carry % 58;
      carry = Math.floor(carry / 58);
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = Math.floor(carry / 58);
    }
  }
  let encoded = "";
  for (
    let index = 0;
    index < data.length - 1 && data[index] === 0;
    index += 1
  ) {
    encoded += alphabet[0];
  }
  for (let index = digits.length - 1; index >= 0; index -= 1)
    encoded += alphabet[digits[index]];
  return encoded;
}

function readPublicKey(data: Uint8Array, offset: number): string {
  return base58Encode(data.slice(offset, offset + 32));
}

function writeI64(buffer: Uint8Array, offset: number, value: bigint): void {
  new DataView(buffer.buffer, buffer.byteOffset, buffer.byteLength).setBigInt64(
    offset,
    value,
    true,
  );
}

function writeU64(buffer: Uint8Array, offset: number, value: bigint): void {
  if (value < BigInt(0))
    throw new RangeError("unsigned 64-bit values cannot be negative");
  new DataView(
    buffer.buffer,
    buffer.byteOffset,
    buffer.byteLength,
  ).setBigUint64(offset, value, true);
}

export function instructionDiscriminator(
  name: string,
  useGlobalNamespace = true,
): Uint8Array {
  const preimage = useGlobalNamespace ? `global:${name}` : name;
  return new Uint8Array(
    createHash("sha256").update(preimage).digest().subarray(0, 8),
  );
}

export interface RegisterNodeInstructionArgs {
  hardwareIdHash: Uint8Array;
  jurisdictionId: Uint8Array;
  intersectionId: Uint8Array;
  latitudeScaled: bigint;
  longitudeScaled: bigint;
  firmwareVersion: number;
  stakeAmount: bigint;
}

export function encodeRegisterNodeInstructionData(
  args: RegisterNodeInstructionArgs,
): Uint8Array {
  assertBytes(args.hardwareIdHash, 32, "hardwareIdHash");
  assertBytes(args.jurisdictionId, 16, "jurisdictionId");
  assertBytes(args.intersectionId, 32, "intersectionId");
  if (!Number.isInteger(args.firmwareVersion) || args.firmwareVersion < 0) {
    throw new RangeError("firmwareVersion must be an unsigned integer");
  }
  const data = new Uint8Array(8 + 32 + 16 + 32 + 8 + 8 + 4 + 8);
  let offset = 0;
  data.set(instructionDiscriminator("register_node"), offset);
  offset += 8;
  data.set(args.hardwareIdHash, offset);
  offset += 32;
  data.set(args.jurisdictionId, offset);
  offset += 16;
  data.set(args.intersectionId, offset);
  offset += 32;
  writeI64(data, offset, args.latitudeScaled);
  offset += 8;
  writeI64(data, offset, args.longitudeScaled);
  offset += 8;
  new DataView(data.buffer).setUint32(offset, args.firmwareVersion, true);
  offset += 4;
  writeU64(data, offset, args.stakeAmount);
  return data;
}

export function decodeNodeAccount(data: Uint8Array): NodeAccount {
  if (data.length < NODE_ACCOUNT_SIZE)
    throw new RangeError(`NodeAccount requires ${NODE_ACCOUNT_SIZE} bytes`);
  const expected = instructionDiscriminator("account:NodeAccount", false);
  if (!data.slice(0, 8).every((byte, index) => byte === expected[index])) {
    throw new TypeError("NodeAccount discriminator mismatch");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const status = data[172];
  if (!Object.values(NodeStatus).includes(status as NodeStatus))
    throw new RangeError(`unknown node status: ${status}`);
  return {
    authority: readPublicKey(data, 8),
    nodePubkey: readPublicKey(data, 40),
    hardwareIdHash: data.slice(72, 104),
    jurisdictionId: data.slice(104, 120),
    intersectionId: data.slice(120, 152),
    latitudeScaled: view.getBigInt64(152, true),
    longitudeScaled: view.getBigInt64(160, true),
    firmwareVersion: view.getUint32(168, true),
    status: status as NodeStatus,
    totalEpochsRecorded: view.getBigUint64(173, true),
    lastEpochTimestamp: Number(view.getBigInt64(181, true)),
    registeredAt: Number(view.getBigInt64(189, true)),
    stakeAmount: view.getBigUint64(197, true),
    uptimeCredits: view.getBigUint64(205, true),
    slashCount: view.getUint32(213, true),
    bump: data[217],
  };
}

export function decodeCorridorStateCommitmentAccount(
  data: Uint8Array,
): CorridorStateCommitment {
  if (data.length < COMMITMENT_ACCOUNT_SIZE) {
    throw new RangeError(
      `CorridorStateCommitment requires ${COMMITMENT_ACCOUNT_SIZE} bytes`,
    );
  }
  const expected = instructionDiscriminator(
    "account:CorridorStateCommitment",
    false,
  );
  if (!data.slice(0, 8).every((byte, index) => byte === expected[index])) {
    throw new TypeError("CorridorStateCommitment discriminator mismatch");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  return {
    nodeAccount: readPublicKey(data, 8),
    epochIndex: view.getBigUint64(40, true),
    timestamp: Number(view.getBigInt64(48, true)),
    slot: view.getBigUint64(56, true),
    stateRoot: data.slice(64, 96),
    actionDigest: data.slice(96, 128),
    telemetryDigest: data.slice(128, 160),
    decisionRuleCode: view.getUint16(160, true),
    isVerified: data[162] !== 0,
    verifiedBy: readPublicKey(data, 163),
    verifiedAt: Number(view.getBigInt64(195, true)),
    challengeCount: view.getUint16(203, true),
    challengedRoot: data.slice(205, 237),
    bump: data[237],
  };
}
