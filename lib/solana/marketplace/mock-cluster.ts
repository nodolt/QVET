import type { Address } from "@solana/kit";

import { QVET_MARKETPLACE_PROGRAM_ADDRESS } from "./constants.ts";

export interface MarketplaceConfigState {
  readonly admin: Address;
  readonly settlementAuthority: Address;
  readonly allowedMint: Address;
  readonly treasury: Address;
  readonly feeBps: number;
  readonly isPaused: boolean;
}

export interface CampaignState {
  readonly sponsor: Address;
  readonly campaignId: string;
  readonly mint: Address;
  readonly budgetAtomic: bigint;
  remainingBudgetAtomic: bigint;
  readonly maxBountyAtomic: bigint;
  readonly expiresAt: number;
  status: "ACTIVE" | "RECLAIMED";
}

export interface RewardClaimState {
  readonly quoteId: string;
  readonly contributor: Address;
  readonly amountAtomic: bigint;
  readonly contributorAmountAtomic: bigint;
  readonly feeAtomic: bigint;
  readonly settledAt: number;
}

const BASIS_POINT_SCALE = BigInt(10_000);

interface InitializeInput {
  readonly admin: Address;
  readonly settlementAuthority: Address;
  readonly treasury: Address;
  readonly feeBps: number;
}

interface CreateCampaignInput {
  readonly sponsor: Address;
  readonly campaignId: string;
  readonly budgetAtomic: bigint;
  readonly maxBountyAtomic: bigint;
  readonly now: number;
  readonly durationSeconds: number;
}

interface SettleRewardInput {
  readonly settlementAuthority: Address;
  readonly campaignId: string;
  readonly quoteId: string;
  readonly contributor: Address;
  readonly amountAtomic: bigint;
  readonly now: number;
  readonly expiresAt: number;
  readonly signature: Uint8Array;
}

export class MarketplaceMockCluster {
  readonly programAddress = QVET_MARKETPLACE_PROGRAM_ADDRESS;
  readonly #allowedMint: Address;
  readonly #balances = new Map<string, bigint>();
  readonly #campaigns = new Map<string, CampaignState>();
  readonly #claims = new Map<string, RewardClaimState>();
  #config: MarketplaceConfigState | undefined;

  constructor(allowedMint: Address) {
    this.#allowedMint = allowedMint;
  }

  initialize(input: InitializeInput): MarketplaceConfigState {
    if (this.#config !== undefined) {
      throw new Error("marketplace config already exists");
    }
    if (
      !Number.isInteger(input.feeBps) ||
      input.feeBps < 0 ||
      input.feeBps > 1_000
    ) {
      throw new RangeError("fee basis points exceed the hard cap");
    }
    this.#config = {
      ...input,
      allowedMint: this.#allowedMint,
      isPaused: false,
    };
    return this.#config;
  }

  credit(account: Address, amountAtomic: bigint): void {
    requirePositive(amountAtomic);
    this.#balances.set(account, this.balanceOf(account) + amountAtomic);
  }

  balanceOf(account: Address): bigint {
    return this.#balances.get(account) ?? BigInt(0);
  }

  vaultBalance(campaignId: string): bigint {
    return this.#balances.get(vaultKey(campaignId)) ?? BigInt(0);
  }

  createCampaign(input: CreateCampaignInput): CampaignState {
    this.#requireConfig();
    assertIdentifier(input.campaignId, "campaign ID");
    requirePositive(input.budgetAtomic);
    requirePositive(input.maxBountyAtomic);
    if (input.maxBountyAtomic > input.budgetAtomic) {
      throw new RangeError("maximum bounty exceeds campaign budget");
    }
    if (
      !Number.isSafeInteger(input.durationSeconds) ||
      input.durationSeconds <= 0
    ) {
      throw new RangeError("campaign duration must be positive");
    }
    if (this.#campaigns.has(input.campaignId)) {
      throw new Error("campaign already exists");
    }
    this.#transfer(
      input.sponsor,
      vaultKey(input.campaignId),
      input.budgetAtomic,
    );
    const campaign: CampaignState = {
      sponsor: input.sponsor,
      campaignId: input.campaignId,
      mint: this.#allowedMint,
      budgetAtomic: input.budgetAtomic,
      remainingBudgetAtomic: input.budgetAtomic,
      maxBountyAtomic: input.maxBountyAtomic,
      expiresAt: input.now + input.durationSeconds,
      status: "ACTIVE",
    };
    this.#campaigns.set(input.campaignId, campaign);
    return campaign;
  }

  settleReward(input: SettleRewardInput): RewardClaimState {
    const config = this.#requireConfig();
    if (input.settlementAuthority !== config.settlementAuthority) {
      throw new Error("unauthorized settlement authority");
    }
    if (config.isPaused) {
      throw new Error("marketplace is paused");
    }
    assertIdentifier(input.quoteId, "quote ID");
    requirePositive(input.amountAtomic);
    if (
      input.signature.length !== 64 ||
      !input.signature.some((byte) => byte !== 0)
    ) {
      throw new Error("invalid settlement signature");
    }
    if (input.now > input.expiresAt) {
      throw new Error("reward quote has expired");
    }
    const campaign = this.#campaigns.get(input.campaignId);
    if (campaign === undefined) {
      throw new Error("campaign does not exist");
    }
    if (campaign.status !== "ACTIVE") {
      throw new Error("campaign is not active");
    }
    if (input.now > campaign.expiresAt) {
      throw new Error("campaign has expired");
    }
    if (input.amountAtomic > campaign.maxBountyAtomic) {
      throw new RangeError("reward exceeds maximum bounty");
    }
    if (input.amountAtomic > campaign.remainingBudgetAtomic) {
      throw new RangeError("reward exceeds remaining budget");
    }
    const key = claimKey(input.campaignId, input.quoteId);
    if (this.#claims.has(key)) {
      throw new Error("reward claim already exists");
    }

    const feeAtomic =
      (input.amountAtomic * BigInt(config.feeBps)) / BASIS_POINT_SCALE;
    const contributorAmountAtomic = input.amountAtomic - feeAtomic;
    this.#transfer(
      vaultKey(input.campaignId),
      input.contributor,
      contributorAmountAtomic,
    );
    if (feeAtomic > BigInt(0)) {
      this.#transfer(vaultKey(input.campaignId), config.treasury, feeAtomic);
    }
    campaign.remainingBudgetAtomic -= input.amountAtomic;
    const claim: RewardClaimState = {
      quoteId: input.quoteId,
      contributor: input.contributor,
      amountAtomic: input.amountAtomic,
      contributorAmountAtomic,
      feeAtomic,
      settledAt: input.now,
    };
    this.#claims.set(key, claim);
    return claim;
  }

  #requireConfig(): MarketplaceConfigState {
    if (this.#config === undefined) {
      throw new Error("marketplace is not initialized");
    }
    return this.#config;
  }

  #transfer(from: string, to: string, amountAtomic: bigint): void {
    const balance = this.#balances.get(from) ?? BigInt(0);
    if (balance < amountAtomic) {
      throw new RangeError("insufficient token balance");
    }
    this.#balances.set(from, balance - amountAtomic);
    this.#balances.set(
      to,
      (this.#balances.get(to) ?? BigInt(0)) + amountAtomic,
    );
  }
}

function requirePositive(value: bigint): void {
  if (value <= BigInt(0)) {
    throw new RangeError("atomic amount must be positive");
  }
}

function assertIdentifier(value: string, name: string): void {
  const length = new TextEncoder().encode(value).length;
  if (length === 0 || length > 32) {
    throw new RangeError(`${name} must contain between 1 and 32 UTF-8 bytes`);
  }
}

function vaultKey(campaignId: string): string {
  return `vault:${campaignId}`;
}

function claimKey(campaignId: string, quoteId: string): string {
  return `${campaignId}:${quoteId}`;
}
