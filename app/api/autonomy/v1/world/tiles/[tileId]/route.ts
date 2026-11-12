import { WORLD_TILE } from "@/lib/autonomy/demo-data";
import {
  createPaymentRequired,
  encodeX402Header,
  getFixtureX402Config,
  verifyAndSettleX402Payment,
  X402PaymentError,
  type X402PaymentRequired,
} from "@/lib/autonomy/x402";

interface RouteContext {
  readonly params: Promise<{ readonly tileId: string }>;
}

export async function GET(
  request: Request,
  context: RouteContext,
): Promise<Response> {
  const { tileId } = await context.params;
  if (tileId !== WORLD_TILE.tile_id) {
    return Response.json(
      {
        error: {
          code: "TILE_NOT_FOUND",
          message: "WorldGraph tile was not found",
        },
      },
      { status: 404 },
    );
  }

  let requirement: X402PaymentRequired;
  let config: ReturnType<typeof getFixtureX402Config>;
  try {
    config = getFixtureX402Config();
    requirement = createPaymentRequired(request.url, tileId, config);
  } catch {
    return Response.json(
      {
        error: {
          code: "PAYMENT_CONFIGURATION_ERROR",
          message: "The paid WorldGraph route is not configured",
        },
      },
      { status: 503 },
    );
  }

  const paymentSignature = request.headers.get("PAYMENT-SIGNATURE");
  if (paymentSignature === null) {
    return paymentRequiredResponse(requirement);
  }

  try {
    const settlement = await verifyAndSettleX402Payment(
      paymentSignature,
      requirement,
      config,
    );
    return Response.json(WORLD_TILE, {
      headers: {
        "cache-control": "private, no-store",
        "PAYMENT-RESPONSE": encodeX402Header(settlement),
        "x-payment-settlement-signature": settlement.transaction,
      },
    });
  } catch (error: unknown) {
    const code =
      error instanceof X402PaymentError ? error.code : "settlement_failed";
    return paymentRequiredResponse(
      createPaymentRequired(request.url, tileId, config, code),
    );
  }
}

function paymentRequiredResponse(requirement: X402PaymentRequired): Response {
  return Response.json(requirement, {
    status: 402,
    headers: {
      "cache-control": "private, no-store",
      "PAYMENT-REQUIRED": encodeX402Header(requirement),
    },
  });
}
