"use client";

import { useEffect, useMemo, useState } from "react";

import {
  decodeCommitmentAccount,
  QVET_PROGRAM_ID,
} from "@/lib/solana/browser-accounts";
import { verifyStateRoot } from "@/lib/solana/corridor-verification";

import { CityMeshVisualizer } from "./CityMeshVisualizer";
import { ProofOfTrafficLedger } from "./ProofOfTrafficLedger";
import {
  SolanaWalletPanel,
  type AuditChallengeTarget,
} from "./SolanaWalletPanel";

type ExplorerMode = "devnet" | "demo";
type ExplorerView = "epochs" | "proof-of-traffic";

interface TrafficStatePayload extends Record<string, unknown> {
  intersectionId: string;
  timestamp: number;
  approachQueueLengths: Record<string, number>;
  approachDensities: Record<string, number>;
  activePhaseIndex: number;
  totalVehiclesTracked: number;
  confidenceScore: number;
}

interface CorridorEpoch {
  id: string;
  nodePda: string;
  transactionSignature: string;
  epochIndex: number;
  slot: number;
  stateRoot: string;
  actionDigest: string;
  telemetryDigest: string;
  statePayload?: TrafficStatePayload;
  source: ExplorerMode;
}

interface RpcResponse<T> {
  result?: T;
  error?: { message?: string };
}

const DEMO_EPOCHS: readonly CorridorEpoch[] = [
  {
    id: "demo-104",
    nodePda: "Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb",
    transactionSignature:
      "2P9A27H91SoyefQDPB5jWbAag9Ct1wppxaeo2GWpWK2sKSp6LrXNRZfBqzp5oaBbjYQqd9pMSg4hXpc2tHu2DWaT",
    epochIndex: 104,
    slot: 4200104,
    stateRoot:
      "ed6d19ffd60d991b04c38eedf8569125810d976e47403351a9553f3b78cc583c",
    actionDigest:
      "02c70c886274315c02a983888fced665656f08f777005777b556ae34ef4b3dd5",
    telemetryDigest:
      "b0630391a1f14746068d1da6df38991da222724fee4c6b82241daf7f56048d5a",
    source: "demo",
    statePayload: {
      intersectionId: "QVET-NODE-001",
      timestamp: 1727870400000000,
      approachQueueLengths: { east: 32, north: 14, south: 12, west: 8 },
      approachDensities: { east: 0.88, north: 0.45, south: 0.38, west: 0.22 },
      activePhaseIndex: 2,
      totalVehiclesTracked: 66,
      confidenceScore: 0.98,
    },
  },
  {
    id: "demo-105",
    nodePda: "2Tgacv5YTTQHfthZitxphZZPCuALtAjt4JzZcg3y6CMH",
    transactionSignature:
      "4znT46AvXv7PBGnB3PR7cABTQGr8WHqFGbVj2AVJmJNbUPdHSpcBRCPvWW8ty6bwYJdaTeyHU2zb9J8tYTpnADUt",
    epochIndex: 105,
    slot: 4200164,
    stateRoot:
      "f8036392513272373bc3714153685950f39280de6ad5ad5977f13bb0ae11afdf",
    actionDigest:
      "6ad3a9649e43b991178eb5d0fb96ddc65a828e574ac35a69742ffffd0ba6eef8",
    telemetryDigest:
      "576b39e13ff759a18b091442889cd92e598e9b27e6b0b04e5f3001a1b2931ace",
    source: "demo",
    statePayload: {
      intersectionId: "QVET-NODE-002",
      timestamp: 1727870460000000,
      approachQueueLengths: { east: 18, north: 21, south: 9, west: 12 },
      approachDensities: { east: 0.52, north: 0.64, south: 0.27, west: 0.35 },
      activePhaseIndex: 4,
      totalVehiclesTracked: 60,
      confidenceScore: 0.97,
    },
  },
  {
    id: "demo-106",
    nodePda: "4zi9eu47ytCDca7v9NvA58pZCWnpusDDi2i2HSzrMPsJ",
    transactionSignature:
      "4wLZHmsrpDMgYWzNKFztcAqu4NGmXMkBDzdFURd8totjZqdM6WRF2Vba5saYMNrWRp2pLGZ7a7bTSUkDpRdzmA56",
    epochIndex: 106,
    slot: 4200224,
    stateRoot:
      "fdbbf8e6c5e53accee0880c9201a96e9dd8a8eac422dc560aba09849bd37a8a2",
    actionDigest:
      "8b0206e3ea22f5de5b8694a123222cd127969fdc0f18528a726fd4783a808796",
    telemetryDigest:
      "f521f10b76e97311834f1811b347d91a03cadc92d828b8da86f3c24e56345653",
    source: "demo",
    statePayload: {
      intersectionId: "QVET-NODE-003",
      timestamp: 1727870520000000,
      approachQueueLengths: { east: 11, north: 8, south: 24, west: 17 },
      approachDensities: { east: 0.31, north: 0.25, south: 0.71, west: 0.48 },
      activePhaseIndex: 6,
      totalVehiclesTracked: 60,
      confidenceScore: 0.99,
    },
  },
];

const DEVNET_RPC =
  process.env.NEXT_PUBLIC_QVET_SOLANA_RPC_URL ??
  "https://api.devnet.solana.com";

function shorten(value: string, head = 7, tail = 6): string {
  return `${value.slice(0, head)}...${value.slice(-tail)}`;
}

async function rpc<T>(method: string, params: unknown[]): Promise<T> {
  const response = await fetch(DEVNET_RPC, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: method, method, params }),
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`RPC returned HTTP ${response.status}`);
  const payload = (await response.json()) as RpcResponse<T>;
  if (payload.error)
    throw new Error(payload.error.message ?? "RPC request failed");
  if (payload.result === undefined)
    throw new Error("RPC response did not contain a result");
  return payload.result;
}

function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  return Uint8Array.from(binary, (character) => character.charCodeAt(0));
}

async function fetchDevnetEpochs(
  signal: AbortSignal,
): Promise<CorridorEpoch[]> {
  const accounts = await rpc<
    Array<{
      pubkey: string;
      account: { data: [string, string]; owner: string };
    }>
  >("getProgramAccounts", [
    QVET_PROGRAM_ID,
    { encoding: "base64", commitment: "confirmed" },
  ]);
  if (signal.aborted) return [];
  const decoded = accounts
    .filter(({ account }) => account.owner === QVET_PROGRAM_ID)
    .flatMap(({ pubkey, account }) => {
      try {
        return [
          {
            pubkey,
            commitment: decodeCommitmentAccount(decodeBase64(account.data[0])),
          },
        ];
      } catch {
        return [];
      }
    })
    .sort((a, b) => Number(b.commitment.slot - a.commitment.slot))
    .slice(0, 8);

  return Promise.all(
    decoded.map(async ({ pubkey, commitment }) => {
      const signatures = await rpc<Array<{ signature: string }>>(
        "getSignaturesForAddress",
        [pubkey, { limit: 1, commitment: "confirmed" }],
      );
      return {
        id: pubkey,
        nodePda: commitment.nodeAccount,
        transactionSignature:
          signatures[0]?.signature ?? "Signature pending index",
        epochIndex: Number(commitment.epochIndex),
        slot: Number(commitment.slot),
        stateRoot: commitment.stateRoot,
        actionDigest: commitment.actionDigest,
        telemetryDigest: commitment.telemetryDigest,
        source: "devnet" as const,
      };
    }),
  );
}

export function CorridorExplorer() {
  const [mode, setMode] = useState<ExplorerMode>("demo");
  const [view, setView] = useState<ExplorerView>("epochs");
  const [query, setQuery] = useState("");
  const [devnetEpochs, setDevnetEpochs] = useState<CorridorEpoch[]>([]);
  const [feedStatus, setFeedStatus] = useState("Demo replay loaded");
  const [verification, setVerification] = useState<Record<string, string>>({});
  const [challengeTarget, setChallengeTarget] =
    useState<AuditChallengeTarget | null>(null);

  useEffect(() => {
    if (mode !== "devnet") return;
    const controller = new AbortController();
    const refresh = async () => {
      setFeedStatus("Reading confirmed devnet accounts");
      try {
        const records = await fetchDevnetEpochs(controller.signal);
        if (!controller.signal.aborted) {
          setDevnetEpochs(records);
          setFeedStatus(
            records.length > 0
              ? `${records.length} confirmed devnet epochs`
              : "No confirmed QVET epochs found on devnet",
          );
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setFeedStatus(
            error instanceof Error
              ? error.message
              : "Devnet RPC request failed",
          );
        }
      }
    };
    void refresh();
    const interval = window.setInterval(() => void refresh(), 30_000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [mode]);

  const records = mode === "demo" ? DEMO_EPOCHS : devnetEpochs;
  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return records;
    return records.filter(
      (record) =>
        record.nodePda.toLowerCase().includes(normalized) ||
        record.transactionSignature.toLowerCase().includes(normalized),
    );
  }, [query, records]);

  const verify = async (record: CorridorEpoch) => {
    if (!record.statePayload) {
      setVerification((current) => ({
        ...current,
        [record.id]: "Canonical edge payload required",
      }));
      return;
    }
    setVerification((current) => ({
      ...current,
      [record.id]: "Verifying SHA-256 root",
    }));
    const result = await verifyStateRoot(record.statePayload, record.stateRoot);
    setVerification((current) => ({
      ...current,
      [record.id]: result.verified ? "Cryptographic match" : "Root mismatch",
    }));
  };

  return (
    <section
      className="corridor-explorer"
      aria-labelledby="corridor-explorer-title"
    >
      <div className="corridor-explorer__head">
        <div>
          <p className="eyebrow">ON-CHAIN CORRIDOR EXPLORER</p>
          <h4 id="corridor-explorer-title">
            Inspect each anchored traffic epoch
          </h4>
        </div>
        <div
          className="corridor-explorer__mode"
          aria-label="Explorer data source"
        >
          <button
            type="button"
            aria-pressed={mode === "devnet"}
            onClick={() => setMode("devnet")}
          >
            Devnet Live
          </button>
          <button
            type="button"
            aria-pressed={mode === "demo"}
            onClick={() => setMode("demo")}
          >
            Demo Replay
          </button>
        </div>
      </div>

      <div className="corridor-explorer__tools">
        <label htmlFor="corridor-search">
          Node PDA or transaction signature
        </label>
        <input
          id="corridor-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search authenticated records"
        />
        <p role="status" aria-live="polite">
          {mode === "demo" ? "Deterministic corridor replay" : feedStatus}
        </p>
      </div>

      <SolanaWalletPanel
        challengeTarget={challengeTarget}
        onClearChallenge={() => setChallengeTarget(null)}
      />

      <div
        className="corridor-explorer__tabs"
        role="tablist"
        aria-label="Corridor records"
      >
        <button
          id="epoch-ledger-tab"
          type="button"
          role="tab"
          aria-selected={view === "epochs"}
          aria-controls="epoch-ledger-panel"
          onClick={() => setView("epochs")}
        >
          Epoch ledger
        </button>
        <button
          id="proof-of-traffic-tab"
          type="button"
          role="tab"
          aria-selected={view === "proof-of-traffic"}
          aria-controls="proof-of-traffic-panel"
          onClick={() => setView("proof-of-traffic")}
        >
          Proof of Traffic ledger
        </button>
      </div>

      {view === "epochs" ? (
        <div
          id="epoch-ledger-panel"
          role="tabpanel"
          aria-labelledby="epoch-ledger-tab"
        >
          <CityMeshVisualizer compact />

          <div className="corridor-explorer__feed" aria-live="polite">
            {filtered.length === 0 ? (
              <p className="corridor-explorer__empty">
                No epoch records match this query.
              </p>
            ) : (
              filtered.map((record) => (
                <article key={record.id} className="corridor-epoch">
                  <div className="corridor-epoch__index">
                    <span className="mono-label">EPOCH</span>
                    <strong>{record.epochIndex}</strong>
                    <small>Slot {record.slot.toLocaleString("en-US")}</small>
                  </div>
                  <dl className="corridor-epoch__identity">
                    <div>
                      <dt>Node PDA</dt>
                      <dd title={record.nodePda}>{shorten(record.nodePda)}</dd>
                    </div>
                    <div>
                      <dt>Transaction</dt>
                      <dd title={record.transactionSignature}>
                        {shorten(record.transactionSignature)}
                      </dd>
                    </div>
                    <div>
                      <dt>State root</dt>
                      <dd title={record.stateRoot}>
                        {shorten(record.stateRoot, 10, 8)}
                      </dd>
                    </div>
                  </dl>
                  {record.statePayload ? (
                    <dl className="corridor-epoch__state">
                      <div>
                        <dt>Phase</dt>
                        <dd>{record.statePayload.activePhaseIndex}</dd>
                      </div>
                      <div>
                        <dt>Vehicles</dt>
                        <dd>{record.statePayload.totalVehiclesTracked}</dd>
                      </div>
                      <div>
                        <dt>Peak density</dt>
                        <dd>
                          {Math.round(
                            Math.max(
                              ...Object.values(
                                record.statePayload.approachDensities,
                              ),
                            ) * 100,
                          )}
                          %
                        </dd>
                      </div>
                    </dl>
                  ) : null}
                  <div className="corridor-epoch__verify">
                    <button type="button" onClick={() => void verify(record)}>
                      Verify root
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setChallengeTarget({
                          commitment: record.id,
                          nodeAccount: record.nodePda,
                          epochIndex: record.epochIndex,
                          source: record.source,
                        })
                      }
                    >
                      Select for audit
                    </button>
                    <span role="status">
                      {verification[record.id] ?? "Ready for verification"}
                    </span>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>
      ) : (
        <ProofOfTrafficLedger
          onSelectChallenge={(nodeId) => {
            const flagged =
              records.find(
                (record) => record.statePayload?.intersectionId === nodeId,
              ) ?? records.at(-1);
            if (!flagged) return;
            setChallengeTarget({
              commitment: flagged.id,
              nodeAccount: flagged.nodePda,
              epochIndex: flagged.epochIndex,
              source: flagged.source,
            });
          }}
        />
      )}
    </section>
  );
}
