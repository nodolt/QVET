"use client";

import { address } from "@solana/kit";
import { useEffect, useState } from "react";

import { formatUsdcAtomic } from "@/lib/autonomy/format";
import {
  createAutonomyMarketplaceSession,
  executeSettlement,
  type AutonomyMarketplaceSession,
} from "@/lib/autonomy/settlement";
import {
  dispatchMarketplaceSettlement,
  prepareMarketplaceSettlement,
  type PreparedMarketplaceSettlement,
} from "@/lib/solana/marketplace";
import {
  qvetWalletClient,
  useQvetWalletState,
} from "@/lib/solana/browser-wallet";

import type { DemoBundle } from "./types";

export type DemoState =
  | "BASELINE"
  | "MISSION_FUNDED"
  | "REPLAYING"
  | "WORLD_UPDATED"
  | "REWARD_QUOTED"
  | "SETTLED";

interface DemoMissionRailProps {
  bundle: DemoBundle;
  state: DemoState;
  onFund: () => void;
  onSettled: () => void;
}

type ClusterMode = "mock" | "devnet";
const CLUSTER_MODES: readonly ClusterMode[] = ["mock", "devnet"];

export function DemoMissionRail({
  bundle,
  state,
  onFund,
  onSettled,
}: DemoMissionRailProps) {
  const wallet = useQvetWalletState();
  const [mode, setMode] = useState<ClusterMode>("mock");
  const [session, setSession] = useState<AutonomyMarketplaceSession | null>(
    null,
  );
  const [prepared, setPrepared] =
    useState<PreparedMarketplaceSettlement | null>(null);
  const [signature, setSignature] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    createAutonomyMarketplaceSession({
      campaignId: bundle.mission_and_reward.mission.campaign_id,
      budgetAtomic: BigInt(bundle.mission_and_reward.mission.budget_atomic),
      maxBountyAtomic: BigInt(
        bundle.mission_and_reward.mission.max_bounty_atomic,
      ),
      quoteId: bundle.mission_and_reward.reward_quote.reward_quote_id,
    })
      .then(setSession)
      .catch((error: unknown) => {
        setStatus(
          error instanceof Error
            ? error.message
            : "Marketplace model failed to initialize",
        );
      });
  }, [bundle]);

  const connectWallet = async (walletIndex: number) => {
    setStatus(null);
    try {
      await qvetWalletClient.wallet.connect(wallet.wallets[walletIndex]);
    } catch (error: unknown) {
      setStatus(
        error instanceof Error ? error.message : "Wallet connection failed",
      );
    }
  };

  const settleMock = () => {
    if (!session) return;
    const result = executeSettlement(
      session,
      bundle.mission_and_reward.reward_quote.reward_quote_id,
      BigInt(bundle.mission_and_reward.reward_quote.amount_atomic),
    );
    if (!result.success) {
      setStatus(
        `Claim rejected: ${result.error ?? "claim PDA already exists"}`,
      );
      return;
    }
    setSignature(result.receipt?.transaction_signature ?? null);
    setStatus(
      "Mock program confirmed one escrow transfer and created the claim PDA.",
    );
    onSettled();
  };

  const prepareDevnet = async () => {
    const connection = wallet.connected;
    if (!connection?.signer) {
      setStatus(
        "Connect Phantom or Solflare before preparing a Devnet settlement.",
      );
      return;
    }
    const sponsor = process.env.NEXT_PUBLIC_QVET_MARKETPLACE_SPONSOR;
    const mint = process.env.NEXT_PUBLIC_QVET_MARKETPLACE_MINT;
    const contributor = process.env.NEXT_PUBLIC_QVET_MARKETPLACE_CONTRIBUTOR;
    const contributorToken =
      process.env.NEXT_PUBLIC_QVET_MARKETPLACE_CONTRIBUTOR_TOKEN;
    const treasuryToken =
      process.env.NEXT_PUBLIC_QVET_MARKETPLACE_TREASURY_TOKEN;
    if (
      !sponsor ||
      !mint ||
      !contributor ||
      !contributorToken ||
      !treasuryToken
    ) {
      setStatus(
        "Devnet settlement account addresses are not configured for this build.",
      );
      return;
    }
    try {
      const transaction = await prepareMarketplaceSettlement({
        signer: connection.signer,
        sponsor: address(sponsor),
        campaignId: bundle.mission_and_reward.mission.campaign_id,
        mint: address(mint),
        contributor: address(contributor),
        contributorTokenAccount: address(contributorToken),
        treasuryTokenAccount: address(treasuryToken),
        quoteId: bundle.mission_and_reward.reward_quote.reward_quote_id,
        amountAtomic: BigInt(
          bundle.mission_and_reward.reward_quote.amount_atomic,
        ),
        expiresAtUnixSeconds: BigInt(
          Math.floor(
            bundle.mission_and_reward.reward_quote.expires_at_ns /
              1_000_000_000,
          ),
        ),
      });
      setPrepared(transaction);
      setStatus(
        "Review the transaction summary, then confirm it in your wallet.",
      );
    } catch (error: unknown) {
      setStatus(
        error instanceof Error
          ? error.message
          : "Devnet transaction preparation failed",
      );
    }
  };

  const sendDevnet = async () => {
    if (!prepared) return;
    setBusy(true);
    try {
      const confirmed = await dispatchMarketplaceSettlement(prepared);
      setSignature(confirmed.signature);
      setStatus(
        `Devnet settlement confirmed in slot ${confirmed.slot.toString()}.`,
      );
      onSettled();
    } catch (error: unknown) {
      setStatus(
        error instanceof Error ? error.message : "Devnet settlement failed",
      );
    } finally {
      setBusy(false);
    }
  };

  const reward = bundle.mission_and_reward;
  const canSettle = state === "REWARD_QUOTED" || state === "SETTLED";
  return (
    <aside className="autonomy-demo__rail" aria-labelledby="demo-mission-title">
      <div className="autonomy-demo__rail-head">
        <span>MISSION / SETTLEMENT</span>
        <strong>{state.replaceAll("_", " ")}</strong>
      </div>
      <div
        className="autonomy-demo__cluster-toggle"
        aria-label="Settlement cluster"
      >
        {CLUSTER_MODES.map((cluster) => (
          <button
            type="button"
            key={cluster}
            className={mode === cluster ? "is-active" : undefined}
            onClick={() => {
              setMode(cluster);
              setPrepared(null);
              setSignature(null);
              setStatus(null);
            }}
            aria-pressed={mode === cluster}
          >
            {cluster}
          </button>
        ))}
      </div>
      <dl className="autonomy-demo__ledger">
        <div>
          <dt>Campaign escrow</dt>
          <dd>{formatUsdcAtomic(reward.mission.budget_atomic)} USDC</dd>
        </div>
        <div>
          <dt>WorldGraph</dt>
          <dd>
            v
            {state === "BASELINE" ||
            state === "MISSION_FUNDED" ||
            state === "REPLAYING"
              ? bundle.world_before.version
              : bundle.world_after.version}
          </dd>
        </div>
        <div>
          <dt>Freshness</dt>
          <dd>
            {Math.round(
              (state === "BASELINE" ||
              state === "MISSION_FUNDED" ||
              state === "REPLAYING"
                ? bundle.target_h3_cell.baseline_freshness
                : bundle.target_h3_cell.refreshed_freshness) * 100,
            )}
            %
          </dd>
        </div>
        <div>
          <dt>Gross quote</dt>
          <dd>
            {canSettle
              ? `${formatUsdcAtomic(reward.reward_quote.amount_atomic)} USDC`
              : "Pending replay"}
          </dd>
        </div>
        <div>
          <dt>Contributor / fee</dt>
          <dd>
            {formatUsdcAtomic(reward.fee_breakdown.contributor_payout_atomic)} /{" "}
            {formatUsdcAtomic(reward.fee_breakdown.treasury_fee_atomic)}
          </dd>
        </div>
      </dl>

      {state === "BASELINE" && (
        <button
          type="button"
          className="autonomy-demo__primary"
          onClick={onFund}
        >
          Fund Mission Escrow
        </button>
      )}

      {mode === "devnet" && (
        <div className="autonomy-demo__wallets">
          {wallet.connected ? (
            <code>{wallet.connected.account.address}</code>
          ) : wallet.wallets.length ? (
            wallet.wallets.map((available, index) => (
              <button
                type="button"
                key={available.name}
                onClick={() => connectWallet(index)}
              >
                Connect {available.name}
              </button>
            ))
          ) : (
            <small>
              Install Phantom or Solflare to sign Devnet transactions.
            </small>
          )}
        </div>
      )}

      {canSettle && state !== "SETTLED" && mode === "mock" && (
        <button
          type="button"
          className="autonomy-demo__primary"
          onClick={settleMock}
        >
          Settle Reward
        </button>
      )}
      {canSettle && state !== "SETTLED" && mode === "devnet" && !prepared && (
        <button
          type="button"
          className="autonomy-demo__primary"
          onClick={prepareDevnet}
        >
          Review Devnet Settlement
        </button>
      )}
      {prepared && state !== "SETTLED" && (
        <>
          <ul className="autonomy-demo__tx-summary">
            {prepared.summary.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <button
            type="button"
            className="autonomy-demo__primary"
            disabled={busy}
            onClick={sendDevnet}
          >
            {busy ? "Awaiting confirmation..." : "Confirm Devnet Settlement"}
          </button>
        </>
      )}
      {state === "SETTLED" && (
        <button
          type="button"
          onClick={mode === "mock" ? settleMock : sendDevnet}
        >
          Attempt Duplicate Claim
        </button>
      )}
      {signature && mode === "devnet" && (
        <a
          href={`https://explorer.solana.com/tx/${signature}?cluster=devnet`}
          target="_blank"
          rel="noreferrer"
        >
          View transaction in Solana Explorer
        </a>
      )}
      {signature && (
        <code className="autonomy-demo__signature">{signature}</code>
      )}
      {status && (
        <p className="autonomy-demo__status" aria-live="polite">
          {status}
        </p>
      )}
      <p className="autonomy-demo__offchain">
        MCAP, radar returns, and WorldGraph data remain off-chain. Only escrow
        and claim state settle on Solana.
      </p>
    </aside>
  );
}
