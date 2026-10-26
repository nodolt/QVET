"use client";

import { useEffect, useState } from "react";

import {
  MAPPING_MISSION,
  REWARD_QUOTE,
  type SettlementReceiptV1,
} from "@/lib/autonomy/demo-data";
import { formatUsdcAtomic } from "@/lib/autonomy/format";
import {
  createAutonomyMarketplaceSession,
  executeSettlement,
  MARKETPLACE_FEE_BPS,
  type AutonomyMarketplaceSession,
} from "@/lib/autonomy/settlement";

export function SolanaSettlementConsole() {
  const [session, setSession] = useState<AutonomyMarketplaceSession | null>(
    null,
  );
  const [initializationError, setInitializationError] = useState<string | null>(
    null,
  );
  const [isSettling, setIsSettling] = useState(false);
  const [receipt, setReceipt] = useState<SettlementReceiptV1 | null>(null);
  const [settleError, setSettleError] = useState<string | null>(null);
  const [hasSettled, setHasSettled] = useState(false);
  const [vaultBalanceAtomic, setVaultBalanceAtomic] = useState(
    BigInt(MAPPING_MISSION.budget_atomic),
  );
  const [contributorBalanceAtomic, setContributorBalanceAtomic] = useState(
    BigInt(0),
  );
  const [treasuryBalanceAtomic, setTreasuryBalanceAtomic] = useState(BigInt(0));
  const [lastFeeAtomic, setLastFeeAtomic] = useState(BigInt(0));
  const [lastPayoutAtomic, setLastPayoutAtomic] = useState(BigInt(0));

  useEffect(() => {
    let isCurrent = true;
    createAutonomyMarketplaceSession({
      campaignId: MAPPING_MISSION.campaign_id,
      budgetAtomic: BigInt(MAPPING_MISSION.budget_atomic),
      maxBountyAtomic: BigInt(MAPPING_MISSION.max_bounty_atomic),
      quoteId: REWARD_QUOTE.reward_quote_id,
    })
      .then((marketplaceSession) => {
        if (isCurrent) {
          setSession(marketplaceSession);
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setInitializationError(
            error instanceof Error
              ? error.message
              : "Marketplace initialization failed",
          );
        }
      });
    return () => {
      isCurrent = false;
    };
  }, []);

  const handleSettle = async () => {
    if (!session) {
      return;
    }
    setIsSettling(true);
    setSettleError(null);

    const result = await executeSettlement(session, {
      quoteId: REWARD_QUOTE.reward_quote_id,
      contributionId: REWARD_QUOTE.contribution_id,
      missionId: REWARD_QUOTE.mission_id,
      amountAtomic: BigInt(REWARD_QUOTE.amount_atomic),
      createdAtNs: REWARD_QUOTE.created_at_ns,
      expiresAtNs: REWARD_QUOTE.expires_at_ns,
    });
    if (result.success && result.receipt) {
      setReceipt(result.receipt);
      setHasSettled(true);
      setVaultBalanceAtomic(result.remainingVaultAtomic);
      setContributorBalanceAtomic(result.contributorBalanceAtomic);
      setTreasuryBalanceAtomic(result.treasuryBalanceAtomic);
      setLastFeeAtomic(result.protocolFeeAtomic);
      setLastPayoutAtomic(result.contributorPayoutAtomic);
    } else {
      setSettleError(result.error ?? "Settlement failed");
    }
    setIsSettling(false);
  };

  const isInitializing = session === null && initializationError === null;

  return (
    <section
      className="autonomy-panel"
      id="settlement"
      aria-labelledby="settlement-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 06 / 06</span>
          <h2 id="settlement-heading" className="autonomy-panel__title">
            Solana Marketplace Settlement &amp; Escrow Vaults
          </h2>
        </div>
        <div className="autonomy-status-badge">
          <span className="mono-label">EXECUTION MODE</span>
          <strong>Deterministic Local Program Model</strong>
        </div>
      </div>

      <p className="autonomy-panel__lede">
        This local replay uses the same PDA seeds, campaign caps, integer USDC
        accounting, protocol fee rule, and reward-claim collision guard as the
        qvet_marketplace Anchor 0.30.1 program. Sensor sessions and WorldGraph
        data remain off-chain.
      </p>

      <div className="autonomy-pda-grid" aria-label="Marketplace PDA registry">
        <div className="autonomy-pda-card">
          <span className="mono-label">PROGRAM ID</span>
          <code>{session?.derivedPdas.programId ?? "Loading program..."}</code>
        </div>
        <div className="autonomy-pda-card">
          <span className="mono-label">CONFIG PDA [marketplace_config]</span>
          <code>{session?.derivedPdas.configPda ?? "Deriving PDA..."}</code>
        </div>
        <div className="autonomy-pda-card">
          <span className="mono-label">
            CAMPAIGN PDA [campaign, sponsor, id]
          </span>
          <code>{session?.derivedPdas.campaignPda ?? "Deriving PDA..."}</code>
        </div>
        <div className="autonomy-pda-card">
          <span className="mono-label">CAMPAIGN VAULT ATA</span>
          <code>{session?.derivedPdas.vaultPda ?? "Deriving PDA..."}</code>
        </div>
        <div className="autonomy-pda-card">
          <span className="mono-label">CLAIM PDA [claim, campaign, quote]</span>
          <code>{session?.derivedPdas.claimPda ?? "Deriving PDA..."}</code>
        </div>
      </div>

      <div className="autonomy-settlement-stage">
        <div className="autonomy-settlement-balances">
          <div className="autonomy-balance-item">
            <span className="mono-label">CAMPAIGN VAULT ESCROW</span>
            <strong>{formatUsdcAtomic(vaultBalanceAtomic)} USDC</strong>
            <small>Campaign-owned associated token account</small>
          </div>
          <div className="autonomy-balance-item">
            <span className="mono-label">CONTRIBUTOR RECEIPT</span>
            <strong className="text-nominal">
              {formatUsdcAtomic(contributorBalanceAtomic)} USDC
            </strong>
            <small>
              Last net payout: {formatUsdcAtomic(lastPayoutAtomic)} USDC
            </small>
          </div>
          <div className="autonomy-balance-item">
            <span className="mono-label">PROTOCOL TREASURY</span>
            <strong>{formatUsdcAtomic(treasuryBalanceAtomic)} USDC</strong>
            <small>
              Last fee: {formatUsdcAtomic(lastFeeAtomic)} USDC (fee_bps ={" "}
              {MARKETPLACE_FEE_BPS})
            </small>
          </div>
        </div>

        <div className="autonomy-settlement-action-area" aria-live="polite">
          <button
            type="button"
            className="autonomy-settle-btn"
            disabled={
              isInitializing || isSettling || initializationError !== null
            }
            onClick={handleSettle}
          >
            {isInitializing
              ? "Deriving Marketplace Accounts..."
              : isSettling
                ? "Applying Settlement..."
                : hasSettled
                  ? "Attempt Duplicate Claim (Verify Replay Guard)"
                  : `Run Local Escrow Settlement (${formatUsdcAtomic(
                      REWARD_QUOTE.amount_atomic,
                    )} USDC gross)`}
          </button>

          {initializationError && (
            <div
              className="autonomy-alert autonomy-alert--critical"
              role="alert"
            >
              <strong>Marketplace initialization failed:</strong>{" "}
              {initializationError}
            </div>
          )}

          {settleError && (
            <div
              className="autonomy-alert autonomy-alert--critical"
              role="alert"
            >
              <strong>Settlement rejected:</strong> {settleError}
              <br />
              <small>
                A repeated quote resolves to the existing claim PDA, so the
                model refuses a second transfer.
              </small>
            </div>
          )}

          {hasSettled && !settleError && (
            <div
              className="autonomy-alert autonomy-alert--nominal"
              role="status"
            >
              <strong>Local settlement confirmed:</strong> the gross quote was
              debited once, the contributor received the net amount, and the
              protocol fee reached treasury.
            </div>
          )}
        </div>
      </div>

      {receipt && (
        <div className="autonomy-receipt-card">
          <div className="autonomy-receipt-header">
            <span className="mono-label">
              FIXTURE RECEIPT (SettlementReceiptV1)
            </span>
            <span className="autonomy-badge autonomy-badge--nominal">
              {receipt.confirmation_status}
            </span>
          </div>

          <dl className="autonomy-receipt-details">
            <div>
              <dt className="mono-label">TRANSACTION SIGNATURE</dt>
              <dd>
                <code>{receipt.transaction_signature ?? "Not submitted"}</code>
              </dd>
            </div>
            <div>
              <dt className="mono-label">IDEMPOTENCY / CLAIM KEY</dt>
              <dd>
                <code>{receipt.idempotency_key}</code>
              </dd>
            </div>
            <div>
              <dt className="mono-label">RECIPIENT CONTRIBUTOR</dt>
              <dd>
                <code>{receipt.recipient}</code>
              </dd>
            </div>
            <div>
              <dt className="mono-label">APPROVED GROSS AMOUNT</dt>
              <dd>
                <strong>{formatUsdcAtomic(receipt.amount_atomic)} USDC</strong>{" "}
                ({receipt.amount_atomic.toLocaleString()} atomic)
              </dd>
            </div>
            <div>
              <dt className="mono-label">MOCK CLUSTER SLOT</dt>
              <dd>
                {receipt.slot === null || receipt.slot === undefined
                  ? "Pending"
                  : `Slot #${receipt.slot.toLocaleString()}`}
              </dd>
            </div>
            <div>
              <dt className="mono-label">TARGET NETWORK</dt>
              <dd>{receipt.network}</dd>
            </div>
          </dl>
        </div>
      )}
    </section>
  );
}
