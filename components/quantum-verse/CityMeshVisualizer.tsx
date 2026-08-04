"use client";

import { useMemo, useState } from "react";

import {
  radarFeedStatusLabel,
  type LiveRadarTarget,
  useLiveRadarFeed,
} from "@/components/shared/useLiveRadarFeed";

type VisualMode = "single" | "mesh";
type PressureBand = "nominal" | "building" | "critical";

interface CityMeshVisualizerProps {
  compact?: boolean;
}

interface MeshNode {
  id: string;
  x: number;
  y: number;
  pressure: PressureBand;
  arterial: boolean;
}

function buildNodes(count: number): readonly MeshNode[] {
  const columns = count === 64 ? 8 : 4;
  const rows = Math.ceil(count / columns);
  return Array.from({ length: count }, (_, index) => ({
    id: `NODE-${String(index + 1).padStart(2, "0")}`,
    x: 70 + (index % columns) * (660 / Math.max(columns - 1, 1)),
    y: 54 + Math.floor(index / columns) * (310 / Math.max(rows - 1, 1)),
    pressure: (["nominal", "building", "critical"] as const)[
      (index * 7 + Math.floor(index / columns)) % 3
    ],
    arterial: Math.floor(index / columns) === Math.floor(rows / 2),
  }));
}

function MeshDiagram({
  count,
  emergency,
}: {
  count: number;
  emergency: boolean;
}) {
  const nodes = useMemo(() => buildNodes(count), [count]);
  const columns = count === 64 ? 8 : 4;
  return (
    <svg
      className="city-mesh__svg"
      viewBox="0 0 800 420"
      role="img"
      aria-label={`${count}-node decentralized city traffic mesh. Queue pressure is shown as nominal, building, or critical. ${emergency ? "Emergency progression is active." : "Standard corridor coordination is active."}`}
    >
      <g className="city-mesh__links" aria-hidden="true">
        {nodes.flatMap((node, index) => {
          const targets = [index + 1, index + columns].filter(
            (target) =>
              target < nodes.length &&
              (target !== index + 1 ||
                Math.floor(target / columns) === Math.floor(index / columns)),
          );
          return targets.map((target) => (
            <line
              key={`${node.id}-${nodes[target].id}`}
              x1={node.x}
              y1={node.y}
              x2={nodes[target].x}
              y2={nodes[target].y}
            />
          ));
        })}
      </g>
      <g className="city-mesh__progression" aria-hidden="true">
        {nodes
          .filter((node) => node.arterial)
          .map((node) => (
            <circle key={node.id} cx={node.x} cy={node.y} r="9" />
          ))}
      </g>
      {emergency ? (
        <path
          className="city-mesh__emergency-route"
          d={nodes
            .filter((node) => node.arterial)
            .map(
              (node, index) => `${index === 0 ? "M" : "L"}${node.x},${node.y}`,
            )
            .join(" ")}
          aria-hidden="true"
        />
      ) : null}
      <g className="city-mesh__nodes" aria-hidden="true">
        {nodes.map((node) => (
          <g key={node.id} transform={`translate(${node.x} ${node.y})`}>
            <circle
              className={`city-mesh__node city-mesh__node--${node.pressure}`}
              r="5"
            />
            {count === 16 ? (
              <text y="-13">{node.id.replace("NODE-", "")}</text>
            ) : null}
          </g>
        ))}
      </g>
    </svg>
  );
}

function SingleNodeDiagram({
  targets,
}: {
  targets: readonly LiveRadarTarget[];
}) {
  return (
    <svg
      className="city-mesh__svg city-mesh__svg--single"
      viewBox="0 0 800 420"
      role="img"
      aria-label="Single QVET node radar view showing local tracks, phase state, and authenticated peer links."
    >
      <g className="city-mesh__radar" aria-hidden="true">
        <circle cx="400" cy="210" r="52" />
        <circle cx="400" cy="210" r="105" />
        <circle cx="400" cy="210" r="158" />
        <line x1="170" y1="210" x2="630" y2="210" />
        <line x1="400" y1="24" x2="400" y2="396" />
        {targets.slice(0, 24).map((target) => (
          <circle
            className="city-mesh__track"
            key={target.targetId}
            cx={400 + target.x * 4.2}
            cy={210 - target.y * 4.2}
            r="5"
          />
        ))}
        <rect x="368" y="178" width="64" height="64" />
      </g>
    </svg>
  );
}

export function CityMeshVisualizer({
  compact = false,
}: CityMeshVisualizerProps) {
  const [mode, setMode] = useState<VisualMode>(compact ? "mesh" : "single");
  const [nodeCount, setNodeCount] = useState<16 | 64>(16);
  const [emergency, setEmergency] = useState(false);
  const [liveFeedRequested, setLiveFeedRequested] = useState(false);
  const { snapshot, status: radarFeedStatus } =
    useLiveRadarFeed(liveFeedRequested);

  return (
    <section
      className={compact ? "city-mesh city-mesh--compact" : "city-mesh"}
      aria-labelledby={compact ? undefined : "city-mesh-title"}
      aria-label={compact ? "Authenticated city mesh snapshot" : undefined}
    >
      <div className="city-mesh__header">
        <div>
          <p className="eyebrow">DECENTRALIZED CITY INTELLIGENCE</p>
          {compact ? null : (
            <h3 id="city-mesh-title">
              One city. Autonomous at every intersection.
            </h3>
          )}
        </div>
        {compact ? null : (
          <div
            className="city-mesh__modes"
            aria-label="Traffic intelligence view"
          >
            <button
              type="button"
              aria-pressed={mode === "single"}
              onClick={() => setMode("single")}
            >
              Single Node Radar View
            </button>
            <button
              type="button"
              aria-pressed={mode === "mesh"}
              onClick={() => setMode("mesh")}
            >
              City Mesh Network View
            </button>
          </div>
        )}
        <div className="city-mesh__live-control">
          <button
            type="button"
            aria-pressed={liveFeedRequested}
            onClick={() => setLiveFeedRequested((current) => !current)}
          >
            Live Radar Feed
          </button>
          <span aria-live="polite">
            {radarFeedStatusLabel(radarFeedStatus)}
          </span>
        </div>
      </div>
      <div className="city-mesh__canvas">
        {mode === "single" ? (
          <SingleNodeDiagram targets={snapshot.targets} />
        ) : (
          <MeshDiagram count={nodeCount} emergency={emergency} />
        )}
        <div className="city-mesh__telemetry" aria-live="polite">
          <span>
            <b>{mode === "single" ? 1 : nodeCount}</b> active nodes
          </span>
          <span>
            <b>{snapshot.activeSignalPhase}</b> active phase
          </span>
          <span>
            <b>{Math.round(snapshot.corridorPressure * 100)}%</b> pressure
          </span>
        </div>
      </div>
      {mode === "mesh" && !compact ? (
        <div className="city-mesh__controls">
          <div className="city-mesh__density" aria-label="Mesh density">
            <button
              type="button"
              aria-pressed={nodeCount === 16}
              onClick={() => setNodeCount(16)}
            >
              16 nodes
            </button>
            <button
              type="button"
              aria-pressed={nodeCount === 64}
              onClick={() => setNodeCount(64)}
            >
              64 nodes
            </button>
          </div>
          <button
            className="city-mesh__emergency"
            type="button"
            aria-pressed={emergency}
            onClick={() => setEmergency((active) => !active)}
          >
            {emergency
              ? "Emergency corridor active"
              : "Run emergency preemption"}
          </button>
          <ul className="city-mesh__legend" aria-label="Queue pressure legend">
            <li>
              <i className="city-mesh__key city-mesh__key--nominal" />
              Nominal
            </li>
            <li>
              <i className="city-mesh__key city-mesh__key--building" />
              Building
            </li>
            <li>
              <i className="city-mesh__key city-mesh__key--critical" />
              Critical
            </li>
          </ul>
        </div>
      ) : null}
    </section>
  );
}
