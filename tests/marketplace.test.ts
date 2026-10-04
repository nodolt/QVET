import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { address } from "@solana/kit";

import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
  findRewardClaimPda,
  MarketplaceMockCluster,
} from "../lib/solana/marketplace/index.ts";

const admin = address("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU");
const settlementAuthority = address(
  "8qbHbw2BbbTHBW1sbeqakYXV5qNhXL1uGQVD6VgQ7V6E",
);
const sponsor = address("Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb");
const contributor = address("9xQeWvG816bUx9EPfG9tYdEZsN9NggcGfmwMZCzH8z9v");
const treasury = address("Vote111111111111111111111111111111111111111");
const usdcMint = address("4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU");

describe("QVET Autonomy marketplace", () => {
  it("derives stable config, campaign, vault, and reward claim PDAs", async () => {
    const config = await findMarketplaceConfigPda();
    const campaign = await findCampaignPda({
      sponsor,
      campaignId: "campaign-001",
    });
    const vault = await findCampaignVaultPda({
      campaign: campaign[0],
      mint: usdcMint,
    });
    const claim = await findRewardClaimPda({
      campaign: campaign[0],
      quoteId: "quote-001",
    });

    assert.equal(config[0], (await findMarketplaceConfigPda())[0]);
    assert.equal(
      campaign[0],
      (await findCampaignPda({ sponsor, campaignId: "campaign-001" }))[0],
    );
    assert.notEqual(config[0], campaign[0]);
    assert.notEqual(vault[0], claim[0]);
  });

  it("initializes config and funds campaign escrow in atomic USDC", () => {
    const cluster = initializedCluster();
    cluster.credit(sponsor, BigInt(20_000_000));

    const campaign = cluster.createCampaign({
      sponsor,
      campaignId: "campaign-001",
      budgetAtomic: BigInt(10_000_000),
      maxBountyAtomic: BigInt(2_500_000),
      now: 1_000,
      durationSeconds: 3_600,
    });

    assert.equal(cluster.balanceOf(sponsor), BigInt(10_000_000));
    assert.equal(cluster.vaultBalance(campaign.campaignId), BigInt(10_000_000));
    assert.equal(campaign.remainingBudgetAtomic, BigInt(10_000_000));
  });

  it("settles a contributor reward and transfers escrowed USDC", () => {
    const cluster = fundedCluster();
    const claim = cluster.settleReward({
      settlementAuthority,
      campaignId: "campaign-001",
      quoteId: "quote-001",
      contributor,
      amountAtomic: BigInt(2_500_000),
      now: 1_100,
      expiresAt: 1_200,
      signature: new Uint8Array(64).fill(7),
    });

    assert.equal(claim.amountAtomic, BigInt(2_500_000));
    assert.equal(cluster.balanceOf(contributor), BigInt(2_500_000));
    assert.equal(cluster.vaultBalance("campaign-001"), BigInt(7_500_000));
  });

  it("prevents replay of the same quote ID", () => {
    const cluster = fundedCluster();
    const settlement = {
      settlementAuthority,
      campaignId: "campaign-001",
      quoteId: "quote-replay",
      contributor,
      amountAtomic: BigInt(1_000_000),
      now: 1_100,
      expiresAt: 1_200,
      signature: new Uint8Array(64).fill(8),
    };

    cluster.settleReward(settlement);
    assert.throws(
      () => cluster.settleReward(settlement),
      /reward claim already exists/,
    );
  });

  it("rejects settlements above the bounty cap or remaining budget", () => {
    const cluster = fundedCluster();
    const common = {
      settlementAuthority,
      campaignId: "campaign-001",
      contributor,
      now: 1_100,
      expiresAt: 1_200,
      signature: new Uint8Array(64).fill(9),
    };

    assert.throws(
      () =>
        cluster.settleReward({
          ...common,
          quoteId: "quote-over-cap",
          amountAtomic: BigInt(2_500_001),
        }),
      /maximum bounty/,
    );

    cluster.settleReward({
      ...common,
      quoteId: "quote-a",
      amountAtomic: BigInt(2_500_000),
    });
    cluster.settleReward({
      ...common,
      quoteId: "quote-b",
      amountAtomic: BigInt(2_500_000),
    });
    cluster.settleReward({
      ...common,
      quoteId: "quote-c",
      amountAtomic: BigInt(2_500_000),
    });
    cluster.settleReward({
      ...common,
      quoteId: "quote-d",
      amountAtomic: BigInt(2_500_000),
    });
    assert.throws(
      () =>
        cluster.settleReward({
          ...common,
          quoteId: "quote-no-budget",
          amountAtomic: BigInt(1),
        }),
      /remaining budget/,
    );
  });

  it("rejects campaign and quote expiration", () => {
    const cluster = fundedCluster();
    const common = {
      settlementAuthority,
      campaignId: "campaign-001",
      contributor,
      amountAtomic: BigInt(1_000_000),
      signature: new Uint8Array(64).fill(10),
    };

    assert.throws(
      () =>
        cluster.settleReward({
          ...common,
          quoteId: "quote-expired",
          now: 1_201,
          expiresAt: 1_200,
        }),
      /quote has expired/,
    );
    assert.throws(
      () =>
        cluster.settleReward({
          ...common,
          quoteId: "campaign-expired",
          now: 4_601,
          expiresAt: 5_000,
        }),
      /campaign has expired/,
    );
  });
});

function initializedCluster(): MarketplaceMockCluster {
  const cluster = new MarketplaceMockCluster(usdcMint);
  cluster.initialize({
    admin,
    settlementAuthority,
    treasury,
    feeBps: 100,
  });
  return cluster;
}

function fundedCluster(): MarketplaceMockCluster {
  const cluster = initializedCluster();
  cluster.credit(sponsor, BigInt(10_000_000));
  cluster.createCampaign({
    sponsor,
    campaignId: "campaign-001",
    budgetAtomic: BigInt(10_000_000),
    maxBountyAtomic: BigInt(2_500_000),
    now: 1_000,
    durationSeconds: 3_600,
  });
  return cluster;
}
