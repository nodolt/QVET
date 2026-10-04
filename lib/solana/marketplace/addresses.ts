import {
  address,
  getAddressEncoder,
  getProgramDerivedAddress,
  type Address,
  type ProgramDerivedAddress,
} from "@solana/kit";

export const QVET_MARKETPLACE_PROGRAM_ADDRESS = address(
  "Fg6PaFpoGXkYsidMpWxTWqkZB6W2BeZ7FEfcYkgMQHg",
);
export const TOKEN_PROGRAM_ADDRESS = address(
  "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
);
export const ASSOCIATED_TOKEN_PROGRAM_ADDRESS = address(
  "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
);

const textEncoder = new TextEncoder();

export async function findMarketplaceConfigPda(
  programAddress: Address = QVET_MARKETPLACE_PROGRAM_ADDRESS,
): Promise<ProgramDerivedAddress> {
  return getProgramDerivedAddress({
    programAddress,
    seeds: ["marketplace_config"],
  });
}

export async function findCampaignPda(
  seeds: Readonly<{ sponsor: Address; campaignId: string }>,
  programAddress: Address = QVET_MARKETPLACE_PROGRAM_ADDRESS,
): Promise<ProgramDerivedAddress> {
  assertSeedIdentifier(seeds.campaignId, "campaignId");
  return getProgramDerivedAddress({
    programAddress,
    seeds: [
      "campaign",
      getAddressEncoder().encode(seeds.sponsor),
      textEncoder.encode(seeds.campaignId),
    ],
  });
}

export async function findCampaignVaultPda(
  seeds: Readonly<{
    campaign: Address;
    mint: Address;
    tokenProgram?: Address;
  }>,
  programAddress: Address = ASSOCIATED_TOKEN_PROGRAM_ADDRESS,
): Promise<ProgramDerivedAddress> {
  return getProgramDerivedAddress({
    programAddress,
    seeds: [
      getAddressEncoder().encode(seeds.campaign),
      getAddressEncoder().encode(seeds.tokenProgram ?? TOKEN_PROGRAM_ADDRESS),
      getAddressEncoder().encode(seeds.mint),
    ],
  });
}

export async function findRewardClaimPda(
  seeds: Readonly<{ campaign: Address; quoteId: string }>,
  programAddress: Address = QVET_MARKETPLACE_PROGRAM_ADDRESS,
): Promise<ProgramDerivedAddress> {
  assertSeedIdentifier(seeds.quoteId, "quoteId");
  return getProgramDerivedAddress({
    programAddress,
    seeds: [
      "claim",
      getAddressEncoder().encode(seeds.campaign),
      textEncoder.encode(seeds.quoteId),
    ],
  });
}

function assertSeedIdentifier(value: string, name: string): void {
  const length = textEncoder.encode(value).length;
  if (length === 0 || length > 32) {
    throw new RangeError(`${name} must contain between 1 and 32 UTF-8 bytes`);
  }
}
