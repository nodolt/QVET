import { AUTONOMY_SESSION_START_NS } from "./demo-data.ts";

const USDC_ATOMIC_SCALE = BigInt(1_000_000);

export function toAtomicBigInt(amountAtomic: number | bigint): bigint {
  if (typeof amountAtomic === "bigint") {
    if (amountAtomic < BigInt(0)) {
      throw new RangeError("atomic USDC amount must be non-negative");
    }
    return amountAtomic;
  }
  if (!Number.isSafeInteger(amountAtomic) || amountAtomic < 0) {
    throw new RangeError(
      "atomic USDC amount must be a non-negative safe integer",
    );
  }
  return BigInt(amountAtomic);
}

export function formatUsdcAtomic(
  amountAtomic: number | bigint,
  fractionDigits = 2,
): string {
  if (
    !Number.isInteger(fractionDigits) ||
    fractionDigits < 0 ||
    fractionDigits > 6
  ) {
    throw new RangeError("USDC fraction digits must be within [0, 6]");
  }
  const amount = toAtomicBigInt(amountAtomic);
  const whole = amount / USDC_ATOMIC_SCALE;
  if (fractionDigits === 0) {
    return whole.toString();
  }
  const fraction = (amount % USDC_ATOMIC_SCALE)
    .toString()
    .padStart(6, "0")
    .slice(0, fractionDigits);
  return `${whole.toString()}.${fraction}`;
}

export function sessionSecondsFromNs(timestampNs: number): number {
  return (timestampNs - AUTONOMY_SESSION_START_NS) / 1_000_000_000;
}
