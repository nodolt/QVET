import { createHash, timingSafeEqual } from "node:crypto";

import { address, type Address } from "@solana/kit";

export const X402_VERSION = 2;
export const X402_DEVNET_NETWORK = "solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1";
export const X402_DEVNET_USDC_MINT = address(
  "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
);
export const X402_DEFAULT_RECIPIENT = address(
  "Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb",
);
export const X402_DEFAULT_PRICE_ATOMIC = BigInt(10_000);
export const X402_MAX_PRICE_ATOMIC = BigInt(1_000_000);
export const X402_MAX_TRANSACTION_BYTES = 4_096;

const X402_MAX_HEADER_BYTES = 32_768;
const REPLAY_TTL_MS = 120_000;
const MAX_REPLAY_ENTRIES = 4_096;
const BASE58_ALPHABET =
  "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

export type X402SettlementMode = "mock" | "devnet";

export interface X402ResourceInfo {
  readonly url: string;
  readonly description: string;
  readonly mimeType: "application/json";
  readonly serviceName: "QVET Autonomy";
  readonly tags: readonly ["worldgraph", "autonomy"];
}

export interface X402PaymentRequirements {
  readonly scheme: "exact";
  readonly network: typeof X402_DEVNET_NETWORK;
  readonly amount: string;
  readonly asset: Address;
  readonly payTo: Address;
  readonly maxTimeoutSeconds: number;
  readonly extra: Readonly<{
    feePayer: Address;
    memo: string;
    qvetSettlementMode?: "mock";
  }>;
}

export interface X402PaymentRequired {
  readonly x402Version: typeof X402_VERSION;
  readonly error: string;
  readonly resource: X402ResourceInfo;
  readonly accepts: readonly [X402PaymentRequirements];
  readonly extensions: Readonly<Record<string, never>>;
}

export interface X402PaymentPayload {
  readonly x402Version: typeof X402_VERSION;
  readonly resource: X402ResourceInfo;
  readonly accepted: X402PaymentRequirements;
  readonly payload: Readonly<{ transaction: string }>;
  readonly extensions: Readonly<Record<string, unknown>>;
}

export interface X402SettlementResponse {
  readonly success: true;
  readonly transaction: string;
  readonly network: typeof X402_DEVNET_NETWORK;
  readonly payer: string;
  readonly amount: string;
  readonly extensions: Readonly<Record<string, unknown>>;
}

export interface X402Config {
  readonly mode: X402SettlementMode;
  readonly network: typeof X402_DEVNET_NETWORK;
  readonly asset: Address;
  readonly payTo: Address;
  readonly feePayer: Address;
  readonly priceAtomic: bigint;
  readonly facilitatorUrl: string | null;
  readonly facilitatorTimeoutMs: number;
}

export type X402Environment = Readonly<Record<string, string | undefined>>;

export class X402PaymentError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "X402PaymentError";
    this.code = code;
  }
}

interface ReplayEntry {
  readonly expiresAtMs: number;
}

export class SignatureReplayCache {
  readonly #entries = new Map<string, ReplayEntry>();
  readonly #ttlMs: number;
  readonly #maxEntries: number;

  constructor(
    ttlMs: number = REPLAY_TTL_MS,
    maxEntries: number = MAX_REPLAY_ENTRIES,
  ) {
    if (!Number.isSafeInteger(ttlMs) || ttlMs <= 0) {
      throw new RangeError("replay cache TTL must be a positive integer");
    }
    if (!Number.isSafeInteger(maxEntries) || maxEntries <= 0) {
      throw new RangeError("replay cache capacity must be a positive integer");
    }
    this.#ttlMs = ttlMs;
    this.#maxEntries = maxEntries;
  }

  reserve(key: string, nowMs: number): boolean {
    this.#prune(nowMs);
    if (this.#entries.has(key)) {
      return false;
    }
    if (this.#entries.size >= this.#maxEntries) {
      const oldestKey = this.#entries.keys().next().value;
      if (typeof oldestKey === "string") {
        this.#entries.delete(oldestKey);
      }
    }
    this.#entries.set(key, { expiresAtMs: nowMs + this.#ttlMs });
    return true;
  }

  release(key: string): void {
    this.#entries.delete(key);
  }

  clear(): void {
    this.#entries.clear();
  }

  #prune(nowMs: number): void {
    for (const [key, entry] of this.#entries) {
      if (entry.expiresAtMs <= nowMs) {
        this.#entries.delete(key);
      }
    }
  }
}

const routeReplayCache = new SignatureReplayCache();

export function getFixtureX402Config(): X402Config {
  return getX402Config({ QVET_X402_MODE: "mock" });
}

export function getX402Config(
  environment: X402Environment = process.env,
): X402Config {
  const modeValue = environment.QVET_X402_MODE ?? "mock";
  if (modeValue !== "mock" && modeValue !== "devnet") {
    throw new Error("QVET_X402_MODE must be mock or devnet");
  }
  const priceAtomic = parseAtomicPrice(
    environment.QVET_X402_PRICE_ATOMIC ?? X402_DEFAULT_PRICE_ATOMIC.toString(),
  );
  const payTo = address(
    environment.QVET_X402_RECIPIENT ?? X402_DEFAULT_RECIPIENT,
  );
  const feePayer = address(environment.QVET_X402_FEE_PAYER ?? payTo);
  const facilitatorUrl = environment.QVET_X402_FACILITATOR_URL ?? null;
  if (modeValue === "devnet" && facilitatorUrl === null) {
    throw new Error("devnet x402 mode requires QVET_X402_FACILITATOR_URL");
  }
  if (facilitatorUrl !== null) {
    const url = new URL(facilitatorUrl);
    if (url.protocol !== "https:" && url.protocol !== "http:") {
      throw new Error("x402 facilitator URL must use HTTP or HTTPS");
    }
  }
  return {
    mode: modeValue,
    network: X402_DEVNET_NETWORK,
    asset: X402_DEVNET_USDC_MINT,
    payTo,
    feePayer,
    priceAtomic,
    facilitatorUrl,
    facilitatorTimeoutMs: 8_000,
  };
}

export function parseAtomicPrice(value: string): bigint {
  if (!/^[0-9]+$/.test(value)) {
    throw new RangeError("x402 price must contain only decimal integer digits");
  }
  const price = BigInt(value);
  if (price <= BigInt(0) || price > X402_MAX_PRICE_ATOMIC) {
    throw new RangeError(
      `x402 price must be within 1 and ${X402_MAX_PRICE_ATOMIC.toString()} atomic USDC units`,
    );
  }
  return price;
}

export function createPaymentRequired(
  resourceUrl: string,
  tileId: string,
  config: X402Config,
  error: string = "PAYMENT-SIGNATURE header is required",
): X402PaymentRequired {
  const resource: X402ResourceInfo = {
    url: normalizeResourceUrl(resourceUrl),
    description: `QVET WorldTileV1 ${tileId}`,
    mimeType: "application/json",
    serviceName: "QVET Autonomy",
    tags: ["worldgraph", "autonomy"],
  };
  const mockExtension: { qvetSettlementMode?: "mock" } =
    config.mode === "mock" ? { qvetSettlementMode: "mock" } : {};
  return {
    x402Version: X402_VERSION,
    error,
    resource,
    accepts: [
      {
        scheme: "exact",
        network: config.network,
        amount: config.priceAtomic.toString(),
        asset: config.asset,
        payTo: config.payTo,
        maxTimeoutSeconds: 60,
        extra: {
          feePayer: config.feePayer,
          memo: `QVET:WORLD_TILE:${tileId}`,
          ...mockExtension,
        },
      },
    ],
    extensions: {},
  };
}

export function encodeX402Header(value: unknown): string {
  return Buffer.from(JSON.stringify(value), "utf8").toString("base64");
}

export function decodePaymentRequiredHeader(
  header: string,
): X402PaymentRequired {
  const decoded = decodeHeaderJson(header, "payment requirement");
  if (!isRecord(decoded)) {
    throw new X402PaymentError(
      "invalid_requirement",
      "payment requirement must be an object",
    );
  }
  if (decoded.x402Version !== X402_VERSION) {
    throw new X402PaymentError(
      "invalid_requirement",
      "payment requirement x402Version must be 2",
    );
  }
  const accepts = decoded.accepts;
  if (!Array.isArray(accepts) || accepts.length !== 1) {
    throw new X402PaymentError(
      "invalid_requirement",
      "payment requirement must advertise exactly one payment option",
    );
  }
  if (!isRecord(decoded.extensions)) {
    throw new X402PaymentError(
      "invalid_requirement",
      "payment requirement extensions must be an object",
    );
  }
  return {
    x402Version: X402_VERSION,
    error: readString(decoded, "error"),
    resource: parseResource(decoded.resource),
    accepts: [parseRequirements(accepts[0])],
    extensions: {},
  };
}

export function createMockPaymentSignatureHeader(
  requirement: X402PaymentRequired,
  payer: Address,
): string {
  const transaction = mockTransaction(requirement, payer);
  const payload: X402PaymentPayload = {
    x402Version: X402_VERSION,
    resource: requirement.resource,
    accepted: requirement.accepts[0],
    payload: { transaction },
    extensions: { qvet: { settlementMode: "mock", payer } },
  };
  return encodeX402Header(payload);
}

export async function verifyAndSettleX402Payment(
  paymentSignatureHeader: string,
  requirement: X402PaymentRequired,
  config: X402Config,
  options: Readonly<{
    replayCache?: SignatureReplayCache;
    nowMs?: number;
    fetchImplementation?: typeof fetch;
  }> = {},
): Promise<X402SettlementResponse> {
  const paymentPayload = decodePaymentPayload(paymentSignatureHeader);
  assertPayloadMatchesRequirement(paymentPayload, requirement);
  const transactionBytes = decodeTransaction(
    paymentPayload.payload.transaction,
  );
  const replayKey = createHash("sha256").update(transactionBytes).digest("hex");
  const replayCache = options.replayCache ?? routeReplayCache;
  const nowMs = options.nowMs ?? Date.now();
  if (!replayCache.reserve(replayKey, nowMs)) {
    throw new X402PaymentError(
      "duplicate_settlement",
      "payment transaction has already been verified",
    );
  }

  try {
    if (config.mode === "mock") {
      return verifyMockPayment(paymentPayload, requirement, transactionBytes);
    }
    return await verifyDevnetPayment(
      paymentPayload,
      requirement,
      config,
      options.fetchImplementation ?? fetch,
    );
  } catch (error: unknown) {
    replayCache.release(replayKey);
    if (error instanceof X402PaymentError) {
      throw error;
    }
    throw new X402PaymentError(
      "settlement_failed",
      error instanceof Error ? error.message : "payment settlement failed",
    );
  }
}

export function clearRouteReplayCacheForTests(): void {
  routeReplayCache.clear();
}

function decodePaymentPayload(header: string): X402PaymentPayload {
  const decoded = decodeHeaderJson(header, "payment");
  if (!isRecord(decoded)) {
    throw new X402PaymentError(
      "invalid_payment",
      "payment payload must be an object",
    );
  }
  if (decoded.x402Version !== X402_VERSION) {
    throw new X402PaymentError("invalid_payment", "x402Version must be 2");
  }
  const resource = parseResource(decoded.resource);
  const accepted = parseRequirements(decoded.accepted);
  if (!isRecord(decoded.payload)) {
    throw new X402PaymentError("invalid_payment", "payment payload is missing");
  }
  const transaction = readString(decoded.payload, "transaction");
  const extensions = isRecord(decoded.extensions) ? decoded.extensions : {};
  return {
    x402Version: X402_VERSION,
    resource,
    accepted,
    payload: { transaction },
    extensions,
  };
}

function decodeHeaderJson(header: string, subject: string): unknown {
  if (Buffer.byteLength(header, "utf8") > X402_MAX_HEADER_BYTES) {
    throw new X402PaymentError(
      "invalid_payment",
      `${subject} header is too large`,
    );
  }
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(header)) {
    throw new X402PaymentError(
      "invalid_payment",
      `${subject} header is not valid base64`,
    );
  }
  try {
    return JSON.parse(Buffer.from(header, "base64").toString("utf8"));
  } catch {
    throw new X402PaymentError(
      "invalid_payment",
      `${subject} header does not contain valid JSON`,
    );
  }
}

function assertPayloadMatchesRequirement(
  payload: X402PaymentPayload,
  requirement: X402PaymentRequired,
): void {
  const expected = requirement.accepts[0];
  const actual = payload.accepted;
  const matches =
    payload.resource.url === requirement.resource.url &&
    actual.scheme === expected.scheme &&
    actual.network === expected.network &&
    actual.amount === expected.amount &&
    actual.asset === expected.asset &&
    actual.payTo === expected.payTo &&
    actual.maxTimeoutSeconds === expected.maxTimeoutSeconds &&
    actual.extra.feePayer === expected.extra.feePayer &&
    actual.extra.memo === expected.extra.memo;
  if (!matches) {
    throw new X402PaymentError(
      "payment_requirement_mismatch",
      "payment payload does not match the advertised requirement",
    );
  }
}

function verifyMockPayment(
  payload: X402PaymentPayload,
  requirement: X402PaymentRequired,
  transactionBytes: Uint8Array,
): X402SettlementResponse {
  const qvetExtension = payload.extensions.qvet;
  if (!isRecord(qvetExtension)) {
    throw new X402PaymentError(
      "invalid_mock_payment",
      "mock payment extension is required",
    );
  }
  const payer = address(readString(qvetExtension, "payer"));
  if (qvetExtension.settlementMode !== "mock") {
    throw new X402PaymentError(
      "invalid_mock_payment",
      "mock settlement mode is required",
    );
  }
  const expectedBytes = Buffer.from(
    mockTransaction(requirement, payer),
    "base64",
  );
  if (
    expectedBytes.length !== transactionBytes.length ||
    !timingSafeEqual(expectedBytes, transactionBytes)
  ) {
    throw new X402PaymentError(
      "invalid_mock_payment",
      "mock payment signature is invalid",
    );
  }
  return {
    success: true,
    transaction: encodeBase58(transactionBytes),
    network: X402_DEVNET_NETWORK,
    payer,
    amount: requirement.accepts[0].amount,
    extensions: { qvet: { settlementMode: "mock" } },
  };
}

async function verifyDevnetPayment(
  paymentPayload: X402PaymentPayload,
  requirement: X402PaymentRequired,
  config: X402Config,
  fetchImplementation: typeof fetch,
): Promise<X402SettlementResponse> {
  if (config.facilitatorUrl === null) {
    throw new X402PaymentError(
      "facilitator_unavailable",
      "devnet facilitator is not configured",
    );
  }
  const requestBody = {
    x402Version: X402_VERSION,
    paymentPayload,
    paymentRequirements: requirement.accepts[0],
  };
  const verifyResponse = await postFacilitator(
    new URL("/verify", config.facilitatorUrl),
    requestBody,
    config.facilitatorTimeoutMs,
    fetchImplementation,
  );
  if (verifyResponse.isValid !== true) {
    const reason = readOptionalString(verifyResponse, "invalidReason");
    throw new X402PaymentError(
      "verification_failed",
      reason ?? "facilitator rejected the payment",
    );
  }
  const settlement = await postFacilitator(
    new URL("/settle", config.facilitatorUrl),
    requestBody,
    config.facilitatorTimeoutMs,
    fetchImplementation,
  );
  if (settlement.success !== true) {
    const reason = readOptionalString(settlement, "errorReason");
    throw new X402PaymentError(
      "settlement_failed",
      reason ?? "facilitator could not settle the payment",
    );
  }
  const transaction = readString(settlement, "transaction");
  const network = readString(settlement, "network");
  if (network !== X402_DEVNET_NETWORK) {
    throw new X402PaymentError(
      "network_mismatch",
      "facilitator settled on an unexpected network",
    );
  }
  const amount = readOptionalString(settlement, "amount");
  if (amount !== null && amount !== requirement.accepts[0].amount) {
    throw new X402PaymentError(
      "amount_mismatch",
      "facilitator settled an unexpected atomic amount",
    );
  }
  const payer =
    readOptionalString(settlement, "payer") ??
    readString(verifyResponse, "payer");
  address(payer);
  return {
    success: true,
    transaction,
    network: X402_DEVNET_NETWORK,
    payer,
    amount: requirement.accepts[0].amount,
    extensions: {},
  };
}

async function postFacilitator(
  url: URL,
  body: unknown,
  timeoutMs: number,
  fetchImplementation: typeof fetch,
): Promise<Record<string, unknown>> {
  const response = await fetchImplementation(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(timeoutMs),
  });
  if (!response.ok) {
    throw new X402PaymentError(
      "facilitator_error",
      `facilitator returned HTTP ${response.status}`,
    );
  }
  const payload: unknown = await response.json();
  if (!isRecord(payload)) {
    throw new X402PaymentError(
      "facilitator_error",
      "facilitator returned an invalid response",
    );
  }
  return payload;
}

function parseResource(value: unknown): X402ResourceInfo {
  if (!isRecord(value)) {
    throw new X402PaymentError("invalid_payment", "resource must be an object");
  }
  const tags = value.tags;
  if (
    !Array.isArray(tags) ||
    tags.length !== 2 ||
    tags[0] !== "worldgraph" ||
    tags[1] !== "autonomy"
  ) {
    throw new X402PaymentError("invalid_payment", "resource tags are invalid");
  }
  const mimeType = readString(value, "mimeType");
  const serviceName = readString(value, "serviceName");
  if (mimeType !== "application/json" || serviceName !== "QVET Autonomy") {
    throw new X402PaymentError(
      "invalid_payment",
      "resource metadata is invalid",
    );
  }
  return {
    url: readString(value, "url"),
    description: readString(value, "description"),
    mimeType,
    serviceName,
    tags: ["worldgraph", "autonomy"],
  };
}

function parseRequirements(value: unknown): X402PaymentRequirements {
  if (!isRecord(value)) {
    throw new X402PaymentError(
      "invalid_payment",
      "accepted payment requirement must be an object",
    );
  }
  const scheme = readString(value, "scheme");
  const network = readString(value, "network");
  if (scheme !== "exact" || network !== X402_DEVNET_NETWORK) {
    throw new X402PaymentError(
      "invalid_payment",
      "only the exact Solana devnet scheme is supported",
    );
  }
  const maxTimeoutSeconds = value.maxTimeoutSeconds;
  if (!Number.isSafeInteger(maxTimeoutSeconds) || maxTimeoutSeconds !== 60) {
    throw new X402PaymentError("invalid_payment", "payment timeout is invalid");
  }
  if (!isRecord(value.extra)) {
    throw new X402PaymentError(
      "invalid_payment",
      "payment extra data is missing",
    );
  }
  const qvetSettlementMode = readOptionalString(
    value.extra,
    "qvetSettlementMode",
  );
  if (qvetSettlementMode !== null && qvetSettlementMode !== "mock") {
    throw new X402PaymentError(
      "invalid_payment",
      "payment settlement mode is invalid",
    );
  }
  const extra: X402PaymentRequirements["extra"] = {
    feePayer: address(readString(value.extra, "feePayer")),
    memo: readString(value.extra, "memo"),
    ...(qvetSettlementMode === "mock" ? { qvetSettlementMode: "mock" } : {}),
  };
  return {
    scheme,
    network,
    amount: readString(value, "amount"),
    asset: address(readString(value, "asset")),
    payTo: address(readString(value, "payTo")),
    maxTimeoutSeconds,
    extra,
  };
}

function decodeTransaction(transaction: string): Uint8Array {
  if (!/^[A-Za-z0-9+/]+={0,2}$/.test(transaction)) {
    throw new X402PaymentError(
      "invalid_transaction",
      "payment transaction is not valid base64",
    );
  }
  const decoded = Buffer.from(transaction, "base64");
  if (decoded.length === 0 || decoded.length > X402_MAX_TRANSACTION_BYTES) {
    throw new X402PaymentError(
      "invalid_transaction",
      "payment transaction size is outside the supported bounds",
    );
  }
  return decoded;
}

function mockTransaction(
  requirement: X402PaymentRequired,
  payer: Address,
): string {
  const digest = createHash("sha512")
    .update(
      JSON.stringify({
        payer,
        resource: requirement.resource,
        accepted: requirement.accepts[0],
      }),
    )
    .digest();
  return digest.toString("base64");
}

function normalizeResourceUrl(value: string): string {
  const url = new URL(value);
  url.hash = "";
  url.search = "";
  return url.toString();
}

function encodeBase58(bytes: Uint8Array): string {
  let value = BigInt(0);
  for (const byte of bytes) {
    value = value * BigInt(256) + BigInt(byte);
  }
  let result = "";
  while (value > BigInt(0)) {
    const remainder = Number(value % BigInt(58));
    result = `${BASE58_ALPHABET[remainder]}${result}`;
    value /= BigInt(58);
  }
  for (const byte of bytes) {
    if (byte !== 0) break;
    result = `1${result}`;
  }
  return result || "1";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readString(value: Record<string, unknown>, key: string): string {
  const member = value[key];
  if (typeof member !== "string" || member.length === 0) {
    throw new X402PaymentError("invalid_payment", `${key} must be a string`);
  }
  return member;
}

function readOptionalString(
  value: Record<string, unknown>,
  key: string,
): string | null {
  const member = value[key];
  if (member === undefined || member === null) return null;
  if (typeof member !== "string" || member.length === 0) {
    throw new X402PaymentError("invalid_payment", `${key} must be a string`);
  }
  return member;
}
