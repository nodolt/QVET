import { address } from "@solana/kit";

import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
  findRewardClaimPda,
  MarketplaceMockCluster,
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
  type CampaignState,
  type MarketplaceConfigState,
} from "../solana/marketplace/index.ts";
import { canonicalJson } from "../solana/canonical.ts";
import { type SettlementReceiptV1 } from "./demo-data.ts";

export const MOCK_USDC_MINT = address(
  "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
);
export const ADMIN_ADDRESS = address(
  "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
);
export const SETTLEMENT_AUTHORITY = address(
  "8qbHbw2BbbTHBW1sbeqakYXV5qNhXL1uGQVD6VgQ7V6E",
);
export const TREASURY_ADDRESS = address(
  "Vote111111111111111111111111111111111111111",
);
export const SPONSOR_ADDRESS = address(
  "Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb",
);
export const CONTRIBUTOR_ADDRESS = address(
  "7oC6fUPzwx7ESSwFYFLQLnqWcodRZra1zVkJwqi2sBdw",
);
export const MARKETPLACE_FEE_BPS = 200;
export const MARKETPLACE_DEMO_NOW_SECONDS = 1_800_000_010;

export interface AutonomyMarketplaceSession {
  cluster: MarketplaceMockCluster;
  config: MarketplaceConfigState;
  campaign: CampaignState;
  derivedPdas: {
    programId: string;
    configPda: string;
    campaignPda: string;
    vaultPda: string;
    claimPda: string;
  };
}

export interface AutonomyMarketplaceSessionOptions {
  readonly campaignId: string;
  readonly budgetAtomic: bigint;
  readonly maxBountyAtomic: bigint;
  readonly quoteId: string;
}

export async function createAutonomyMarketplaceSession(
  options: AutonomyMarketplaceSessionOptions,
): Promise<AutonomyMarketplaceSession> {
  const cluster = new MarketplaceMockCluster(MOCK_USDC_MINT);
  const { campaignId, budgetAtomic, maxBountyAtomic, quoteId } = options;

  const config = cluster.initialize({
    admin: ADMIN_ADDRESS,
    settlementAuthority: SETTLEMENT_AUTHORITY,
    treasury: TREASURY_ADDRESS,
    feeBps: MARKETPLACE_FEE_BPS,
  });

  cluster.credit(
    SPONSOR_ADDRESS,
    budgetAtomic > BigInt(100_000_000) ? budgetAtomic : BigInt(100_000_000),
  );

  const campaign = cluster.createCampaign({
    sponsor: SPONSOR_ADDRESS,
    campaignId,
    budgetAtomic,
    maxBountyAtomic,
    now: MARKETPLACE_DEMO_NOW_SECONDS,
    durationSeconds: 86_400 * 30,
  });

  const [configPda] = await findMarketplaceConfigPda();
  const [campaignPda] = await findCampaignPda({
    sponsor: SPONSOR_ADDRESS,
    campaignId,
  });
  const [vaultPda] = await findCampaignVaultPda({
    campaign: campaignPda,
    mint: MOCK_USDC_MINT,
  });
  const [claimPda] = await findRewardClaimPda({
    campaign: campaignPda,
    quoteId,
  });

  return {
    cluster,
    config,
    campaign,
    derivedPdas: {
      programId: QVET_MARKETPLACE_PROGRAM_ADDRESS,
      configPda,
      campaignPda,
      vaultPda,
      claimPda,
    },
  };
}

export interface SettlementExecutionResult {
  success: boolean;
  receipt?: SettlementReceiptV1;
  error?: string;
  contributorPayoutAtomic: bigint;
  protocolFeeAtomic: bigint;
  contributorBalanceAtomic: bigint;
  remainingVaultAtomic: bigint;
  treasuryBalanceAtomic: bigint;
}

export interface SettlementLineage {
  readonly quoteId: string;
  readonly contributionId: string;
  readonly missionId: string;
  readonly amountAtomic: bigint;
  readonly createdAtNs: number;
  readonly expiresAtNs: number;
}

export async function executeSettlement(
  session: AutonomyMarketplaceSession,
  lineage: SettlementLineage,
): Promise<SettlementExecutionResult> {
  const now = MARKETPLACE_DEMO_NOW_SECONDS + 15;

  try {
    const claim = session.cluster.settleReward({
      settlementAuthority: SETTLEMENT_AUTHORITY,
      campaignId: session.campaign.campaignId,
      quoteId: lineage.quoteId,
      contributor: CONTRIBUTOR_ADDRESS,
      amountAtomic: lineage.amountAtomic,
      now,
      expiresAt: Math.floor(lineage.expiresAtNs / 1_000_000_000),
    });

    const amountAsNumber = Number(lineage.amountAtomic);
    if (!Number.isSafeInteger(amountAsNumber)) {
      throw new RangeError(
        "settlement amount exceeds the JSON safe-integer range",
      );
    }
    const receipt = await createDeterministicReceipt({
      campaignId: session.campaign.campaignId,
      lineage,
      amountAsNumber,
    });

    return {
      success: true,
      receipt,
      contributorPayoutAtomic: claim.contributorAmountAtomic,
      protocolFeeAtomic: claim.feeAtomic,
      contributorBalanceAtomic: session.cluster.balanceOf(CONTRIBUTOR_ADDRESS),
      remainingVaultAtomic: session.cluster.vaultBalance(
        session.campaign.campaignId,
      ),
      treasuryBalanceAtomic: session.cluster.balanceOf(TREASURY_ADDRESS),
    };
  } catch (err: unknown) {
    const errorMsg = err instanceof Error ? err.message : String(err);
    return {
      success: false,
      error: errorMsg,
      contributorPayoutAtomic: BigInt(0),
      protocolFeeAtomic: BigInt(0),
      contributorBalanceAtomic: session.cluster.balanceOf(CONTRIBUTOR_ADDRESS),
      remainingVaultAtomic: session.cluster.vaultBalance(
        session.campaign.campaignId,
      ),
      treasuryBalanceAtomic: session.cluster.balanceOf(TREASURY_ADDRESS),
    };
  }
}

async function createDeterministicReceipt({
  campaignId,
  lineage,
  amountAsNumber,
}: {
  campaignId: string;
  lineage: SettlementLineage;
  amountAsNumber: number;
}): Promise<SettlementReceiptV1> {
  const network = "mock://localnet";
  const identity = new TextEncoder().encode(
    `qvet-marketplace:${campaignId}:${lineage.quoteId}:${lineage.amountAtomic.toString()}:${lineage.expiresAtNs}:browser-demo-signer:${network}`,
  );
  const [digest, signatureDigest, settlementDigest] = await Promise.all([
    crypto.subtle.digest("SHA-256", identity),
    crypto.subtle.digest("SHA-512", identity),
    crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(
        `qvet.settlement_receipt/1\u0000${canonicalJson({
          campaign_id: campaignId,
          network,
          reward_quote_id: lineage.quoteId,
        })}`,
      ),
    ),
  ]);
  const digestBytes = new Uint8Array(digest);
  const slot =
    100_000 + (new DataView(digestBytes.buffer).getUint32(0, false) % 900_000);
  return {
    schema: "qvet.settlement_receipt/1",
    schema_version: 1,
    settlement_id: bytesToHex(new Uint8Array(settlementDigest)).slice(0, 32),
    contribution_id: lineage.contributionId,
    mission_id: lineage.missionId,
    campaign_id: campaignId,
    recipient: CONTRIBUTOR_ADDRESS,
    mint: MOCK_USDC_MINT,
    amount_atomic: amountAsNumber,
    network,
    transaction_signature: base58Encode(new Uint8Array(signatureDigest)),
    confirmation_status: "CONFIRMED",
    submitted_at_ns: lineage.createdAtNs,
    confirmed_at_ns: lineage.createdAtNs,
    idempotency_key: lineage.quoteId,
    slot,
  };
}

function bytesToHex(bytes: Uint8Array): string {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join(
    "",
  );
}

function base58Encode(bytes: Uint8Array): string {
  const alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  let leadingZeroes = 0;
  while (leadingZeroes < bytes.length && bytes[leadingZeroes] === 0) {
    leadingZeroes += 1;
  }
  let value = BigInt(0);
  for (const byte of bytes) value = value * BigInt(256) + BigInt(byte);
  let encoded = "";
  while (value > 0) {
    const remainder = Number(value % BigInt(58));
    value /= BigInt(58);
    encoded = alphabet[remainder] + encoded;
  }
  return "1".repeat(leadingZeroes) + encoded;
}
