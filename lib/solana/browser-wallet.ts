"use client";

import {
  AccountRole,
  address,
  appendTransactionMessageInstruction,
  createClient,
  createSolanaRpc,
  createTransactionMessage,
  generateKeyPairSigner,
  getAddressEncoder,
  getBase58Decoder,
  getBase64EncodedWireTransaction,
  getProgramDerivedAddress,
  isTransactionSendingSigner,
  pipe,
  setTransactionMessageFeePayerSigner,
  setTransactionMessageLifetimeUsingBlockhash,
  signAndSendTransactionMessageWithSigners,
  signTransactionMessageWithSigners,
  type Address,
  type AccountMeta,
  type AccountSignerMeta,
  type Instruction,
  type InstructionWithSigners,
  type KeyPairSigner,
  type TransactionSigner,
} from "@solana/kit";
import { walletSigner } from "@solana/kit-plugin-wallet";
import { useSyncExternalStore } from "react";

import { decodeNodeAccount, QVET_PROGRAM_ID } from "./browser-accounts";

const PROGRAM_ADDRESS = address(QVET_PROGRAM_ID);
const SYSTEM_PROGRAM = address("11111111111111111111111111111111");
const TOKEN_PROGRAM = address("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA");
const textEncoder = new TextEncoder();
const addressEncoder = getAddressEncoder();

export const SOLANA_RPC_URL =
  process.env.NEXT_PUBLIC_QVET_SOLANA_RPC_URL ??
  "https://api.devnet.solana.com";
export const SOLANA_CHAIN = "solana:devnet";

function detectLocalRpc(): boolean {
  try {
    const host = new URL(SOLANA_RPC_URL).hostname;
    return host === "localhost" || host === "127.0.0.1";
  } catch {
    return false;
  }
}

const LOCAL_RPC = detectLocalRpc();
export const SOLANA_CLUSTER_LABEL = LOCAL_RPC ? "localnet" : "devnet";

export const qvetWalletClient = createClient().use(
  walletSigner({
    chain: SOLANA_CHAIN,
    storage: null,
    filter: (wallet) =>
      !LOCAL_RPC && (wallet.name === "Phantom" || wallet.name === "Solflare"),
  }),
);

export type QvetWalletState = ReturnType<
  typeof qvetWalletClient.wallet.getState
>;

export function useQvetWalletState(): QvetWalletState {
  return useSyncExternalStore(
    qvetWalletClient.wallet.subscribe,
    qvetWalletClient.wallet.getState,
    qvetWalletClient.wallet.getState,
  );
}

export function isLocalRpc(): boolean {
  return LOCAL_RPC;
}

export async function createLocalBurner(): Promise<KeyPairSigner> {
  if (!isLocalRpc()) {
    throw new Error(
      "Local burner accounts are restricted to local validator RPCs",
    );
  }
  return generateKeyPairSigner(false);
}

async function sha256(parts: readonly Uint8Array[]): Promise<Uint8Array> {
  const length = parts.reduce((total, part) => total + part.length, 0);
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const part of parts) {
    bytes.set(part, offset);
    offset += part.length;
  }
  return new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
}

async function instructionDiscriminator(name: string): Promise<Uint8Array> {
  return (await sha256([textEncoder.encode(`global:${name}`)])).slice(0, 8);
}

function fixedUtf8(value: string, size: number, field: string): Uint8Array {
  const encoded = textEncoder.encode(value);
  if (encoded.length > size) {
    throw new RangeError(`${field} exceeds ${size} UTF-8 bytes`);
  }
  const fixed = new Uint8Array(size);
  fixed.set(encoded);
  return fixed;
}

function parseDigest(value: string, field: string): Uint8Array {
  if (!/^[0-9a-f]{64}$/i.test(value)) {
    throw new TypeError(`${field} must be a 32-byte hexadecimal digest`);
  }
  return Uint8Array.from(value.match(/.{2}/g) ?? [], (byte) =>
    Number.parseInt(byte, 16),
  );
}

function writeBigInt(view: DataView, offset: number, value: bigint): void {
  view.setBigInt64(offset, value, true);
}

function writeUnsignedBigInt(
  view: DataView,
  offset: number,
  value: bigint,
): void {
  if (value < BigInt(0)) throw new RangeError("collateral cannot be negative");
  view.setBigUint64(offset, value, true);
}

async function pda(seeds: Uint8Array[]): Promise<Address> {
  const [derived] = await getProgramDerivedAddress({
    programAddress: PROGRAM_ADDRESS,
    seeds,
  });
  return derived;
}

export function networkConfigPda(): Promise<Address> {
  return pda([textEncoder.encode("network_config")]);
}

export function nodePda(nodeSigner: Address): Promise<Address> {
  return pda([
    textEncoder.encode("node"),
    Uint8Array.from(addressEncoder.encode(nodeSigner)),
  ]);
}

export function vaultPda(nodeAccount: Address): Promise<Address> {
  return pda([
    textEncoder.encode("vault"),
    Uint8Array.from(addressEncoder.encode(nodeAccount)),
  ]);
}

export interface RegisterNodeRequest {
  signer: TransactionSigner;
  stakeMint: Address;
  authorityStakeAccount: Address;
  intersectionId: string;
  stakeAmount: bigint;
}

export interface PreparedTransaction {
  instruction: Instruction & InstructionWithSigners;
  signer: TransactionSigner;
  summary: readonly string[];
}

export async function prepareRegisterNode(
  request: RegisterNodeRequest,
): Promise<PreparedTransaction> {
  const [config, nodeAccount, discriminator, hardwareIdHash] =
    await Promise.all([
      networkConfigPda(),
      nodePda(request.signer.address),
      instructionDiscriminator("register_node"),
      sha256([
        textEncoder.encode(
          `${request.intersectionId}:${request.signer.address}`,
        ),
      ]),
    ]);
  const vault = await vaultPda(nodeAccount);
  const data = new Uint8Array(8 + 32 + 16 + 32 + 8 + 8 + 4 + 8);
  const view = new DataView(data.buffer);
  let offset = 0;
  data.set(discriminator, offset);
  offset += 8;
  data.set(hardwareIdHash, offset);
  offset += 32;
  data.set(fixedUtf8("QVET-GLOBAL", 16, "jurisdictionId"), offset);
  offset += 16;
  data.set(fixedUtf8(request.intersectionId, 32, "intersectionId"), offset);
  offset += 32;
  writeBigInt(view, offset, BigInt(0));
  offset += 8;
  writeBigInt(view, offset, BigInt(0));
  offset += 8;
  view.setUint32(offset, 1, true);
  offset += 4;
  writeUnsignedBigInt(view, offset, request.stakeAmount);
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    { address: config, role: AccountRole.WRITABLE },
    { address: nodeAccount, role: AccountRole.WRITABLE },
    { address: vault, role: AccountRole.WRITABLE },
    { address: request.stakeMint, role: AccountRole.READONLY },
    { address: request.authorityStakeAccount, role: AccountRole.WRITABLE },
    {
      address: request.signer.address,
      role: AccountRole.READONLY_SIGNER,
      signer: request.signer,
    },
    {
      address: request.signer.address,
      role: AccountRole.WRITABLE_SIGNER,
      signer: request.signer,
    },
    { address: TOKEN_PROGRAM, role: AccountRole.READONLY },
    { address: SYSTEM_PROGRAM, role: AccountRole.READONLY },
  ];

  return {
    signer: request.signer,
    instruction: {
      programAddress: PROGRAM_ADDRESS,
      accounts,
      data,
    },
    summary: [
      `Cluster: ${SOLANA_CLUSTER_LABEL}`,
      `Operator: ${request.signer.address}`,
      `Intersection: ${request.intersectionId}`,
      `Collateral: ${request.stakeAmount.toString()} base units`,
      `Node PDA: ${nodeAccount}`,
      `Vault PDA: ${vault}`,
    ],
  };
}

export interface ChallengeRequest {
  signer: TransactionSigner;
  commitment: Address;
  nodeAccount: Address;
  challengerTokenAccount: Address;
  protocolReserve: Address;
  stakeMint: Address;
  conflictingStateRoot: string;
  challengerNode?: Address;
  challengerCommitment?: Address;
}

export async function prepareChallengeCommitment(
  request: ChallengeRequest,
): Promise<PreparedTransaction> {
  const [config, vault, discriminator] = await Promise.all([
    networkConfigPda(),
    vaultPda(request.nodeAccount),
    instructionDiscriminator("challenge_commitment"),
  ]);
  const data = new Uint8Array(40);
  data.set(discriminator, 0);
  data.set(
    parseDigest(request.conflictingStateRoot, "conflictingStateRoot"),
    8,
  );
  const optionalChallengerNode = request.challengerNode ?? PROGRAM_ADDRESS;
  const optionalCommitment = request.challengerCommitment ?? PROGRAM_ADDRESS;
  const accounts: readonly (AccountMeta | AccountSignerMeta)[] = [
    { address: config, role: AccountRole.READONLY },
    { address: request.commitment, role: AccountRole.WRITABLE },
    { address: request.nodeAccount, role: AccountRole.WRITABLE },
    { address: vault, role: AccountRole.WRITABLE },
    {
      address: request.signer.address,
      role: AccountRole.READONLY_SIGNER,
      signer: request.signer,
    },
    { address: request.challengerTokenAccount, role: AccountRole.WRITABLE },
    { address: request.protocolReserve, role: AccountRole.WRITABLE },
    { address: request.stakeMint, role: AccountRole.READONLY },
    { address: optionalChallengerNode, role: AccountRole.READONLY },
    { address: optionalCommitment, role: AccountRole.READONLY },
    { address: TOKEN_PROGRAM, role: AccountRole.READONLY },
  ];

  return {
    signer: request.signer,
    instruction: {
      programAddress: PROGRAM_ADDRESS,
      accounts,
      data,
    },
    summary: [
      `Cluster: ${SOLANA_CLUSTER_LABEL}`,
      `Challenger: ${request.signer.address}`,
      `Commitment: ${request.commitment}`,
      `Node account: ${request.nodeAccount}`,
      `Conflicting root: ${request.conflictingStateRoot}`,
      "Successful conflict proof moves 4% of current collateral to the challenger and 16% to protocol reserves.",
    ],
  };
}

export async function dispatchPreparedTransaction(
  prepared: PreparedTransaction,
): Promise<string> {
  const rpc = createSolanaRpc(SOLANA_RPC_URL);
  const latestBlockhashResponse = await rpc
    .getLatestBlockhash({ commitment: "confirmed" })
    .send();
  const latestBlockhash = latestBlockhashResponse.value;
  const message = pipe(
    createTransactionMessage({ version: 0 }),
    (current) => setTransactionMessageFeePayerSigner(prepared.signer, current),
    (current) =>
      setTransactionMessageLifetimeUsingBlockhash(latestBlockhash, current),
    (current) =>
      appendTransactionMessageInstruction(prepared.instruction, current),
  );

  if (isTransactionSendingSigner(prepared.signer)) {
    const signature = await signAndSendTransactionMessageWithSigners(message, {
      minContextSlot: latestBlockhashResponse.context.slot,
    });
    return getBase58Decoder().decode(signature);
  }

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
  return rpc
    .sendTransaction(encoded, {
      encoding: "base64",
      preflightCommitment: "confirmed",
    })
    .send();
}

interface RpcAccountResult {
  value: { data: [string, string] } | null;
}

interface RpcBalanceResult {
  value: number;
}

async function rawRpc(method: string, params: unknown[]): Promise<unknown> {
  const response = await fetch(SOLANA_RPC_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: method, method, params }),
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`RPC returned HTTP ${response.status}`);
  const payload: unknown = await response.json();
  if (
    typeof payload !== "object" ||
    payload === null ||
    !("result" in payload)
  ) {
    throw new Error("RPC response did not contain a result");
  }
  return payload.result;
}

function parseBalanceResult(value: unknown): RpcBalanceResult {
  if (
    typeof value !== "object" ||
    value === null ||
    !("value" in value) ||
    typeof value.value !== "number"
  ) {
    throw new TypeError("RPC balance result is invalid");
  }
  return { value: value.value };
}

function parseAccountResult(value: unknown): RpcAccountResult {
  if (typeof value !== "object" || value === null || !("value" in value)) {
    throw new TypeError("RPC account result is invalid");
  }
  if (value.value === null) return { value: null };
  const account = value.value;
  if (
    typeof account !== "object" ||
    account === null ||
    !("data" in account) ||
    !Array.isArray(account.data) ||
    typeof account.data[0] !== "string" ||
    typeof account.data[1] !== "string"
  ) {
    throw new TypeError("RPC account data is invalid");
  }
  return { value: { data: [account.data[0], account.data[1]] } };
}

function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

export interface OperatorAccountSnapshot {
  balanceSol: number;
  nodePda: string;
  stakeAmount: bigint | null;
  uptimeCredits: bigint | null;
}

export async function readOperatorAccount(
  operator: Address,
): Promise<OperatorAccountSnapshot> {
  const derivedNode = await nodePda(operator);
  const [rawBalance, rawAccount] = await Promise.all([
    rawRpc("getBalance", [operator, { commitment: "confirmed" }]),
    rawRpc("getAccountInfo", [
      derivedNode,
      { encoding: "base64", commitment: "confirmed" },
    ]),
  ]);
  const balance = parseBalanceResult(rawBalance);
  const account = parseAccountResult(rawAccount);
  if (account.value === null) {
    return {
      balanceSol: balance.value / 1_000_000_000,
      nodePda: derivedNode,
      stakeAmount: null,
      uptimeCredits: null,
    };
  }
  const node = decodeNodeAccount(decodeBase64(account.value.data[0]));
  return {
    balanceSol: balance.value / 1_000_000_000,
    nodePda: derivedNode,
    stakeAmount: node.stakeAmount,
    uptimeCredits: node.uptimeCredits,
  };
}
