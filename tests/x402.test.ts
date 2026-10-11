import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { address } from "@solana/kit";

import {
  createBrowserMockPaymentHeader,
  decodeBrowserPaymentRequirement,
} from "../lib/autonomy/x402-browser.ts";
import {
  createMockPaymentSignatureHeader,
  createPaymentRequired,
  encodeX402Header,
  getX402Config,
  parseAtomicPrice,
  SignatureReplayCache,
  verifyAndSettleX402Payment,
  X402_DEVNET_NETWORK,
  X402_MAX_PRICE_ATOMIC,
  X402PaymentError,
} from "../lib/autonomy/x402.ts";

const TILE_ID = "tile:enu:41.715100:44.827100";
const RESOURCE_URL =
  "http://127.0.0.1:3000/api/autonomy/v1/world/tiles/tile%3Aenu%3A41.715100%3A44.827100";
const PAYER = address("7oC6fUPzwx7ESSwFYFLQLnqWcodRZra1zVkJwqi2sBdw");

describe("QVET x402 V2 WorldGraph payment gate", () => {
  it("advertises an exact atomic USDC challenge using V2 headers", () => {
    const config = getX402Config({ QVET_X402_MODE: "mock" });
    const challenge = createPaymentRequired(RESOURCE_URL, TILE_ID, config);
    const encoded = encodeX402Header(challenge);
    const decoded: unknown = JSON.parse(
      Buffer.from(encoded, "base64").toString("utf8"),
    );

    assert.deepEqual(decoded, challenge);
    assert.equal(challenge.x402Version, 2);
    assert.equal(challenge.accepts[0].scheme, "exact");
    assert.equal(challenge.accepts[0].network, X402_DEVNET_NETWORK);
    assert.equal(challenge.accepts[0].amount, "10000");
    assert.equal(challenge.accepts[0].extra.qvetSettlementMode, "mock");
  });

  it("rejects non-integer, zero, and excessive atomic prices", () => {
    assert.throws(() => parseAtomicPrice("1.5"), RangeError);
    assert.throws(() => parseAtomicPrice("0"), RangeError);
    assert.throws(
      () => parseAtomicPrice((X402_MAX_PRICE_ATOMIC + BigInt(1)).toString()),
      RangeError,
    );
    assert.equal(parseAtomicPrice("10000"), BigInt(10_000));
  });

  it("settles a deterministic mock signature once and rejects replay", async () => {
    const config = getX402Config({ QVET_X402_MODE: "mock" });
    const challenge = createPaymentRequired(RESOURCE_URL, TILE_ID, config);
    const paymentHeader = createMockPaymentSignatureHeader(challenge, PAYER);
    const replayCache = new SignatureReplayCache();
    const settlement = await verifyAndSettleX402Payment(
      paymentHeader,
      challenge,
      config,
      { replayCache, nowMs: 1_000 },
    );

    assert.equal(settlement.success, true);
    assert.equal(settlement.network, X402_DEVNET_NETWORK);
    assert.equal(settlement.amount, challenge.accepts[0].amount);
    assert.equal(settlement.payer, PAYER);
    assert.match(settlement.transaction, /^[1-9A-HJ-NP-Za-km-z]+$/);

    await assert.rejects(
      verifyAndSettleX402Payment(paymentHeader, challenge, config, {
        replayCache,
        nowMs: 1_001,
      }),
      (error: unknown) =>
        error instanceof X402PaymentError &&
        error.code === "duplicate_settlement",
    );
  });

  it("settles the browser machine-consumer payment header", async () => {
    const config = getX402Config({ QVET_X402_MODE: "mock" });
    const challenge = createPaymentRequired(RESOURCE_URL, TILE_ID, config);
    const browserRequirement = decodeBrowserPaymentRequirement(
      encodeX402Header(challenge),
    );
    const paymentHeader = await createBrowserMockPaymentHeader(
      browserRequirement,
      PAYER,
    );
    const settlement = await verifyAndSettleX402Payment(
      paymentHeader,
      challenge,
      config,
      { replayCache: new SignatureReplayCache(), nowMs: 1_000 },
    );

    assert.equal(settlement.success, true);
    assert.equal(settlement.amount, "10000");
    assert.equal(settlement.payer, PAYER);
  });

  it("rejects payment payloads created for a different atomic price", async () => {
    const originalConfig = getX402Config({ QVET_X402_MODE: "mock" });
    const changedConfig = getX402Config({
      QVET_X402_MODE: "mock",
      QVET_X402_PRICE_ATOMIC: "20000",
    });
    const original = createPaymentRequired(
      RESOURCE_URL,
      TILE_ID,
      originalConfig,
    );
    const changed = createPaymentRequired(RESOURCE_URL, TILE_ID, changedConfig);
    const paymentHeader = createMockPaymentSignatureHeader(original, PAYER);

    await assert.rejects(
      verifyAndSettleX402Payment(paymentHeader, changed, changedConfig, {
        replayCache: new SignatureReplayCache(),
        nowMs: 1_000,
      }),
      (error: unknown) =>
        error instanceof X402PaymentError &&
        error.code === "payment_requirement_mismatch",
    );
  });

  it("uses the typed verify and settle facilitator flow in devnet mode", async () => {
    const config = getX402Config({
      QVET_X402_MODE: "devnet",
      QVET_X402_FACILITATOR_URL: "https://facilitator.invalid",
    });
    const challenge = createPaymentRequired(RESOURCE_URL, TILE_ID, config);
    const paymentHeader = createMockPaymentSignatureHeader(challenge, PAYER);
    const calledPaths: string[] = [];
    const facilitatorFetch = async (
      input: string | URL | Request,
      init?: RequestInit,
    ): Promise<Response> => {
      assert.equal(init?.method, "POST");
      assert.equal(typeof init?.body, "string");
      const url = new URL(
        typeof input === "string"
          ? input
          : input instanceof URL
            ? input.toString()
            : input.url,
      );
      calledPaths.push(url.pathname);
      if (url.pathname === "/verify") {
        return Response.json({ isValid: true, payer: PAYER });
      }
      return Response.json({
        success: true,
        payer: PAYER,
        transaction:
          "3K6LDk7t5N9pA2rV8sY4uB1cF7gH9jM2qW5xZ8eT4vC6nP3dR7kL1aS9fG2hJ5mQ8wX4yU6iE3oN7bV2cD9pA1r",
        network: X402_DEVNET_NETWORK,
        amount: challenge.accepts[0].amount,
      });
    };

    const settlement = await verifyAndSettleX402Payment(
      paymentHeader,
      challenge,
      config,
      {
        replayCache: new SignatureReplayCache(),
        nowMs: 1_000,
        fetchImplementation: facilitatorFetch,
      },
    );

    assert.deepEqual(calledPaths, ["/verify", "/settle"]);
    assert.equal(settlement.success, true);
    assert.equal(settlement.amount, "10000");
    assert.equal(settlement.payer, PAYER);
  });
});
