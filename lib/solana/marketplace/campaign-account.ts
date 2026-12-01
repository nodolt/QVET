import { createHash } from "node:crypto";
import { getAddressDecoder } from "@solana/kit";

const DISCRIMINATOR = createHash("sha256")
  .update("account:Campaign")
  .digest()
  .subarray(0, 8);
const STRING_START = 142;
const decoder = getAddressDecoder();

export function decodeCampaign(data: Uint8Array) {
  if (
    data.length < STRING_START ||
    !DISCRIMINATOR.every((byte, index) => data[index] === byte)
  ) {
    throw new Error("Invalid marketplace campaign discriminator or header");
  }
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const stringLength = view.getUint32(138, true);
  if (
    stringLength < 1 ||
    stringLength > 32 ||
    STRING_START + stringLength > data.length
  ) {
    throw new Error("Invalid marketplace campaign identifier length");
  }
  const status = data[136];
  if (status !== 0 && status !== 1 && status !== 2)
    throw new Error("Invalid marketplace campaign status");
  const budgetAtomic = view.getBigUint64(104, true);
  const remainingBudgetAtomic = view.getBigUint64(112, true);
  const maxBountyAtomic = view.getBigUint64(120, true);
  if (remainingBudgetAtomic > budgetAtomic || maxBountyAtomic > budgetAtomic) {
    throw new Error("Invalid marketplace campaign balance");
  }
  return {
    sponsor: decoder.decode(data.subarray(8, 40)),
    mint: decoder.decode(data.subarray(40, 72)),
    vault: decoder.decode(data.subarray(72, 104)),
    budgetAtomic,
    remainingBudgetAtomic,
    maxBountyAtomic,
    expiresAtUnixSeconds: view.getBigInt64(128, true),
    status:
      status === 0 ? "active" : status === 2 ? "device-required" : "reclaimed",
    bump: data[137],
    campaignId: new TextDecoder("utf-8", { fatal: true }).decode(
      data.subarray(STRING_START, STRING_START + stringLength),
    ),
  };
}
