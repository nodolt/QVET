import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { describe, it } from "node:test";

import { address, generateKeyPairSigner, getAddressEncoder } from "@solana/kit";
import { decodeCampaign } from "../lib/solana/marketplace/campaign-account.ts";
import {
  runSettlementAttempt,
  type SettlementJournal,
} from "../lib/solana/marketplace/submission.ts";

import {
  AUTONOMY_CHUNK_IDS,
  AUTONOMY_SESSION_ID,
  BEHAVIOR_EVENTS,
  MAPPING_MISSION,
  REWARD_QUOTE,
  SETTLEMENT_RECEIPT,
  WORLD_TILE,
} from "../lib/autonomy/demo-data.ts";
import { formatUsdcAtomic, parseUsdcAtomic } from "../lib/autonomy/format.ts";
import {
  createAutonomyMarketplaceSession,
  executeSettlement,
} from "../lib/autonomy/settlement.ts";
import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
  findRewardClaimPda,
  MarketplaceMockCluster,
  prepareMarketplaceSettlement,
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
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
  it("recovers a lost response using the persisted signature without signing again", async () => {
    let saved: string | null = null;
    const journal = (): SettlementJournal => ({
      read: () => saved,
      write: (value) => {
        saved = value;
      },
    });
    const sig = "1".repeat(64);
    let submissions = 0;
    const submit = async (remember: (signature: string | null) => void) => {
      submissions++;
      remember(sig);
      throw new Error("transport closed");
    };
    const pending = await runSettlementAttempt(journal(), submit, async () => ({
      state: "confirmed",
      slot: BigInt(8),
    }));
    assert.equal(pending.state, "confirmed");
    const recovered = await runSettlementAttempt(
      journal(),
      submit,
      async (signature) => {
        assert.equal(signature, sig);
        return { state: "finalized", slot: BigInt(9) };
      },
    );
    assert.equal(recovered.state, "finalized");
    assert.equal(submissions, 1);
  });

  it("does not submit a new attempt when a wallet withheld its signature", async () => {
    let saved: string | null = null;
    const journal: SettlementJournal = {
      read: () => saved,
      write: (value) => {
        saved = value;
      },
    };
    const unknown = await runSettlementAttempt(
      journal,
      async (remember) => {
        remember(null);
        throw new Error("wallet did not return a signature");
      },
      async () => assert.fail("no signature to query"),
    );
    assert.equal(unknown.state, "unknown");
    const resumed = await runSettlementAttempt(
      journal,
      async () => assert.fail("never re-send"),
      async () => assert.fail("no signature to query"),
    );
    assert.equal(resumed.state, "unknown");
  });
  it("decodes the Anchor campaign layout before the trailing string", () => {
    const bytes = Buffer.alloc(174);
    createHash("sha256")
      .update("account:Campaign")
      .digest()
      .copy(bytes, 0, 0, 8);
    const accounts = getAddressEncoder();
    bytes.set(accounts.encode(sponsor), 8);
    bytes.set(accounts.encode(usdcMint), 40);
    bytes.set(accounts.encode(treasury), 72);
    bytes.writeBigUInt64LE(BigInt(50_000_000), 104);
    bytes.writeBigUInt64LE(BigInt(47_500_000), 112);
    bytes.writeBigUInt64LE(BigInt(2_500_000), 120);
    bytes.writeBigInt64LE(BigInt(1_800_000_010), 128);
    bytes[137] = 254;
    bytes.writeUInt32LE(10, 138);
    bytes.write("campaign-a", 142, "utf8");
    assert.deepEqual(decodeCampaign(bytes), {
      sponsor,
      mint: usdcMint,
      vault: treasury,
      campaignId: "campaign-a",
      budgetAtomic: BigInt(50_000_000),
      remainingBudgetAtomic: BigInt(47_500_000),
      maxBountyAtomic: BigInt(2_500_000),
      expiresAtUnixSeconds: BigInt(1_800_000_010),
      status: "active",
      bump: 254,
    });
    assert.throws(() => decodeCampaign(bytes.subarray(0, 145)), /length/u);
    bytes[136] = 1;
    assert.equal(decodeCampaign(bytes).status, "reclaimed");
    bytes[136] = 2;
    assert.equal(decodeCampaign(bytes).status, "device-required");
    bytes[136] = 3;
    assert.throws(() => decodeCampaign(bytes), /status/u);
  });
  it("uses the dedicated marketplace program identity", () => {
    const cluster = new MarketplaceMockCluster(usdcMint);
    assert.equal(
      QVET_MARKETPLACE_PROGRAM_ADDRESS,
      "E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR",
    );
    assert.equal(cluster.programAddress, QVET_MARKETPLACE_PROGRAM_ADDRESS);
  });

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

  it("settles a contributor reward and allocates the protocol fee", () => {
    const cluster = fundedCluster();
    const claim = cluster.settleReward({
      settlementAuthority,
      campaignId: "campaign-001",
      quoteId: "quote-001",
      contributor,
      amountAtomic: BigInt(2_500_000),
      now: 1_100,
      expiresAt: 1_200,
    });

    assert.equal(claim.amountAtomic, BigInt(2_500_000));
    assert.equal(claim.contributorAmountAtomic, BigInt(2_450_000));
    assert.equal(claim.feeAtomic, BigInt(50_000));
    assert.equal(cluster.balanceOf(contributor), BigInt(2_450_000));
    assert.equal(cluster.balanceOf(treasury), BigInt(50_000));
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

  it("builds a typed devnet settle_reward instruction", async () => {
    const signer = await generateKeyPairSigner(false);
    const prepared = await prepareMarketplaceSettlement({
      signer,
      sponsor,
      campaignId: "campaign-001",
      mint: usdcMint,
      contributor,
      contributorTokenAccount: address(
        "4Nd1m2qR8MTTqRZvMDoLeS5ar5GZ3JpQfW7hVDfx9HrU",
      ),
      treasuryTokenAccount: address(
        "7XSJm4ZtQF2Fv9XoUqV5Yz2rGkC8eA3pNwL6bH1dT9sM",
      ),
      quoteId: "quote-001",
      amountAtomic: BigInt(2_500_000),
      expiresAtUnixSeconds: BigInt(1_900_000_000),
    });

    assert.equal(
      prepared.instruction.programAddress,
      QVET_MARKETPLACE_PROGRAM_ADDRESS,
    );
    assert.equal(prepared.instruction.accounts?.length, 11);
    assert.equal(prepared.instruction.data?.length, 37);
    assert.ok(prepared.summary.includes("Cluster: Solana devnet"));
  });

  it("binds a local settlement receipt to its mission lineage", async () => {
    const session = await createAutonomyMarketplaceSession({
      campaignId: MAPPING_MISSION.campaign_id,
      budgetAtomic: BigInt(MAPPING_MISSION.budget_atomic),
      maxBountyAtomic: BigInt(MAPPING_MISSION.max_bounty_atomic),
      quoteId: REWARD_QUOTE.reward_quote_id,
    });
    const result = await executeSettlement(session, {
      quoteId: REWARD_QUOTE.reward_quote_id,
      contributionId: REWARD_QUOTE.contribution_id,
      missionId: REWARD_QUOTE.mission_id,
      amountAtomic: BigInt(REWARD_QUOTE.amount_atomic),
      createdAtNs: REWARD_QUOTE.created_at_ns,
      expiresAtNs: REWARD_QUOTE.expires_at_ns,
    });

    assert.equal(result.success, true);
    assert.equal(result.receipt?.campaign_id, MAPPING_MISSION.campaign_id);
    assert.equal(result.receipt?.mission_id, REWARD_QUOTE.mission_id);
    assert.equal(result.receipt?.contribution_id, REWARD_QUOTE.contribution_id);
    assert.equal(result.receipt?.idempotency_key, REWARD_QUOTE.reward_quote_id);
    assert.equal(result.receipt?.network, "mock://localnet");
    assert.ok((result.receipt?.transaction_signature ?? "").length >= 80);
  });
});

describe("QVET Autonomy web contract fixtures", () => {
  it("keeps the WorldTile fixture aligned with WorldTileV1", () => {
    assert.equal(WORLD_TILE.schema, "qvet.world_tile/1");
    assert.equal(WORLD_TILE.schema_version, 1);
    assert.equal(WORLD_TILE.coordinate_frame, "local_enu");
    assert.equal(WORLD_TILE.features.length, 12);
    assert.deepEqual(WORLD_TILE.input_session_ids, [AUTONOMY_SESSION_ID]);
    assert.deepEqual(WORLD_TILE.input_chunk_ids, AUTONOMY_CHUNK_IDS);
    assert.ok(WORLD_TILE.observation_to_ns >= WORLD_TILE.observation_from_ns);
    for (const feature of WORLD_TILE.features) {
      assert.equal(feature.schema, "qvet.world_feature/1");
      assert.equal(feature.coordinate_frame, "local_enu");
      assert.deepEqual(feature.source_session_ids, [AUTONOMY_SESSION_ID]);
      assert.deepEqual(feature.source_chunk_ids, AUTONOMY_CHUNK_IDS);
    }
  });

  it("preserves BehaviorEventV1 timestamps and privacy-safe lineage", () => {
    assert.equal(BEHAVIOR_EVENTS.length, 3);
    for (const event of BEHAVIOR_EVENTS) {
      assert.equal(event.schema, "qvet.behavior_event/1");
      assert.equal(event.algorithm_version, "behavior-rules/1.0.0");
      assert.equal(event.session_id, AUTONOMY_SESSION_ID);
      assert.deepEqual(event.chunk_ids, AUTONOMY_CHUNK_IDS);
      assert.ok(event.end_time_ns >= event.start_time_ns);
      assert.equal(event.position_enu_m.length, 3);
      assert.equal("driver_id" in event, false);
      assert.equal("vehicle_vin" in event, false);
    }
  });

  it("keeps mission, quote, and receipt money in integer atomic USDC", () => {
    const atomicAmounts = [
      MAPPING_MISSION.budget_atomic,
      MAPPING_MISSION.max_bounty_atomic,
      REWARD_QUOTE.amount_atomic,
      SETTLEMENT_RECEIPT.amount_atomic,
    ];
    atomicAmounts.forEach((amount) => {
      assert.equal(Number.isSafeInteger(amount), true);
      assert.ok(amount >= 0);
    });
    assert.equal(MAPPING_MISSION.currency, "USDC");
    assert.equal(REWARD_QUOTE.currency, "USDC");
    assert.equal(SETTLEMENT_RECEIPT.campaign_id, MAPPING_MISSION.campaign_id);
    assert.equal(
      SETTLEMENT_RECEIPT.idempotency_key,
      REWARD_QUOTE.reward_quote_id,
    );
    assert.equal(formatUsdcAtomic(REWARD_QUOTE.amount_atomic), "2.50");
  });

  it("parses editable escrow budgets without floating-point currency math", () => {
    assert.equal(parseUsdcAtomic("50"), 50_000_000);
    assert.equal(parseUsdcAtomic("2500.125001"), 2_500_125_001);
    assert.equal(parseUsdcAtomic("0.000001"), 1);
    assert.equal(parseUsdcAtomic("12.0000001"), null);
    assert.equal(parseUsdcAtomic("1e3"), null);
    assert.equal(parseUsdcAtomic("-1"), null);
  });
});

function initializedCluster(): MarketplaceMockCluster {
  const cluster = new MarketplaceMockCluster(usdcMint);
  cluster.initialize({
    admin,
    settlementAuthority,
    treasury,
    feeBps: 200,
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
