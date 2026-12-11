import { assertIsSignature } from "@solana/kit";

export interface SettlementJournal {
  read(): string | null;
  write(value: string): void;
}

type SignatureStatus =
  | { readonly state: "unknown" | "submitted" }
  | {
      readonly state: "confirmed" | "finalized" | "failed";
      readonly slot: bigint;
    };

export type SettlementSubmission = SignatureStatus & {
  readonly signature: string | null;
};

const UNSIGNED_OUTCOME = "signature-unavailable";

/** Record the broadcast boundary before sending. Never sign a replacement on a missing reply. */
export async function runSettlementAttempt(
  journal: SettlementJournal,
  submit: (remember: (signature: string | null) => void) => Promise<void>,
  status: (signature: string) => Promise<SignatureStatus>,
): Promise<SettlementSubmission> {
  let attempt = journal.read();
  if (attempt === null) {
    try {
      await submit((signature) => {
        if (signature !== null) assertIsSignature(signature);
        const entry = signature ?? UNSIGNED_OUTCOME;
        journal.write(entry);
        attempt = entry;
      });
    } catch (error: unknown) {
      if (attempt === null) throw error;
    }
  }
  if (attempt === UNSIGNED_OUTCOME) {
    return { state: "unknown", signature: null };
  }
  if (attempt === null) throw new Error("Settlement ended before submission");
  assertIsSignature(attempt);
  try {
    return { ...(await status(attempt)), signature: attempt };
  } catch {
    // The persisted attempt remains authoritative when the RPC is unavailable.
    return { state: "unknown", signature: attempt };
  }
}
