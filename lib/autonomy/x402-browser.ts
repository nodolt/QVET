export interface BrowserX402Requirement {
  readonly x402Version: 2;
  readonly resource: Readonly<{
    url: string;
    description: string;
    mimeType: string;
    serviceName: string;
    tags: readonly string[];
  }>;
  readonly accepts: readonly [
    Readonly<{
      scheme: string;
      network: string;
      amount: string;
      asset: string;
      payTo: string;
      maxTimeoutSeconds: number;
      extra: Readonly<Record<string, unknown>>;
    }>,
  ];
  readonly extensions: Readonly<Record<string, unknown>>;
}

export function decodeBrowserPaymentRequirement(
  encodedHeader: string,
): BrowserX402Requirement {
  const decodedText = atob(encodedHeader);
  const bytes = Uint8Array.from(decodedText, (character) =>
    character.charCodeAt(0),
  );
  const payload: unknown = JSON.parse(new TextDecoder().decode(bytes));
  if (!isRecord(payload) || payload.x402Version !== 2) {
    throw new TypeError("Payment requirement must use x402 version 2");
  }
  if (!isRecord(payload.resource)) {
    throw new TypeError("Payment requirement resource is missing");
  }
  const accepts = payload.accepts;
  if (!Array.isArray(accepts) || accepts.length !== 1) {
    throw new TypeError("Payment requirement must contain one payment option");
  }
  const accepted = accepts[0];
  if (!isRecord(accepted) || !isRecord(accepted.extra)) {
    throw new TypeError("Payment option is invalid");
  }
  const amount = requiredString(accepted.amount, "payment amount");
  if (!/^[0-9]+$/u.test(amount)) {
    throw new TypeError("Payment amount must use integer atomic units");
  }
  const tags = payload.resource.tags;
  if (!Array.isArray(tags) || !tags.every((tag) => typeof tag === "string")) {
    throw new TypeError("Payment resource tags are invalid");
  }
  const timeout = accepted.maxTimeoutSeconds;
  if (typeof timeout !== "number" || !Number.isSafeInteger(timeout)) {
    throw new TypeError("Payment timeout must be an integer");
  }
  return {
    x402Version: 2,
    resource: {
      url: requiredString(payload.resource.url, "resource URL"),
      description: requiredString(
        payload.resource.description,
        "resource description",
      ),
      mimeType: requiredString(payload.resource.mimeType, "resource MIME type"),
      serviceName: requiredString(
        payload.resource.serviceName,
        "resource service name",
      ),
      tags,
    },
    accepts: [
      {
        scheme: requiredString(accepted.scheme, "payment scheme"),
        network: requiredString(accepted.network, "payment network"),
        amount,
        asset: requiredString(accepted.asset, "payment asset"),
        payTo: requiredString(accepted.payTo, "payment recipient"),
        maxTimeoutSeconds: timeout,
        extra: accepted.extra,
      },
    ],
    extensions: isRecord(payload.extensions) ? payload.extensions : {},
  };
}

export async function createBrowserMockPaymentHeader(
  requirement: BrowserX402Requirement,
  payer: string,
): Promise<string> {
  if (requirement.accepts[0].extra.qvetSettlementMode !== "mock") {
    throw new Error("The route requires a wallet-signed Devnet payment");
  }
  const transactionInput = JSON.stringify({
    payer,
    resource: requirement.resource,
    accepted: requirement.accepts[0],
  });
  const digest = await crypto.subtle.digest(
    "SHA-512",
    new TextEncoder().encode(transactionInput),
  );
  const transaction = bytesToBase64(new Uint8Array(digest));
  return textToBase64(
    JSON.stringify({
      x402Version: 2,
      resource: requirement.resource,
      accepted: requirement.accepts[0],
      payload: { transaction },
      extensions: { qvet: { settlementMode: "mock", payer } },
    }),
  );
}

export function createBrowserMockPayer(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return bytesToBase58(bytes);
}

function textToBase64(value: string): string {
  return bytesToBase64(new TextEncoder().encode(value));
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function bytesToBase58(bytes: Uint8Array): string {
  const alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
  const digits: number[] = [0];
  for (const byte of bytes) {
    let carry = byte;
    for (let index = 0; index < digits.length; index += 1) {
      carry += digits[index] * 256;
      digits[index] = carry % 58;
      carry = Math.floor(carry / 58);
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = Math.floor(carry / 58);
    }
  }
  let leadingZeroCount = 0;
  while (leadingZeroCount < bytes.length && bytes[leadingZeroCount] === 0) {
    leadingZeroCount += 1;
  }
  const encoded = digits
    .reverse()
    .map((digit) => alphabet[digit])
    .join("");
  const prefix = "1".repeat(leadingZeroCount);
  return leadingZeroCount === bytes.length ? prefix : prefix + encoded;
}

function requiredString(value: unknown, label: string): string {
  if (typeof value !== "string" || value.length === 0) {
    throw new TypeError(`${label} must be a non-empty string`);
  }
  return value;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
