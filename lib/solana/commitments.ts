import { createHash } from "node:crypto";

import type {
  CorridorActionPlanPayload,
  EpochTelemetryPayload,
  NormalizedTrafficStatePayload,
} from "./types.ts";

export function canonicalJson(data: unknown): string {
  if (data === null || typeof data !== "object") {
    return JSON.stringify(data);
  }

  if (Array.isArray(data)) {
    return `[${data.map((item) => canonicalJson(item)).join(",")}]`;
  }

  const entries = Object.entries(data as Record<string, unknown>).sort(
    ([a], [b]) => (a < b ? -1 : a > b ? 1 : 0),
  );

  const formatted = entries.map(
    ([key, value]) => `${JSON.stringify(key)}:${canonicalJson(value)}`,
  );

  return `{${formatted.join(",")}}`;
}

export function computeSha256Digest(data: string | Uint8Array): Uint8Array {
  const hash = createHash("sha256");
  hash.update(data);
  return new Uint8Array(hash.digest());
}

export function computeStateRoot(
  state: NormalizedTrafficStatePayload,
): Uint8Array {
  const canonical = canonicalJson(state);
  return computeSha256Digest(canonical);
}

export function computeActionDigest(
  action: CorridorActionPlanPayload,
): Uint8Array {
  const canonical = canonicalJson(action);
  return computeSha256Digest(canonical);
}

export function computeTelemetryDigest(
  telemetry: EpochTelemetryPayload,
): Uint8Array {
  const canonical = canonicalJson(telemetry);
  return computeSha256Digest(canonical);
}

export function bytesToHex(bytes: Uint8Array): string {
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}
