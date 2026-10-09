export const QVET_PROGRAM_ID = "7tpuVFvxNC5axdj2SQMF1jXoFbJxS2bAXpoMau3h2usF";
export const COMMITMENT_ACCOUNT_DISCRIMINATOR = new Uint8Array([
  11, 61, 216, 52, 98, 164, 157, 225,
]);
export const NODE_ACCOUNT_DISCRIMINATOR = new Uint8Array([
  125, 166, 18, 146, 195, 127, 86, 220,
]);

export interface DecodedCommitmentAccount {
  nodeAccount: string;
  epochIndex: bigint;
  slot: bigint;
  stateRoot: string;
  actionDigest: string;
  telemetryDigest: string;
  corridorRoot: string;
  decisionRuleCode: number;
  isVerified: boolean;
  challengeCount: number;
}

export interface DecodedNodeAccount {
  stakeAmount: bigint;
  uptimeCredits: bigint;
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
  for (let index = digits.length - 1; index >= 0; index -= 1) {
    encoded += alphabet[digits[index]];
  }
  return encoded;
}

function hex(data: Uint8Array): string {
  return Array.from(data, (byte) => byte.toString(16).padStart(2, "0")).join(
    "",
  );
}

export function decodeCommitmentAccount(
  data: Uint8Array,
): DecodedCommitmentAccount {
  if (data.length < 286)
    throw new RangeError("corridor commitment account requires 286 bytes");
  if (
    !data
      .slice(0, 8)
      .every((byte, index) => byte === COMMITMENT_ACCOUNT_DISCRIMINATOR[index])
  ) {
    throw new TypeError("account is not a QVET corridor commitment");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  return {
    nodeAccount: base58Encode(data.slice(8, 40)),
    epochIndex: view.getBigUint64(40, true),
    slot: view.getBigUint64(56, true),
    stateRoot: hex(data.slice(64, 96)),
    actionDigest: hex(data.slice(96, 128)),
    telemetryDigest: hex(data.slice(128, 160)),
    corridorRoot: hex(data.slice(160, 192)),
    decisionRuleCode: view.getUint16(192, true),
    isVerified: data[194] !== 0,
    challengeCount: view.getUint16(235, true),
  };
}

export function decodeNodeAccount(data: Uint8Array): DecodedNodeAccount {
  if (data.length < 283)
    throw new RangeError("node account requires 283 bytes");
  if (
    !data
      .slice(0, 8)
      .every((byte, index) => byte === NODE_ACCOUNT_DISCRIMINATOR[index])
  ) {
    throw new TypeError("account is not a QVET node account");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  return {
    stakeAmount: view.getBigUint64(197, true),
    uptimeCredits: view.getBigUint64(237, true),
  };
}
