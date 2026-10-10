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
} from "../solana/marketplace";
import {
  MAPPING_MISSION,
  REWARD_QUOTE,
  SETTLEMENT_RECEIPT,
  type SettlementReceiptV1,
} from "./demo-data";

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
  readonly campaignId?: string;
  readonly budgetAtomic?: bigint;
  readonly maxBountyAtomic?: bigint;
  readonly quoteId?: string;
}

export async function createAutonomyMarketplaceSession(
  options: AutonomyMarketplaceSessionOptions = {},
): Promise<AutonomyMarketplaceSession> {
  const cluster = new MarketplaceMockCluster(MOCK_USDC_MINT);
  const campaignId = options.campaignId ?? MAPPING_MISSION.campaign_id;
  const budgetAtomic =
    options.budgetAtomic ?? BigInt(MAPPING_MISSION.budget_atomic);
  const maxBountyAtomic =
    options.maxBountyAtomic ?? BigInt(MAPPING_MISSION.max_bounty_atomic);
  const quoteId = options.quoteId ?? REWARD_QUOTE.reward_quote_id;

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

export function executeSettlement(
  session: AutonomyMarketplaceSession,
  quoteId: string = REWARD_QUOTE.reward_quote_id,
  amountAtomic: bigint = BigInt(REWARD_QUOTE.amount_atomic),
): SettlementExecutionResult {
  const now = MARKETPLACE_DEMO_NOW_SECONDS + 15;
  const dummySignature = new Uint8Array(64);
  dummySignature[0] = 42;
  dummySignature[63] = 99;

  try {
    const claim = session.cluster.settleReward({
      settlementAuthority: SETTLEMENT_AUTHORITY,
      campaignId: session.campaign.campaignId,
      quoteId,
      contributor: CONTRIBUTOR_ADDRESS,
      amountAtomic,
      now,
      expiresAt: now + 3600,
      signature: dummySignature,
    });

    const amountAsNumber = Number(amountAtomic);
    if (!Number.isSafeInteger(amountAsNumber)) {
      throw new RangeError(
        "settlement amount exceeds the JSON safe-integer range",
      );
    }
    const receipt: SettlementReceiptV1 = {
      schema: "qvet.settlement_receipt/1",
      schema_version: 1,
      settlement_id: SETTLEMENT_RECEIPT.settlement_id,
      contribution_id: REWARD_QUOTE.contribution_id,
      mission_id: MAPPING_MISSION.mission_id,
      campaign_id: session.campaign.campaignId,
      recipient: CONTRIBUTOR_ADDRESS,
      mint: MOCK_USDC_MINT,
      amount_atomic: amountAsNumber,
      network: "mock://localnet",
      transaction_signature: SETTLEMENT_RECEIPT.transaction_signature,
      confirmation_status: "CONFIRMED",
      submitted_at_ns: SETTLEMENT_RECEIPT.submitted_at_ns,
      confirmed_at_ns: SETTLEMENT_RECEIPT.confirmed_at_ns,
      idempotency_key: quoteId,
      slot: SETTLEMENT_RECEIPT.slot,
    };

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
