import {
  AccountRole,
  appendTransactionMessageInstruction,
  assertIsSignature,
  createSolanaRpc,
  createTransactionMessage,
  getAddressEncoder,
  getBase58Decoder,
  getBase64EncodedWireTransaction,
  getSignatureFromTransaction,
  isTransactionSendingSigner,
  pipe,
  setTransactionMessageFeePayerSigner,
  setTransactionMessageLifetimeUsingBlockhash,
  signAndSendTransactionMessageWithSigners,
  signTransactionMessageWithSigners,
  type AccountMeta,
  type AccountSignerMeta,
  type Address,
  type Instruction,
  type InstructionWithSigners,
  type TransactionSigner,
} from "@solana/kit";

import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
  findRewardClaimPda,
} from "./addresses.ts";
import {
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
  SOLANA_DEVNET_RPC_URL,
  SYSTEM_PROGRAM_ADDRESS,
  TOKEN_PROGRAM_ADDRESS,
} from "./constants.ts";
import {
  runSettlementAttempt,
  type SettlementJournal,
  type SettlementSubmission,
} from "./submission.ts";

const textEncoder = new TextEncoder();
const U64_MAX = (BigInt(1) << BigInt(64)) - BigInt(1);

export interface LiveSettlementRequest {
  readonly signer: TransactionSigner;
  readonly sponsor: Address;
  readonly campaignId: string;
  readonly mint: Address;
  readonly contributor: Address;
  readonly contributorTokenAccount: Address;
  readonly treasuryTokenAccount: Address;
  readonly quoteId: string;
  readonly amountAtomic: bigint;
  readonly expiresAtUnixSeconds: bigint;
}

export interface PreparedMarketplaceSettlement {
  readonly instruction: Instruction & InstructionWithSigners;
  readonly signer: TransactionSigner;
  readonly claimPda: Address;
  readonly summary: readonly string[];
}

export type { SettlementSubmission } from "./submission.ts";

export interface DeviceSettlementEvidence {
  readonly device: Address;
  readonly deviceKey: Address;
  readonly epoch: number;
  readonly configuration: string;
  readonly admissionSha256: string;
}

export async function prepareDeviceMarketplaceSettlement(
  request: LiveSettlementRequest,
  evidence: DeviceSettlementEvidence,
): Promise<PreparedMarketplaceSettlement> {
  if (evidence.deviceKey === request.contributor) {
    throw new RangeError(
      "Device signing key and payout beneficiary must differ",
    );
  }
  if (
    !Number.isInteger(evidence.epoch) ||
    evidence.epoch < 1 ||
    evidence.epoch > 0xffffffff
  ) {
    throw new RangeError("Device epoch must be a positive u32");
  }
  const base = await prepareMarketplaceSettlement(request);
  const legacy = base.instruction.data;
  if (legacy === undefined) throw new Error("Missing reward instruction data");
  const configuration = digestBytes(evidence.configuration);
  const digest = digestBytes(evidence.admissionSha256);
  const data = new Uint8Array(legacy.length + 100);
  data.set(legacy);
  const discriminator = await globalDiscriminator("settle_device_reward");
  data.set(discriminator);
  new DataView(data.buffer).setUint32(legacy.length, evidence.epoch, true);
  data.set(configuration, legacy.length + 4);
  data.set(getAddressEncoder().encode(evidence.deviceKey), legacy.length + 36);
  data.set(digest, legacy.length + 68);
  return {
    ...base,
    instruction: {
      ...base.instruction,
      accounts: [
        ...(base.instruction.accounts ?? []),
        { address: evidence.device, role: AccountRole.READONLY },
      ],
      data,
    },
  };
}

function digestBytes(value: string): Uint8Array {
  if (!/^[a-f0-9]{64}$/u.test(value) || /^0{64}$/u.test(value)) {
    throw new RangeError("Expected a nonzero lowercase SHA-256 digest");
  }
  return Uint8Array.from({ length: 32 }, (_, i) =>
    Number.parseInt(value.slice(i * 2, i * 2 + 2), 16),
  );
}

async function globalDiscriminator(name: string): Promise<Uint8Array> {
  return new Uint8Array(
    await crypto.subtle.digest("SHA-256", textEncoder.encode(`global:${name}`)),
  ).slice(0, 8);
}

export async function prepareMarketplaceSettlement(
  request: LiveSettlementRequest,
): Promise<PreparedMarketplaceSettlement> {
  assertSeedIdentifier(request.campaignId, "campaignId");
  assertSeedIdentifier(request.quoteId, "quoteId");
  assertU64(request.amountAtomic, "amountAtomic");
  if (request.amountAtomic === BigInt(0)) {
    throw new RangeError("amountAtomic must be positive");
  }
  if (request.expiresAtUnixSeconds <= BigInt(0)) {
    throw new RangeError("expiresAtUnixSeconds must be positive");
  }

  const [marketplaceConfig] = await findMarketplaceConfigPda();
  const [campaign] = await findCampaignPda({
    sponsor: request.sponsor,
    campaignId: request.campaignId,
  });
  const [campaignVault] = await findCampaignVaultPda({
    campaign,
    mint: request.mint,
  });
  const [claimPda] = await findRewardClaimPda({
    campaign,
    quoteId: request.quoteId,
  });
  const data = await encodeSettleRewardInstructionData(request);
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    { address: marketplaceConfig, role: AccountRole.READONLY },
    { address: campaign, role: AccountRole.WRITABLE },
    { address: campaignVault, role: AccountRole.WRITABLE },
    { address: request.mint, role: AccountRole.READONLY },
    { address: request.contributor, role: AccountRole.READONLY },
    { address: request.contributorTokenAccount, role: AccountRole.WRITABLE },
    { address: request.treasuryTokenAccount, role: AccountRole.WRITABLE },
    { address: claimPda, role: AccountRole.WRITABLE },
    {
      address: request.signer.address,
      role: AccountRole.WRITABLE_SIGNER,
      signer: request.signer,
    },
    { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
  ];
  return {
    instruction: {
      programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
      accounts,
      data,
    },
    signer: request.signer,
    claimPda,
    summary: [
      "Cluster: Solana devnet",
      `Program: ${QVET_MARKETPLACE_PROGRAM_ADDRESS}`,
      `Settlement authority and fee payer: ${request.signer.address}`,
      `Contributor: ${request.contributor}`,
      `Gross reward: ${request.amountAtomic.toString()} atomic USDC`,
      `Campaign: ${request.campaignId}`,
      `Claim PDA: ${claimPda}`,
    ],
  };
}

export async function dispatchMarketplaceSettlement(
  prepared: PreparedMarketplaceSettlement,
  journal: SettlementJournal,
  rpcUrl: string = SOLANA_DEVNET_RPC_URL,
  expectedGenesis = "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG",
): Promise<SettlementSubmission> {
  const rpc = createSolanaRpc(rpcUrl);
  if (
    (await rpc
      .getGenesisHash()
      .send({ abortSignal: AbortSignal.timeout(10_000) })) !== expectedGenesis
  ) {
    throw new Error("Settlement RPC does not match the expected genesis");
  }

  return runSettlementAttempt(
    journal,
    async (remember) => {
      const { value, context } = await rpc
        .getLatestBlockhash({ commitment: "confirmed" })
        .send({ abortSignal: AbortSignal.timeout(10_000) });
      const message = pipe(
        createTransactionMessage({ version: 0 }),
        (current) =>
          setTransactionMessageFeePayerSigner(prepared.signer, current),
        (current) =>
          setTransactionMessageLifetimeUsingBlockhash(value, current),
        (current) =>
          appendTransactionMessageInstruction(prepared.instruction, current),
      );
      if (isTransactionSendingSigner(prepared.signer)) {
        remember(null);
        const signatureBytes = await signAndSendTransactionMessageWithSigners(
          message,
          { minContextSlot: context.slot },
        );
        remember(getBase58Decoder().decode(signatureBytes));
        return;
      }

      const signed = await signTransactionMessageWithSigners(message);
      const encoded = getBase64EncodedWireTransaction(signed);
      const simulation = await rpc
        .simulateTransaction(encoded, {
          commitment: "confirmed",
          encoding: "base64",
          sigVerify: true,
        })
        .send({ abortSignal: AbortSignal.timeout(10_000) });
      if (simulation.value.err !== null) {
        throw new Error(
          `Devnet settlement simulation failed: ${formatRpcError(simulation.value.err)}`,
        );
      }
      const signature = getSignatureFromTransaction(signed);
      remember(signature);
      await rpc
        .sendTransaction(encoded, {
          encoding: "base64",
          preflightCommitment: "confirmed",
          minContextSlot: context.slot,
          maxRetries: BigInt(0),
        })
        .send({ abortSignal: AbortSignal.timeout(10_000) });
    },
    async (signature) => {
      assertIsSignature(signature);
      const statuses = await rpc
        .getSignatureStatuses([signature], { searchTransactionHistory: true })
        .send({ abortSignal: AbortSignal.timeout(10_000) });
      const status = statuses.value[0];
      if (status?.confirmationStatus === "finalized") {
        return {
          state: status.err === null ? "finalized" : "failed",
          slot: status.slot,
        };
      }
      if (status?.confirmationStatus === "confirmed") {
        return { state: "confirmed", slot: status.slot };
      }
      return { state: status ? "submitted" : "unknown" };
    },
  );
}

function formatRpcError(error: unknown): string {
  return JSON.stringify(error, (_key, value: unknown) =>
    typeof value === "bigint" ? value.toString() : value,
  );
}

async function encodeSettleRewardInstructionData(
  request: LiveSettlementRequest,
): Promise<Uint8Array> {
  const discriminator = new Uint8Array(
    await crypto.subtle.digest(
      "SHA-256",
      textEncoder.encode("global:settle_reward"),
    ),
  ).slice(0, 8);
  const quoteId = textEncoder.encode(request.quoteId);
  const data = new Uint8Array(8 + 4 + quoteId.length + 8 + 8);
  const view = new DataView(data.buffer);
  let offset = 0;
  data.set(discriminator, offset);
  offset += 8;
  view.setUint32(offset, quoteId.length, true);
  offset += 4;
  data.set(quoteId, offset);
  offset += quoteId.length;
  view.setBigUint64(offset, request.amountAtomic, true);
  offset += 8;
  view.setBigInt64(offset, request.expiresAtUnixSeconds, true);
  return data;
}

function assertSeedIdentifier(value: string, name: string): void {
  const length = textEncoder.encode(value).length;
  if (length === 0 || length > 32) {
    throw new RangeError(`${name} must contain between 1 and 32 UTF-8 bytes`);
  }
}

function assertU64(value: bigint, name: string): void {
  if (value < BigInt(0) || value > U64_MAX) {
    throw new RangeError(`${name} must fit in an unsigned 64-bit integer`);
  }
}
