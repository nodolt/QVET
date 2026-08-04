import { canonicalJson } from "./canonical.ts";

export interface StateRootVerification {
  verified: boolean;
  computedRoot: string;
  expectedRoot: string;
}

function bytesToHex(bytes: Uint8Array): string {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join(
    "",
  );
}

export async function verifyStateRoot(
  statePayload: Record<string, unknown>,
  expectedRoot: string,
): Promise<StateRootVerification> {
  if (!/^[0-9a-f]{64}$/.test(expectedRoot)) {
    throw new TypeError(
      "expectedRoot must be a lowercase 32-byte hexadecimal digest",
    );
  }
  const encoded = new TextEncoder().encode(canonicalJson(statePayload));
  const digest = await globalThis.crypto.subtle.digest("SHA-256", encoded);
  const computedRoot = bytesToHex(new Uint8Array(digest));
  return {
    verified: computedRoot === expectedRoot,
    computedRoot,
    expectedRoot,
  };
}
