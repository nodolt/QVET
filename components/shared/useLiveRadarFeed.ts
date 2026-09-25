"use client";

import { useEffect, useState } from "react";

import { prefersReducedMotion } from "@/lib/performance";

export type LiveRadarTarget = {
  targetId: string;
  x: number;
  y: number;
  z: number;
  velocityMps: number;
};

type LiveRadarSnapshot = {
  sequence: number;
  source: "physical-radar" | "simulated";
  activeSignalPhase: number;
  corridorPressure: number;
  targets: readonly LiveRadarTarget[];
};

export type RadarFeedStatus = "replay" | "connecting" | "live" | "fallback";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function finiteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function parseTarget(value: unknown): LiveRadarTarget | null {
  if (!isRecord(value)) return null;
  const { targetId, x, y, z, velocityMps } = value;
  if (
    typeof targetId !== "string" ||
    !finiteNumber(x) ||
    !finiteNumber(y) ||
    !finiteNumber(z) ||
    !finiteNumber(velocityMps)
  ) {
    return null;
  }
  return { targetId, x, y, z, velocityMps };
}

function parseSnapshot(payload: string): LiveRadarSnapshot | null {
  let value: unknown;
  try {
    value = JSON.parse(payload);
  } catch {
    return null;
  }
  if (!isRecord(value) || value.schema !== "qvet.digital-twin.v1") return null;
  if (
    !finiteNumber(value.sequence) ||
    (value.source !== "physical-radar" && value.source !== "simulated") ||
    !finiteNumber(value.activeSignalPhase) ||
    !finiteNumber(value.corridorPressure) ||
    !Array.isArray(value.targets)
  ) {
    return null;
  }
  const targets = value.targets.map(parseTarget);
  if (targets.some((target) => target === null)) return null;
  return {
    sequence: value.sequence,
    source: value.source,
    activeSignalPhase: value.activeSignalPhase,
    corridorPressure: value.corridorPressure,
    targets: targets.filter((target) => target !== null),
  };
}

function replaySnapshot(sequence: number): LiveRadarSnapshot {
  const targets = Array.from({ length: 12 }, (_, index) => {
    const lane = index % 4;
    const progression =
      ((sequence * (0.55 + lane * 0.08) + index * 7.25 + 42) % 72) - 36;
    const lateral = [-5.4, -1.8, 1.8, 5.4][lane] ?? 0;
    return {
      targetId: `REPLAY-${String(index + 1).padStart(2, "0")}`,
      x: lane % 2 ? progression : lateral,
      y: lane % 2 ? lateral : progression,
      z: 0.8 + (index % 3) * 0.15,
      velocityMps: 5.5 + ((index * 13 + 42) % 70) / 10,
    };
  });
  return {
    sequence,
    source: "simulated",
    activeSignalPhase: [2, 6, 4, 8][Math.floor(sequence / 80) % 4] ?? 2,
    corridorPressure: Math.max(
      0,
      Math.min(1, 0.45 + 0.18 * Math.sin((sequence + 42) / 18)),
    ),
    targets,
  };
}

export function useLiveRadarFeed(
  liveRequested: boolean,
  endpoint = "ws://localhost:8765",
) {
  const [snapshot, setSnapshot] = useState<LiveRadarSnapshot>(() =>
    replaySnapshot(0),
  );
  const [status, setStatus] = useState<RadarFeedStatus>("replay");

  useEffect(() => {
    let disposed = false;
    let replayTimer: ReturnType<typeof setInterval> | null = null;
    let connectionTimer: ReturnType<typeof setTimeout> | null = null;
    let statusTimer: ReturnType<typeof setTimeout> | null = null;
    let socket: WebSocket | null = null;
    let replaySequence = 0;

    const startReplay = (nextStatus: RadarFeedStatus) => {
      if (disposed || replayTimer !== null) return;
      setStatus(nextStatus);
      if (prefersReducedMotion()) {
        setSnapshot(replaySnapshot(replaySequence));
        return;
      }
      replayTimer = setInterval(() => {
        replaySequence += 1;
        setSnapshot(replaySnapshot(replaySequence));
      }, 100);
    };

    if (!liveRequested) {
      startReplay("replay");
    } else {
      statusTimer = setTimeout(() => setStatus("connecting"), 0);
      socket = new WebSocket(endpoint);
      connectionTimer = setTimeout(() => socket?.close(), 1_500);
      socket.addEventListener("open", () => {
        if (connectionTimer !== null) clearTimeout(connectionTimer);
        setStatus("live");
      });
      socket.addEventListener("message", (event) => {
        if (typeof event.data !== "string") return;
        const next = parseSnapshot(event.data);
        if (next !== null) {
          replaySequence = next.sequence;
          setSnapshot(next);
        }
      });
      socket.addEventListener("close", () => startReplay("fallback"));
      socket.addEventListener("error", () => socket?.close());
    }

    return () => {
      disposed = true;
      if (connectionTimer !== null) clearTimeout(connectionTimer);
      if (statusTimer !== null) clearTimeout(statusTimer);
      if (replayTimer !== null) clearInterval(replayTimer);
      socket?.close();
    };
  }, [endpoint, liveRequested]);

  return { snapshot, status };
}

export function radarFeedStatusLabel(status: RadarFeedStatus): string {
  if (status === "live") return "Live sensor link";
  if (status === "connecting") return "Connecting";
  if (status === "fallback") return "Replay fallback";
  return "Deterministic replay";
}
