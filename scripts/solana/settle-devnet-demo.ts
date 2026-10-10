import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  AccountRole,
  address,
  appendTransactionMessageInstructions,
  assertIsSignature,
  createKeyPairSignerFromBytes,
  createSolanaRpc,
  createTransactionMessage,
  getAddressDecoder,
  getBase64EncodedWireTransaction,
  pipe,
  setTransactionMessageFeePayerSigner,
  setTransactionMessageLifetimeUsingBlockhash,
  signTransactionMessageWithSigners,
  type AccountMeta,
  type AccountSignerMeta,
  type Address,
  type Instruction,
  type InstructionWithSigners,
  type KeyPairSigner,
} from "@solana/kit";

import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
} from "../../lib/solana/marketplace/addresses.ts";
import {
  ASSOCIATED_TOKEN_PROGRAM_ADDRESS,
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
  SOLANA_DEVNET_RPC_URL,
  SOLANA_DEVNET_USDC_MINT,
  SYSTEM_PROGRAM_ADDRESS,
  TOKEN_PROGRAM_ADDRESS,
} from "../../lib/solana/marketplace/constants.ts";
import {
  dispatchMarketplaceSettlement,
  prepareMarketplaceSettlement,
} from "../../lib/solana/marketplace/live-client.ts";

const REPOSITORY_ROOT = resolve(import.meta.dirname, "../..");
const MARKETPLACE_IDL_PATH = resolve(
  REPOSITORY_ROOT,
  "solana/target/idl/qvet_marketplace.json",
);
const DEFAULT_KEYPAIR_PATH = resolve(
  REPOSITORY_ROOT,
  "solana/target/deploy/qvet-marketplace-demo-sponsor.json",
);
const FEE_BPS = 200;
const CAMPAIGN_BUDGET_ATOMIC = BigInt(5_000_000);
const GROSS_REWARD_ATOMIC = BigInt(2_500_000);
const TREASURY_FEE_ATOMIC =
  (GROSS_REWARD_ATOMIC * BigInt(FEE_BPS)) / BigInt(10_000);
const CONTRIBUTOR_PAYOUT_ATOMIC = GROSS_REWARD_ATOMIC - TREASURY_FEE_ATOMIC;
const MINIMUM_TRANSACTION_BALANCE_LAMPORTS = BigInt(50_000_000);
const MINIMUM_DEPLOY_BALANCE_LAMPORTS = BigInt(3_000_000_000);

interface EnvironmentConfig {
  readonly rpcUrl: string;
  readonly sponsorKeypairPath: string;
  readonly contributor: Address;
  readonly treasuryOwner: Address;
  readonly mint: Address;
  readonly campaignId: string;
  readonly quoteId: string;
}

interface MarketplaceIdl {
  readonly address: string;
  readonly discriminators: ReadonlyMap<string, Uint8Array>;
}

interface MarketplaceConfigState {
  readonly settlementAuthority: Address;
  readonly allowedMint: Address;
  readonly treasury: Address;
  readonly feeBps: number;
  readonly isPaused: boolean;
}

interface CampaignState {
  readonly sponsor: Address;
  readonly mint: Address;
  readonly remainingBudgetAtomic: bigint;
  readonly maxBountyAtomic: bigint;
  readonly expiresAtUnixSeconds: bigint;
}

type MarketplaceInstruction = Instruction & InstructionWithSigners;

loadLocalEnvironment(resolve(REPOSITORY_ROOT, ".env.local"));

async function main(): Promise<void> {
  if (process.argv.includes("--help") || process.argv.includes("-h")) {
    console.log(
      "Usage: node scripts/solana/settle-devnet-demo.ts [--broadcast]\n\n" +
        "Without --broadcast, validates the Devnet sponsor, balances, IDL, and PDAs.\n" +
        "With --broadcast, deploys when needed, initializes, funds 5.00 USDC, and settles 2.50 USDC.",
    );
    return;
  }
  const broadcast = process.argv.includes("--broadcast");
  const config = loadConfig();
  const idl = loadMarketplaceIdl(MARKETPLACE_IDL_PATH);
  const signer = await loadSigner(config.sponsorKeypairPath);
  if (
    signer.address === config.contributor ||
    signer.address === config.treasuryOwner
  ) {
    throw new Error(
      "Sponsor, contributor, and treasury owners must be distinct addresses",
    );
  }
  const rpc = createSolanaRpc(config.rpcUrl);
  const [marketplaceConfig] = await findMarketplaceConfigPda();
  const [campaign] = await findCampaignPda({
    sponsor: signer.address,
    campaignId: config.campaignId,
  });
  const [campaignVault] = await findCampaignVaultPda({
    campaign,
    mint: config.mint,
  });
  const [sponsorTokenAccount] = await findCampaignVaultPda({
    campaign: signer.address,
    mint: config.mint,
  });
  const [contributorTokenAccount] = await findCampaignVaultPda({
    campaign: config.contributor,
    mint: config.mint,
  });
  const [treasuryTokenAccount] = await findCampaignVaultPda({
    campaign: config.treasuryOwner,
    mint: config.mint,
  });

  const programInfo = await rpc
    .getAccountInfo(QVET_MARKETPLACE_PROGRAM_ADDRESS, {
      commitment: "confirmed",
      encoding: "base64",
    })
    .send();
  const programDeployed = programInfo.value?.executable === true;
  const sponsorBalance = await rpc
    .getBalance(signer.address, { commitment: "confirmed" })
    .send();
  const contributorBalance = await rpc
    .getBalance(config.contributor, { commitment: "confirmed" })
    .send();
  const requiredLamports = programDeployed
    ? MINIMUM_TRANSACTION_BALANCE_LAMPORTS
    : MINIMUM_DEPLOY_BALANCE_LAMPORTS;
  if (sponsorBalance.value < requiredLamports) {
    throw new Error(
      `Sponsor requires at least ${requiredLamports.toString()} lamports for this run`,
    );
  }
  const sponsorTokenBalance = await requireTokenBalance(
    rpc,
    sponsorTokenAccount,
    CAMPAIGN_BUDGET_ATOMIC,
  );

  const preflight = {
    mode: broadcast ? "broadcast" : "preflight",
    rpc_url: config.rpcUrl,
    program_address: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    program_deployed: programDeployed,
    sponsor: signer.address,
    sponsor_balance_lamports: sponsorBalance.value.toString(),
    sponsor_usdc_atomic: sponsorTokenBalance.toString(),
    contributor: config.contributor,
    contributor_balance_lamports: contributorBalance.value.toString(),
    treasury_owner: config.treasuryOwner,
    campaign_id: config.campaignId,
    quote_id: config.quoteId,
    campaign,
    campaign_vault: campaignVault,
    budget_atomic: CAMPAIGN_BUDGET_ATOMIC.toString(),
    reward_atomic: GROSS_REWARD_ATOMIC.toString(),
  };
  if (!broadcast) {
    console.log(
      JSON.stringify({ ...preflight, ready_to_broadcast: true }, undefined, 2),
    );
    return;
  }

  if (!programDeployed) deployMarketplaceProgram(config.sponsorKeypairPath);
  await ensureAssociatedTokenAccounts({
    rpc,
    signer,
    mint: config.mint,
    accounts: [
      [config.contributor, contributorTokenAccount],
      [config.treasuryOwner, treasuryTokenAccount],
    ],
  });

  const marketplaceAccount = await rpc
    .getAccountInfo(marketplaceConfig, {
      commitment: "confirmed",
      encoding: "base64",
    })
    .send();
  if (marketplaceAccount.value === null) {
    await sendInstructions(rpc, signer, [
      initializeMarketplaceInstruction({
        discriminator: requireDiscriminator(idl, "initialize_marketplace"),
        signer,
        marketplaceConfig,
        mint: config.mint,
        treasuryTokenAccount,
      }),
    ]);
  } else {
    const state = decodeMarketplaceConfig(marketplaceAccount.value.data[0]);
    if (
      state.settlementAuthority !== signer.address ||
      state.allowedMint !== config.mint ||
      state.treasury !== treasuryTokenAccount ||
      state.feeBps !== FEE_BPS ||
      state.isPaused
    ) {
      throw new Error(
        "Existing marketplace configuration does not match the demo",
      );
    }
  }

  const campaignAccount = await rpc
    .getAccountInfo(campaign, { commitment: "confirmed", encoding: "base64" })
    .send();
  if (campaignAccount.value === null) {
    await sendInstructions(rpc, signer, [
      createCampaignInstruction({
        discriminator: requireDiscriminator(idl, "create_campaign"),
        signer,
        marketplaceConfig,
        campaign,
        campaignVault,
        mint: config.mint,
        sponsorTokenAccount,
        campaignId: config.campaignId,
      }),
    ]);
  } else {
    const state = decodeCampaign(campaignAccount.value.data[0]);
    if (
      state.sponsor !== signer.address ||
      state.mint !== config.mint ||
      state.remainingBudgetAtomic < GROSS_REWARD_ATOMIC ||
      state.maxBountyAtomic < GROSS_REWARD_ATOMIC ||
      state.expiresAtUnixSeconds <= BigInt(Math.floor(Date.now() / 1_000))
    ) {
      throw new Error(
        "Existing campaign cannot settle the requested demo reward",
      );
    }
  }

  const expiresAtUnixSeconds = BigInt(Math.floor(Date.now() / 1_000) + 900);
  const prepared = await prepareMarketplaceSettlement({
    signer,
    sponsor: signer.address,
    campaignId: config.campaignId,
    mint: config.mint,
    contributor: config.contributor,
    contributorTokenAccount,
    treasuryTokenAccount,
    quoteId: config.quoteId,
    amountAtomic: GROSS_REWARD_ATOMIC,
    expiresAtUnixSeconds,
  });
  const settlement = await dispatchMarketplaceSettlement(
    prepared,
    config.rpcUrl,
  );
  console.log(
    JSON.stringify(
      {
        transaction_signature: settlement.signature,
        explorer_url: `https://explorer.solana.com/tx/${settlement.signature}?cluster=devnet`,
        slot: settlement.slot.toString(),
        campaign: campaign,
        contributor_payout_atomic: Number(CONTRIBUTOR_PAYOUT_ATOMIC),
        treasury_fee_atomic: Number(TREASURY_FEE_ATOMIC),
        gross_reward_atomic: Number(GROSS_REWARD_ATOMIC),
      },
      undefined,
      2,
    ),
  );
}

function loadConfig(): EnvironmentConfig {
  const contributor = requiredAddress("QVET_DEMO_CONTRIBUTOR_ADDRESS");
  const treasuryOwner = requiredAddress("QVET_DEMO_TREASURY_ADDRESS");
  if (contributor === treasuryOwner) {
    throw new Error("Contributor and treasury addresses must be distinct");
  }
  return {
    rpcUrl: process.env.QVET_SOLANA_RPC_URL ?? SOLANA_DEVNET_RPC_URL,
    sponsorKeypairPath:
      process.env.QVET_DEMO_SPONSOR_KEYPAIR_PATH ?? DEFAULT_KEYPAIR_PATH,
    contributor,
    treasuryOwner,
    mint: address(process.env.QVET_DEMO_USDC_MINT ?? SOLANA_DEVNET_USDC_MINT),
    campaignId: seedIdentifier(
      process.env.QVET_DEMO_CAMPAIGN_ID ?? "qvet-demo-campaign-v1",
      "QVET_DEMO_CAMPAIGN_ID",
    ),
    quoteId: seedIdentifier(
      process.env.QVET_DEMO_QUOTE_ID ?? "qvet-demo-reward-v1",
      "QVET_DEMO_QUOTE_ID",
    ),
  };
}

function requiredAddress(name: string): Address {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required`);
  return address(value);
}

function seedIdentifier(value: string, name: string): string {
  const byteLength = new TextEncoder().encode(value).length;
  if (byteLength === 0 || byteLength > 32) {
    throw new Error(`${name} must contain 1 to 32 UTF-8 bytes`);
  }
  return value;
}

async function loadSigner(path: string): Promise<KeyPairSigner> {
  if (!existsSync(path))
    throw new Error(`Sponsor keypair does not exist: ${path}`);
  const value: unknown = JSON.parse(readFileSync(path, "utf-8"));
  if (
    !Array.isArray(value) ||
    value.length !== 64 ||
    value.some(
      (byte) =>
        typeof byte !== "number" ||
        !Number.isInteger(byte) ||
        byte < 0 ||
        byte > 255,
    )
  ) {
    throw new Error("Sponsor keypair must contain exactly 64 byte values");
  }
  return createKeyPairSignerFromBytes(Uint8Array.from(value));
}

function loadLocalEnvironment(path: string): void {
  if (!existsSync(path)) return;
  for (const line of readFileSync(path, "utf-8").split(/\r?\n/u)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const separator = trimmed.indexOf("=");
    if (separator <= 0) continue;
    const key = trimmed.slice(0, separator).trim();
    const value = trimmed
      .slice(separator + 1)
      .trim()
      .replace(/^(["'])(.*)\1$/u, "$2");
    if (process.env[key] === undefined) process.env[key] = value;
  }
}

function loadMarketplaceIdl(path: string): MarketplaceIdl {
  if (!existsSync(path)) {
    throw new Error(
      `Marketplace IDL does not exist: ${path}. Run anchor build first.`,
    );
  }
  const payload: unknown = JSON.parse(readFileSync(path, "utf-8"));
  if (!isRecord(payload) || typeof payload.address !== "string") {
    throw new Error("Marketplace IDL address is invalid");
  }
  if (payload.address !== QVET_MARKETPLACE_PROGRAM_ADDRESS) {
    throw new Error(
      "Marketplace IDL program address does not match constants.ts",
    );
  }
  if (!Array.isArray(payload.instructions)) {
    throw new Error("Marketplace IDL instructions are invalid");
  }
  const discriminators = new Map<string, Uint8Array>();
  for (const instruction of payload.instructions) {
    if (
      !isRecord(instruction) ||
      typeof instruction.name !== "string" ||
      !Array.isArray(instruction.discriminator) ||
      instruction.discriminator.length !== 8 ||
      instruction.discriminator.some(
        (byte) => typeof byte !== "number" || !Number.isInteger(byte),
      )
    ) {
      throw new Error("Marketplace IDL instruction discriminator is invalid");
    }
    discriminators.set(
      instruction.name,
      Uint8Array.from(instruction.discriminator),
    );
  }
  return { address: payload.address, discriminators };
}

function requireDiscriminator(
  idl: MarketplaceIdl,
  instructionName: string,
): Uint8Array {
  const discriminator = idl.discriminators.get(instructionName);
  if (!discriminator) {
    throw new Error(`Marketplace IDL is missing ${instructionName}`);
  }
  return discriminator;
}

async function requireTokenBalance(
  rpc: ReturnType<typeof createSolanaRpc>,
  tokenAccount: Address,
  requiredAtomic: bigint,
): Promise<bigint> {
  const response = await rpc
    .getTokenAccountBalance(tokenAccount, { commitment: "confirmed" })
    .send();
  const amount = BigInt(response.value.amount);
  if (response.value.decimals !== 6 || amount < requiredAtomic) {
    throw new Error(
      `Sponsor token account requires at least ${requiredAtomic.toString()} atomic units of a 6-decimal mint`,
    );
  }
  return amount;
}

function initializeMarketplaceInstruction(input: {
  readonly discriminator: Uint8Array;
  readonly signer: KeyPairSigner;
  readonly marketplaceConfig: Address;
  readonly mint: Address;
  readonly treasuryTokenAccount: Address;
}): MarketplaceInstruction {
  const data = new Uint8Array(10);
  data.set(input.discriminator, 0);
  new DataView(data.buffer).setUint16(8, FEE_BPS, true);
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    { address: input.marketplaceConfig, role: AccountRole.WRITABLE },
    {
      address: input.signer.address,
      role: AccountRole.WRITABLE_SIGNER,
      signer: input.signer,
    },
    { address: input.signer.address, role: AccountRole.READONLY },
    { address: input.mint, role: AccountRole.READONLY },
    { address: input.treasuryTokenAccount, role: AccountRole.READONLY },
    { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
  ];
  return { programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS, accounts, data };
}

function createCampaignInstruction(input: {
  readonly discriminator: Uint8Array;
  readonly signer: KeyPairSigner;
  readonly marketplaceConfig: Address;
  readonly campaign: Address;
  readonly campaignVault: Address;
  readonly mint: Address;
  readonly sponsorTokenAccount: Address;
  readonly campaignId: string;
}): MarketplaceInstruction {
  const campaignId = new TextEncoder().encode(input.campaignId);
  const data = new Uint8Array(8 + 4 + campaignId.length + 8 + 8 + 8);
  const view = new DataView(data.buffer);
  let offset = 0;
  data.set(input.discriminator, offset);
  offset += 8;
  view.setUint32(offset, campaignId.length, true);
  offset += 4;
  data.set(campaignId, offset);
  offset += campaignId.length;
  view.setBigUint64(offset, CAMPAIGN_BUDGET_ATOMIC, true);
  offset += 8;
  view.setBigUint64(offset, GROSS_REWARD_ATOMIC, true);
  offset += 8;
  view.setBigInt64(offset, BigInt(86_400), true);
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    { address: input.marketplaceConfig, role: AccountRole.READONLY },
    { address: input.campaign, role: AccountRole.WRITABLE },
    { address: input.campaignVault, role: AccountRole.WRITABLE },
    { address: input.mint, role: AccountRole.READONLY },
    { address: input.sponsorTokenAccount, role: AccountRole.WRITABLE },
    {
      address: input.signer.address,
      role: AccountRole.WRITABLE_SIGNER,
      signer: input.signer,
    },
    { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    { address: ASSOCIATED_TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
  ];
  return { programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS, accounts, data };
}

async function ensureAssociatedTokenAccounts(input: {
  readonly rpc: ReturnType<typeof createSolanaRpc>;
  readonly signer: KeyPairSigner;
  readonly mint: Address;
  readonly accounts: readonly (readonly [Address, Address])[];
}): Promise<void> {
  const instructions: MarketplaceInstruction[] = [];
  for (const [owner, tokenAccount] of input.accounts) {
    const info = await input.rpc
      .getAccountInfo(tokenAccount, {
        commitment: "confirmed",
        encoding: "base64",
      })
      .send();
    if (info.value === null) {
      instructions.push(
        createAssociatedTokenAccountInstruction({
          signer: input.signer,
          owner,
          mint: input.mint,
          tokenAccount,
        }),
      );
    }
  }
  if (instructions.length > 0) {
    await sendInstructions(input.rpc, input.signer, instructions);
  }
}

function createAssociatedTokenAccountInstruction(input: {
  readonly signer: KeyPairSigner;
  readonly owner: Address;
  readonly mint: Address;
  readonly tokenAccount: Address;
}): MarketplaceInstruction {
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    {
      address: input.signer.address,
      role: AccountRole.WRITABLE_SIGNER,
      signer: input.signer,
    },
    { address: input.tokenAccount, role: AccountRole.WRITABLE },
    { address: input.owner, role: AccountRole.READONLY },
    { address: input.mint, role: AccountRole.READONLY },
    { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
  ];
  return {
    programAddress: ASSOCIATED_TOKEN_PROGRAM_ADDRESS,
    accounts,
    data: new Uint8Array([1]),
  };
}

async function sendInstructions(
  rpc: ReturnType<typeof createSolanaRpc>,
  signer: KeyPairSigner,
  instructions: readonly MarketplaceInstruction[],
): Promise<string> {
  const latest = await rpc
    .getLatestBlockhash({ commitment: "confirmed" })
    .send();
  const message = pipe(
    createTransactionMessage({ version: 0 }),
    (current) => setTransactionMessageFeePayerSigner(signer, current),
    (current) =>
      setTransactionMessageLifetimeUsingBlockhash(latest.value, current),
    (current) => appendTransactionMessageInstructions(instructions, current),
  );
  const signed = await signTransactionMessageWithSigners(message);
  const encoded = getBase64EncodedWireTransaction(signed);
  const simulation = await rpc
    .simulateTransaction(encoded, {
      commitment: "confirmed",
      encoding: "base64",
      sigVerify: true,
    })
    .send();
  if (simulation.value.err !== null) {
    throw new Error(
      `Transaction simulation failed: ${JSON.stringify(simulation.value.err)}`,
    );
  }
  const signatureText = await rpc
    .sendTransaction(encoded, {
      encoding: "base64",
      preflightCommitment: "confirmed",
      minContextSlot: latest.context.slot,
    })
    .send();
  assertIsSignature(signatureText);
  await waitForConfirmation(rpc, signatureText);
  return signatureText;
}

async function waitForConfirmation(
  rpc: ReturnType<typeof createSolanaRpc>,
  signature: string,
): Promise<void> {
  assertIsSignature(signature);
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const response = await rpc
      .getSignatureStatuses([signature], { searchTransactionHistory: true })
      .send();
    const status = response.value[0];
    if (status?.err !== null && status?.err !== undefined) {
      throw new Error(`Transaction failed: ${JSON.stringify(status.err)}`);
    }
    if (
      status?.confirmationStatus === "confirmed" ||
      status?.confirmationStatus === "finalized"
    ) {
      return;
    }
    await new Promise<void>((resolvePromise) =>
      setTimeout(resolvePromise, 1_000),
    );
  }
  throw new Error("Transaction confirmation timed out after 30 seconds");
}

function decodeMarketplaceConfig(base64Data: string): MarketplaceConfigState {
  const data = Uint8Array.from(Buffer.from(base64Data, "base64"));
  if (data.length < 140)
    throw new Error("Marketplace config account is truncated");
  return {
    settlementAuthority: getAddressDecoder().decode(data.slice(40, 72)),
    allowedMint: getAddressDecoder().decode(data.slice(72, 104)),
    treasury: getAddressDecoder().decode(data.slice(104, 136)),
    feeBps: new DataView(data.buffer, data.byteOffset).getUint16(136, true),
    isPaused: data[138] !== 0,
  };
}

function decodeCampaign(base64Data: string): CampaignState {
  const data = Uint8Array.from(Buffer.from(base64Data, "base64"));
  if (data.length < 44) throw new Error("Campaign account is truncated");
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const campaignIdLength = view.getUint32(40, true);
  const fixedOffset = 44 + campaignIdLength;
  if (data.length < fixedOffset + 97) {
    throw new Error("Campaign account fields are truncated");
  }
  return {
    sponsor: getAddressDecoder().decode(data.slice(8, 40)),
    mint: getAddressDecoder().decode(data.slice(fixedOffset, fixedOffset + 32)),
    remainingBudgetAtomic: view.getBigUint64(fixedOffset + 72, true),
    maxBountyAtomic: view.getBigUint64(fixedOffset + 80, true),
    expiresAtUnixSeconds: view.getBigInt64(fixedOffset + 88, true),
  };
}

function deployMarketplaceProgram(sponsorKeypairPath: string): void {
  const result = spawnSync(
    "anchor",
    [
      "deploy",
      "--provider.cluster",
      "devnet",
      "--provider.wallet",
      sponsorKeypairPath,
      "--program-name",
      "qvet_marketplace",
    ],
    {
      cwd: resolve(REPOSITORY_ROOT, "solana"),
      encoding: "utf-8",
      stdio: "inherit",
    },
  );
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(
      `anchor deploy exited with status ${String(result.status)}`,
    );
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

main().catch((error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  console.error(JSON.stringify({ error: message }, undefined, 2));
  process.exitCode = 1;
});
