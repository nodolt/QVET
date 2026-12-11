"use client";

import { address } from "@solana/kit";
import Image from "next/image";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatUsdcAtomic, parseUsdcAtomic } from "@/lib/autonomy/format";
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

import {
  coverageUrgencyScore,
  quoteCoverageCell,
  quoteCoverageSelection,
} from "./campaign-pricing";
import {
  connectFundingWallet,
  FUNDING_WALLETS,
  type FundingWallet,
} from "./funding-wallets";
import {
  CITY_EARNING_ZONES,
  coverageZoneDescriptor,
  coverageZoneLabel,
  type CoverageZone,
} from "./driver-data";
import type { DemoBundle } from "./types";

export type DemoState =
  | "BASELINE"
  | "MISSION_FUNDED"
  | "REPLAYING"
  | "WORLD_UPDATED"
  | "REWARD_QUOTED"
  | "SETTLED";

export type FundingMethod = "direct" | FundingWallet;

interface DemoMissionRailProps {
  bundle: DemoBundle;
  state: DemoState;
  showPlanner: boolean;
  selectedCells: ReadonlySet<string>;
  funding: FundingMethod | null;
  onFundingChange: (method: FundingMethod | null) => void;
  onToggleCell: (cell: string) => void;
  onSelectCells: (cells: ReadonlySet<string>) => void;
  onFund: () => void;
  onSettled: () => void;
}

type ClusterMode = "demo" | "devnet";
const CLUSTER_MODES: readonly { value: ClusterMode; label: string }[] = [
  { value: "demo", label: "Demo escrow" },
  { value: "devnet", label: "Solana" },
];

const DEVNET_CONFIGURED = Boolean(
  process.env.NEXT_PUBLIC_QVET_DEVNET_DEMO === "enabled" &&
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_SPONSOR &&
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_MINT &&
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_CONTRIBUTOR &&
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_CONTRIBUTOR_TOKEN &&
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_TREASURY_TOKEN,
);

const PRIORITY_LAYER_FRACTIONS = [
  0.0025, 0.0075, 0.015, 0.03, 0.06, 0.12, 0.2, 0.3, 0.45, 0.62, 0.8, 1,
] as const;

const STATE_LABELS: Readonly<Record<DemoState, string>> = {
  BASELINE: "Ready to fund",
  MISSION_FUNDED: "Coverage funded",
  REPLAYING: "Capture replaying",
  WORLD_UPDATED: "WorldGraph updated",
  REWARD_QUOTED: "Reward ready",
  SETTLED: "Settlement complete",
};

const STATE_GUIDANCE: Readonly<Record<DemoState, string>> = {
  BASELINE: "Fund the selected coverage before replaying the capture.",
  MISSION_FUNDED: "Play the capture to produce the requested world update.",
  REPLAYING: "The capture is updating movement and spatial state.",
  WORLD_UPDATED: "The new world version is preparing a reward quote.",
  REWARD_QUOTED: "Review the result, then settle the accepted contribution.",
  SETTLED: "The contribution settled once and replay protection is active.",
};

export function DemoMissionRail({
  bundle,
  state,
  showPlanner,
  selectedCells,
  funding,
  onFundingChange,
  onToggleCell,
  onSelectCells,
  onFund,
  onSettled,
}: DemoMissionRailProps) {
  const wallet = useQvetWalletState();
  const [mode, setMode] = useState<ClusterMode>("demo");
  const [session, setSession] = useState<AutonomyMarketplaceSession | null>(
    null,
  );
  const [prepared, setPrepared] =
    useState<PreparedMarketplaceSettlement | null>(null);
  const [signature, setSignature] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [unavailableWallet, setUnavailableWallet] =
    useState<FundingWallet | null>(null);
  const [busy, setBusy] = useState(false);
  const fundingRequest = useRef<AbortController | null>(null);
  useEffect(() => () => fundingRequest.current?.abort(), []);
  const [urgencyLayer, setUrgencyLayer] = useState(0);
  const [budgetInput, setBudgetInput] = useState(() =>
    formatUsdcAtomic(bundle.mission_and_reward.mission.budget_atomic),
  );
  const budgetAtomic = parseUsdcAtomic(budgetInput);
  const selectedQuoteAtomic = useMemo(
    () => quoteCoverageSelection(CITY_EARNING_ZONES, selectedCells),
    [selectedCells],
  );
  const selectedZones = useMemo(
    () => CITY_EARNING_ZONES.filter((zone) => selectedCells.has(zone.cell)),
    [selectedCells],
  );
  const overBudget =
    budgetAtomic === null || selectedQuoteAtomic > budgetAtomic;
  const editingLocked = state !== "BASELINE" || funding !== null;
  const fundingDisabled =
    editingLocked ||
    selectedCells.size === 0 ||
    overBudget ||
    budgetAtomic === 0 ||
    busy;
  const urgentZones = useMemo(() => orderedUrgentZones(), []);
  const addableZones = useMemo(
    () =>
      urgentZones.filter((zone) => !selectedCells.has(zone.cell)).slice(0, 24),
    [selectedCells, urgentZones],
  );
  const maxUrgencyLayer = PRIORITY_LAYER_FRACTIONS.length;
  const applyUrgencyLayer = (nextLayer: number) => {
    const layer = Math.min(maxUrgencyLayer, Math.max(0, nextLayer));
    setUrgencyLayer(layer);
    const selectionCount = priorityLayerSelectionCount(
      layer,
      urgentZones.length,
    );
    onSelectCells(
      new Set(urgentZones.slice(0, selectionCount).map((zone) => zone.cell)),
    );
  };

  const fundCampaign = async (method: FundingMethod) => {
    if (
      fundingRequest.current ||
      editingLocked ||
      (method === "direct" && fundingDisabled)
    ) {
      return;
    }
    setStatus(null);
    setUnavailableWallet(null);

    const request = new AbortController();
    fundingRequest.current = request;
    onFundingChange(method);
    try {
      if (method !== "direct") {
        try {
          const connection = await connectFundingWallet(method);
          if (request.signal.aborted) return;
          if (connection === "unavailable") {
            setUnavailableWallet(method);
            return;
          }
          setStatus(
            connection === "connected"
              ? `${method.name} connected.`
              : `${method.name} prompt closed.`,
          );
        } catch {
          if (!request.signal.aborted) {
            setStatus(`${method.name} connection failed.`);
          }
        }
        return;
      }
      if (request.signal.aborted || budgetAtomic === null) return;
      const nextSession = await createAutonomyMarketplaceSession({
        campaignId: bundle.mission_and_reward.mission.campaign_id,
        budgetAtomic: BigInt(budgetAtomic),
        maxBountyAtomic: BigInt(
          bundle.mission_and_reward.mission.max_bounty_atomic,
        ),
        quoteId: bundle.mission_and_reward.reward_quote.reward_quote_id,
      });
      if (request.signal.aborted) return;
      setSession(nextSession);
      onFund();
    } catch (error: unknown) {
      if (request.signal.aborted) return;
      setStatus(
        error instanceof Error
          ? error.message
          : "Marketplace model failed to initialize",
      );
    } finally {
      fundingRequest.current = null;
      if (!request.signal.aborted) onFundingChange(null);
    }
  };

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

  const settleCampaign = async () => {
    if (!session) return;
    setBusy(true);
    const quote = bundle.mission_and_reward.reward_quote;
    const result = await executeSettlement(session, {
      quoteId: quote.reward_quote_id,
      contributionId: quote.contribution_id,
      missionId: quote.mission_id,
      amountAtomic: BigInt(quote.amount_atomic),
      createdAtNs: quote.created_at_ns,
      expiresAtNs: quote.expires_at_ns,
    });
    setBusy(false);
    if (!result.success) {
      setStatus(
        `Claim rejected: ${result.error ?? "claim PDA already exists"}`,
      );
      return;
    }
    setSignature(result.receipt?.transaction_signature ?? null);
    setStatus("Settlement confirmed and the claim is now locked.");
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
      const key = `qvet:devnet-settlement:v1:${prepared.claimPda}`;
      if (!navigator.locks) {
        throw new Error(
          "This browser does not support safe settlement locking.",
        );
      }
      const result = await navigator.locks.request(key, () =>
        dispatchMarketplaceSettlement(prepared, {
          read: () => window.localStorage.getItem(key),
          write: (value) => window.localStorage.setItem(key, value),
        }),
      );
      setSignature(result.signature);
      switch (result.state) {
        case "finalized":
          setStatus(
            `Devnet transaction finalized in slot ${result.slot}. This does not settle the demo ledger.`,
          );
          break;
        case "failed":
          setStatus(
            "The Devnet transaction finalized with an error. Review the original attempt before retrying.",
          );
          break;
        case "confirmed":
        case "submitted":
          setStatus(
            "Awaiting Devnet finality. Check the same saved attempt without signing again.",
          );
          break;
        case "unknown":
          setStatus(
            result.signature
              ? "Transaction status is unknown. Check the saved attempt again later."
              : "The wallet did not return a signature. Review wallet history before attempting settlement again.",
          );
          break;
      }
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
        <span>Coverage campaign</span>
        <strong id="demo-mission-title">{STATE_LABELS[state]}</strong>
      </div>
      <p className="autonomy-demo__rail-guidance">{STATE_GUIDANCE[state]}</p>
      {showPlanner && (
        <div className="autonomy-campaign-planner">
          <header>
            <div>
              <span>Selection</span>
              <h2>Price coverage by need</h2>
            </div>
            <strong>{selectedCells.size} selected</strong>
          </header>
          <div className="autonomy-campaign-planner__actions">
            {urgencyLayer === 0 ? (
              <button
                type="button"
                disabled={editingLocked}
                onClick={() => applyUrgencyLayer(1)}
              >
                Select most urgent
              </button>
            ) : (
              <div className="autonomy-campaign-planner__urgency">
                <button
                  type="button"
                  aria-label="Remove one urgency layer"
                  disabled={editingLocked || urgencyLayer === 0}
                  onClick={() => applyUrgencyLayer(urgencyLayer - 1)}
                >
                  -
                </button>
                <span>
                  Priority layer <strong>{urgencyLayer}</strong> of{" "}
                  {maxUrgencyLayer}
                </span>
                <button
                  type="button"
                  aria-label="Add one urgency layer"
                  disabled={editingLocked || urgencyLayer >= maxUrgencyLayer}
                  onClick={() => applyUrgencyLayer(urgencyLayer + 1)}
                >
                  +
                </button>
              </div>
            )}
            <button
              type="button"
              disabled={editingLocked}
              onClick={() => applyUrgencyLayer(0)}
            >
              Reset
            </button>
          </div>
          <label className="autonomy-campaign-planner__add-cell">
            <span>Add a coverage area</span>
            <select
              defaultValue=""
              disabled={editingLocked || addableZones.length === 0}
              onChange={(event) => {
                onToggleCell(event.currentTarget.value);
                event.currentTarget.value = "";
              }}
            >
              <option value="" disabled>
                Choose a priority area
              </option>
              {addableZones.map((zone) => (
                <option value={zone.cell} key={zone.cell}>
                  {coverageZoneLabel(zone)} / {coverageZoneDescriptor(zone)}
                </option>
              ))}
            </select>
          </label>
          <label className="autonomy-campaign-planner__budget">
            <span>
              Escrow budget
              <small>USDC allocation</small>
            </span>
            <b aria-hidden="true">$</b>
            <input
              aria-label="Escrow budget in USDC"
              disabled={editingLocked}
              inputMode="decimal"
              onChange={(event) => setBudgetInput(event.target.value)}
              spellCheck={false}
              value={budgetInput}
            />
          </label>
          {budgetAtomic === null && (
            <p className="autonomy-campaign-planner__budget-error" role="alert">
              Enter a valid USDC amount with up to six decimal places.
            </p>
          )}
          {selectedZones.length > 0 && (
            <ul className="autonomy-campaign-planner__selection">
              {selectedZones.slice(0, 4).map((zone) => (
                <li key={zone.cell}>
                  <button
                    type="button"
                    disabled={editingLocked}
                    onClick={() => onToggleCell(zone.cell)}
                  >
                    <span>
                      <strong>{coverageZoneLabel(zone)}</strong>
                      <small>
                        {Math.round(zone.freshness * 100)}% fresh /{" "}
                        {zone.lastUpdatedDays}d
                      </small>
                    </span>
                    <b>
                      ${formatUsdcAtomic(quoteCoverageCell(zone).amountAtomic)}
                    </b>
                    <i aria-hidden="true">x</i>
                  </button>
                </li>
              ))}
              {selectedZones.length > 4 && (
                <li className="is-summary">
                  +{selectedZones.length - 4} more selected cells
                </li>
              )}
            </ul>
          )}
          <dl className="autonomy-campaign-planner__quote">
            <div>
              <dt>Campaign allocation</dt>
              <dd>${formatUsdcAtomic(selectedQuoteAtomic)}</dd>
            </div>
            <div>
              <dt>Budget remaining</dt>
              <dd data-over-budget={overBudget || undefined}>
                {budgetAtomic === null
                  ? "Invalid budget"
                  : selectedQuoteAtomic > budgetAtomic
                    ? `Add $${formatUsdcAtomic(selectedQuoteAtomic - budgetAtomic)}`
                    : `$${formatUsdcAtomic(budgetAtomic - selectedQuoteAtomic)}`}
              </dd>
            </div>
          </dl>
        </div>
      )}
      {state === "BASELINE" && (
        <div className="autonomy-demo__funding">
          <button
            type="button"
            className="autonomy-demo__primary"
            disabled={fundingDisabled}
            onClick={() => void fundCampaign("direct")}
          >
            {funding === "direct"
              ? "Funding escrow..."
              : selectedCells.size === 0
                ? "Select coverage cells"
                : overBudget
                  ? "Selection exceeds escrow"
                  : `Fund ${selectedCells.size}-cell coverage request`}
          </button>
          <div
            className="autonomy-demo__funding-wallets"
            role="group"
            aria-label="Wallet connections"
            aria-describedby="demo-wallet-funding-note"
          >
            {FUNDING_WALLETS.map((option) => (
              <button
                key={option.id}
                type="button"
                data-wallet={option.id}
                aria-label={`Connect ${option.name}`}
                disabled={editingLocked}
                onClick={() => void fundCampaign(option)}
              >
                <Image
                  src={`/media/autonomy/wallets/${option.id}.svg`}
                  alt=""
                  width={22}
                  height={22}
                  unoptimized
                />
                <span>{option.name}</span>
              </button>
            ))}
          </div>
          <p id="demo-wallet-funding-note" role="status">
            {funding && funding !== "direct"
              ? `Waiting for ${funding.name}...`
              : unavailableWallet
                ? `Install ${unavailableWallet.name} to connect.`
                : (status ?? "Demo funding does not use a wallet.")}
          </p>
          {unavailableWallet && (
            <a
              href={unavailableWallet.installUrl}
              target="_blank"
              rel="noreferrer"
            >
              Get {unavailableWallet.name}
            </a>
          )}
        </div>
      )}
      {DEVNET_CONFIGURED ? (
        <div
          className="autonomy-demo__cluster-toggle"
          aria-label="Settlement cluster"
        >
          {CLUSTER_MODES.map((cluster) => (
            <button
              type="button"
              key={cluster.value}
              disabled={funding !== null}
              className={mode === cluster.value ? "is-active" : undefined}
              onClick={() => {
                setMode(cluster.value);
                setPrepared(null);
                setSignature(null);
                setStatus(null);
              }}
              aria-pressed={mode === cluster.value}
            >
              {cluster.label}
            </button>
          ))}
        </div>
      ) : (
        <div className="autonomy-demo__cluster-summary">
          <span>Settlement mode</span>
          <strong>Demo escrow</strong>
        </div>
      )}
      <dl className="autonomy-demo__ledger">
        <div>
          <dt>Escrow budget</dt>
          <dd>
            {budgetAtomic === null
              ? "Not set"
              : `$${formatUsdcAtomic(budgetAtomic)}`}
          </dd>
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
              ? `$${formatUsdcAtomic(reward.reward_quote.amount_atomic)}`
              : "Pending replay"}
          </dd>
        </div>
        <div>
          <dt>Contributor / fee</dt>
          <dd>
            {canSettle
              ? `${formatUsdcAtomic(reward.fee_breakdown.contributor_payout_atomic)} / ${formatUsdcAtomic(reward.fee_breakdown.treasury_fee_atomic)}`
              : "Pending replay"}
          </dd>
        </div>
      </dl>

      <details className="autonomy-demo__proof">
        <summary>Replay evidence</summary>
        <dl className="autonomy-demo__ledger">
          <div>
            <dt>Source</dt>
            <dd>Deterministic fixture</dd>
          </div>
          <div className="autonomy-demo__proof-fingerprint">
            <dt>Capture SHA-256</dt>
            <dd>
              <code>{bundle.session_metadata.mcap_sha256}</code>
            </dd>
          </div>
          <div className="autonomy-demo__proof-fingerprint">
            <dt>Quote ID</dt>
            <dd>
              <code>{reward.reward_quote.reward_quote_id}</code>
            </dd>
          </div>
          <div className="autonomy-demo__proof-fingerprint">
            <dt>Replay SHA-256</dt>
            <dd>
              <code>{bundle.bundle_payload_sha256}</code>
            </dd>
          </div>
          <div>
            <dt>Replay status</dt>
            <dd>
              {mode === "demo" && state === "SETTLED"
                ? "Demo receipt recorded"
                : "No finalized chain receipt"}
            </dd>
          </div>
        </dl>
      </details>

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
              Install Phantom or Solflare to sign Solana transactions.
            </small>
          )}
        </div>
      )}

      {canSettle && state !== "SETTLED" && mode === "demo" && (
        <button
          type="button"
          className="autonomy-demo__primary"
          disabled={busy}
          onClick={settleCampaign}
        >
          {busy ? "Settling reward..." : "Settle reward"}
        </button>
      )}
      {canSettle && state !== "SETTLED" && mode === "devnet" && !prepared && (
        <button
          type="button"
          className="autonomy-demo__primary"
          onClick={prepareDevnet}
        >
          Review Solana Settlement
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
            {busy
              ? "Checking settlement..."
              : "Submit or check Solana settlement"}
          </button>
        </>
      )}
      {state === "SETTLED" && mode === "demo" && (
        <button type="button" onClick={settleCampaign}>
          Verify replay protection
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
      {status && state !== "BASELINE" && (
        <p className="autonomy-demo__status" aria-live="polite">
          {status}
        </p>
      )}
    </aside>
  );
}

function orderedUrgentZones(): readonly CoverageZone[] {
  return [...CITY_EARNING_ZONES].sort((left, right) => {
    const scoreDelta = coverageUrgencyScore(right) - coverageUrgencyScore(left);
    return scoreDelta || left.cell.localeCompare(right.cell);
  });
}

function priorityLayerSelectionCount(layer: number, zoneCount: number): number {
  if (layer <= 0 || zoneCount <= 0) return 0;
  const fraction =
    PRIORITY_LAYER_FRACTIONS[
      Math.min(layer, PRIORITY_LAYER_FRACTIONS.length) - 1
    ];
  return Math.min(zoneCount, Math.max(1, Math.ceil(zoneCount * fraction)));
}
