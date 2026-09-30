"use client";

import { address, type Address, type KeyPairSigner } from "@solana/kit";
import { useEffect, useMemo, useState } from "react";

import {
  createLocalBurner,
  dispatchPreparedTransaction,
  isLocalRpc,
  prepareChallengeCommitment,
  prepareRegisterNode,
  qvetWalletClient,
  readOperatorAccount,
  SOLANA_CLUSTER_LABEL,
  type OperatorAccountSnapshot,
  type PreparedTransaction,
  useQvetWalletState,
} from "@/lib/solana/browser-wallet";

export interface AuditChallengeTarget {
  commitment: string;
  nodeAccount: string;
  epochIndex: number;
  source: "devnet" | "demo";
}

interface SolanaWalletPanelProps {
  challengeTarget: AuditChallengeTarget | null;
  onClearChallenge: () => void;
}

const STAKE_AMOUNT = BigInt(
  process.env.NEXT_PUBLIC_QVET_STAKE_AMOUNT_BASE_UNITS ?? "5000000",
);

function configuredAddress(name: string, value: string | undefined): Address {
  if (!value) throw new Error(`${name} is not configured for this console`);
  return address(value);
}

function shorten(value: string): string {
  return `${value.slice(0, 7)}...${value.slice(-6)}`;
}

export function SolanaWalletPanel({
  challengeTarget,
  onClearChallenge,
}: SolanaWalletPanelProps) {
  const walletState = useQvetWalletState();
  const [menuOpen, setMenuOpen] = useState(false);
  const [burner, setBurner] = useState<KeyPairSigner | null>(null);
  const [accountState, setAccountState] = useState<{
    owner: string;
    snapshot: OperatorAccountSnapshot;
  } | null>(null);
  const [prepared, setPrepared] = useState<PreparedTransaction | null>(null);
  const [status, setStatus] = useState(
    "Connect an operator wallet to inspect stake",
  );
  const [busy, setBusy] = useState(false);
  const extensionSigner = walletState.connected?.signer ?? null;
  const signer = burner ?? extensionSigner;
  const walletName = burner
    ? "Local burner"
    : (walletState.connected?.wallet.name ?? null);
  const snapshot =
    signer && accountState?.owner === signer.address
      ? accountState.snapshot
      : null;

  const configurationReady = useMemo(
    () =>
      Boolean(
        process.env.NEXT_PUBLIC_QVET_STAKE_MINT &&
        process.env.NEXT_PUBLIC_QVET_STAKE_TOKEN_ACCOUNT,
      ),
    [],
  );

  useEffect(() => {
    if (!signer) return;
    const currentSigner = signer;
    let cancelled = false;
    void readOperatorAccount(currentSigner.address)
      .then((nextSnapshot) => {
        if (!cancelled) {
          setAccountState({
            owner: currentSigner.address,
            snapshot: nextSnapshot,
          });
          setStatus(
            nextSnapshot.stakeAmount === null
              ? "Wallet connected. No registered node found."
              : "Wallet and bonded node account confirmed",
          );
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setStatus(
            error instanceof Error
              ? error.message
              : "Operator account read failed",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [signer]);

  const connectWallet = async (walletIndex: number) => {
    const wallet = walletState.wallets[walletIndex];
    if (!wallet) return;
    setBusy(true);
    setStatus(`Connecting ${wallet.name}`);
    try {
      await qvetWalletClient.wallet.connect(wallet);
      setBurner(null);
      setMenuOpen(false);
      setStatus(`${wallet.name} connected`);
    } catch (error: unknown) {
      setStatus(
        error instanceof Error ? error.message : "Wallet connection failed",
      );
    } finally {
      setBusy(false);
    }
  };

  const connectBurner = async () => {
    setBusy(true);
    try {
      const nextBurner = await createLocalBurner();
      setBurner(nextBurner);
      setMenuOpen(false);
      setStatus("Ephemeral local-validator burner created in volatile memory");
    } catch (error: unknown) {
      setStatus(
        error instanceof Error ? error.message : "Burner creation failed",
      );
    } finally {
      setBusy(false);
    }
  };

  const disconnect = async () => {
    setPrepared(null);
    setAccountState(null);
    if (burner) {
      setBurner(null);
      setStatus("Local burner destroyed");
      return;
    }
    setBusy(true);
    try {
      await qvetWalletClient.wallet.disconnect();
      setStatus("Operator wallet disconnected");
    } finally {
      setBusy(false);
    }
  };

  const prepareStake = async () => {
    if (!signer) {
      setStatus("Connect a signer before staking collateral");
      return;
    }
    setBusy(true);
    try {
      const nextPrepared = await prepareRegisterNode({
        signer,
        stakeMint: configuredAddress(
          "NEXT_PUBLIC_QVET_STAKE_MINT",
          process.env.NEXT_PUBLIC_QVET_STAKE_MINT,
        ),
        authorityStakeAccount: configuredAddress(
          "NEXT_PUBLIC_QVET_STAKE_TOKEN_ACCOUNT",
          process.env.NEXT_PUBLIC_QVET_STAKE_TOKEN_ACCOUNT,
        ),
        intersectionId:
          process.env.NEXT_PUBLIC_QVET_INTERSECTION_ID ?? "QVET-NODE-CONSOLE",
        stakeAmount: STAKE_AMOUNT,
      });
      setPrepared(nextPrepared);
      setStatus("Review node registration before wallet approval");
    } catch (error: unknown) {
      setStatus(
        error instanceof Error
          ? error.message
          : "Registration preparation failed",
      );
    } finally {
      setBusy(false);
    }
  };

  const prepareChallenge = async () => {
    if (!signer || !challengeTarget) {
      setStatus("Connect a signer and select a flagged devnet epoch");
      return;
    }
    if (challengeTarget.source !== "devnet") {
      setStatus("Demo replay records cannot dispatch on-chain challenges");
      return;
    }
    setBusy(true);
    try {
      const nextPrepared = await prepareChallengeCommitment({
        signer,
        commitment: address(challengeTarget.commitment),
        nodeAccount: address(challengeTarget.nodeAccount),
        challengerTokenAccount: configuredAddress(
          "NEXT_PUBLIC_QVET_CHALLENGER_TOKEN_ACCOUNT",
          process.env.NEXT_PUBLIC_QVET_CHALLENGER_TOKEN_ACCOUNT,
        ),
        protocolReserve: configuredAddress(
          "NEXT_PUBLIC_QVET_PROTOCOL_RESERVE",
          process.env.NEXT_PUBLIC_QVET_PROTOCOL_RESERVE,
        ),
        stakeMint: configuredAddress(
          "NEXT_PUBLIC_QVET_STAKE_MINT",
          process.env.NEXT_PUBLIC_QVET_STAKE_MINT,
        ),
        conflictingStateRoot:
          process.env.NEXT_PUBLIC_QVET_CONFLICTING_STATE_ROOT ?? "",
        challengerNode: process.env.NEXT_PUBLIC_QVET_CHALLENGER_NODE
          ? address(process.env.NEXT_PUBLIC_QVET_CHALLENGER_NODE)
          : undefined,
        challengerCommitment: process.env.NEXT_PUBLIC_QVET_CHALLENGER_COMMITMENT
          ? address(process.env.NEXT_PUBLIC_QVET_CHALLENGER_COMMITMENT)
          : undefined,
      });
      setPrepared(nextPrepared);
      setStatus("Review conflict evidence before wallet approval");
    } catch (error: unknown) {
      setStatus(
        error instanceof Error ? error.message : "Challenge preparation failed",
      );
    } finally {
      setBusy(false);
    }
  };

  const confirmPrepared = async () => {
    if (!prepared) return;
    setBusy(true);
    setStatus("Awaiting wallet approval and confirmed submission");
    try {
      const signature = await dispatchPreparedTransaction(prepared);
      setStatus(`Confirmed transaction ${shorten(signature)}`);
      setPrepared(null);
      onClearChallenge();
      if (signer) {
        setAccountState({
          owner: signer.address,
          snapshot: await readOperatorAccount(signer.address),
        });
      }
    } catch (error: unknown) {
      setStatus(
        error instanceof Error
          ? error.message
          : "Transaction submission failed",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="solana-wallet" aria-labelledby="solana-wallet-title">
      <div className="solana-wallet__identity">
        <div>
          <p className="eyebrow">OPERATOR SIGNER</p>
          <h5 id="solana-wallet-title">
            Wallet-authorized infrastructure actions
          </h5>
        </div>
        {signer ? (
          <div className="solana-wallet__connected">
            <span>{walletName}</span>
            <strong title={signer.address}>{shorten(signer.address)}</strong>
            <button
              type="button"
              onClick={() => void disconnect()}
              disabled={busy}
            >
              Disconnect
            </button>
          </div>
        ) : (
          <div className="solana-wallet__connect">
            <button
              type="button"
              aria-expanded={menuOpen}
              aria-controls="qvet-wallet-menu"
              onClick={() => setMenuOpen((current) => !current)}
              disabled={busy}
            >
              Connect Wallet
            </button>
            {menuOpen ? (
              <div id="qvet-wallet-menu" className="solana-wallet__menu">
                {walletState.wallets.length === 0 ? (
                  <p>
                    Install Phantom or Solflare to authorize devnet actions.
                  </p>
                ) : (
                  walletState.wallets.map((wallet, index) => (
                    <button
                      type="button"
                      key={wallet.name}
                      onClick={() => void connectWallet(index)}
                    >
                      {wallet.name}
                    </button>
                  ))
                )}
                {isLocalRpc() ? (
                  <button type="button" onClick={() => void connectBurner()}>
                    Local burner
                  </button>
                ) : null}
              </div>
            ) : null}
          </div>
        )}
      </div>

      <dl className="solana-wallet__telemetry">
        <div>
          <dt>Cluster</dt>
          <dd>{SOLANA_CLUSTER_LABEL}</dd>
        </div>
        <div>
          <dt>Wallet balance</dt>
          <dd>
            {snapshot
              ? `${snapshot.balanceSol.toFixed(4)} SOL`
              : "Not connected"}
          </dd>
        </div>
        <div>
          <dt>Active node stake</dt>
          <dd>
            {snapshot?.stakeAmount === null || snapshot === null
              ? "No bonded node"
              : `${snapshot.stakeAmount.toString()} units`}
          </dd>
        </div>
        <div>
          <dt>Uptime credits</dt>
          <dd>{snapshot?.uptimeCredits?.toString() ?? "Not available"}</dd>
        </div>
      </dl>

      <div className="solana-wallet__actions">
        <button
          type="button"
          onClick={() => void prepareStake()}
          disabled={!signer || !configurationReady || busy}
        >
          Stake Node Collateral
        </button>
        <button
          type="button"
          onClick={() => void prepareChallenge()}
          disabled={!signer || challengeTarget === null || busy}
        >
          Submit Audit Challenge
        </button>
        {challengeTarget ? (
          <span>
            Selected epoch {challengeTarget.epochIndex} (
            {challengeTarget.source})
          </span>
        ) : (
          <span>Select a flagged epoch before challenging.</span>
        )}
      </div>

      {prepared ? (
        <div
          className="solana-wallet__review"
          role="group"
          aria-label="Transaction review"
        >
          <p className="mono-label">TRANSACTION REVIEW</p>
          <ul>
            {prepared.summary.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <div>
            <button
              type="button"
              onClick={() => void confirmPrepared()}
              disabled={busy}
            >
              Confirm and submit
            </button>
            <button
              type="button"
              onClick={() => setPrepared(null)}
              disabled={busy}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}
      <p className="solana-wallet__status" role="status" aria-live="polite">
        {status}
      </p>
    </section>
  );
}
