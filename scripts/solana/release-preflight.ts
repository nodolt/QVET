import {
  getAddressDecoder,
  getAddressEncoder,
  type Address,
} from "@solana/kit";
import { TOKEN_PROGRAM_ADDRESS } from "../../lib/solana/marketplace/constants.ts";

export const UPGRADEABLE_LOADER = "BPFLoaderUpgradeab1e11111111111111111111111";

type AccountBytes = Readonly<{
  owner: string;
  executable: boolean;
  bytes: Uint8Array;
}>;

type AbsentOrUnexpected = { status: "not_found" | "unexpected_account" };

export function inspectUpgradeableProgram(
  program: AccountBytes | null,
  programData: AccountBytes | null,
  expectedProgramData: Address,
  finalizedSlot: bigint,
):
  | AbsentOrUnexpected
  | {
      status: "executable";
      program_data: Address;
      deployed_slot: bigint;
      upgrade_authority: Address | null;
    } {
  if (!program && !programData) return { status: "not_found" };
  if (
    !program ||
    !programData ||
    !program.executable ||
    program.owner !== UPGRADEABLE_LOADER ||
    programData.executable ||
    programData.owner !== UPGRADEABLE_LOADER ||
    program.bytes.length !== 36 ||
    programData.bytes.length < 45
  )
    return { status: "unexpected_account" };

  const header = new DataView(
    program.bytes.buffer,
    program.bytes.byteOffset,
    36,
  );
  const metadata = new DataView(
    programData.bytes.buffer,
    programData.bytes.byteOffset,
    45,
  );
  const authorityTag = metadata.getUint8(12);
  const deployedSlot = metadata.getBigUint64(4, true);
  if (
    header.getUint32(0, true) !== 2 ||
    metadata.getUint32(0, true) !== 3 ||
    !getAddressEncoder()
      .encode(expectedProgramData)
      .every((byte, index) => byte === program.bytes[index + 4]) ||
    (authorityTag !== 0 && authorityTag !== 1) ||
    deployedSlot > finalizedSlot
  )
    return { status: "unexpected_account" };

  return {
    status: "executable",
    program_data: expectedProgramData,
    deployed_slot: deployedSlot,
    upgrade_authority:
      authorityTag === 1
        ? getAddressDecoder().decode(programData.bytes.subarray(13, 45))
        : null,
  };
}

export function inspectMint(
  account: AccountBytes | null,
): AbsentOrUnexpected | { status: "initialized"; decimals: 6 } {
  if (!account) return { status: "not_found" };
  if (
    account.executable ||
    account.owner !== TOKEN_PROGRAM_ADDRESS ||
    account.bytes.length !== 82
  ) {
    return { status: "unexpected_account" };
  }
  const mint = new DataView(account.bytes.buffer, account.bytes.byteOffset, 82);
  const initialized = mint.getUint8(45);
  const mintAuthority = mint.getUint32(0, true);
  const freezeAuthority = mint.getUint32(46, true);
  if (
    mint.getUint8(44) !== 6 ||
    initialized !== 1 ||
    mintAuthority > 1 ||
    freezeAuthority > 1
  ) {
    return { status: "unexpected_account" };
  }
  return { status: "initialized", decimals: 6 };
}
