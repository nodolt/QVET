"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { DemoMissionRail, type DemoState } from "./DemoMissionRail";
import { DemoTimeline } from "./DemoTimeline";
import { DemoViewport } from "./DemoViewport";
import {
  parseDemoBundle,
  type DemoBundle,
  type DemoCoordinateFrame,
  type DemoViewMode,
} from "./types";

function nearestSample(bundle: DemoBundle, timeSeconds: number) {
  return bundle.trajectory.reduce((nearest, sample) =>
    Math.abs(sample.time_s - timeSeconds) <
    Math.abs(nearest.time_s - timeSeconds)
      ? sample
      : nearest,
  );
}

export function AutonomyDemo() {
  const [bundle, setBundle] = useState<DemoBundle | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [demoState, setDemoState] = useState<DemoState>("BASELINE");
  const [timeSeconds, setTimeSeconds] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [viewMode, setViewMode] = useState<DemoViewMode>("bev");
  const [coordinateFrame, setCoordinateFrame] =
    useState<DemoCoordinateFrame>("enu");
  const lastFrame = useRef<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/autonomy/demo-bundle.json", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok)
          throw new Error(`Demo bundle returned HTTP ${response.status}`);
        return response.json();
      })
      .then((payload: unknown) => setBundle(parseDemoBundle(payload)))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Demo bundle could not be loaded",
          );
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!playing) {
      lastFrame.current = null;
      return;
    }
    let animationFrame = 0;
    const advance = (now: number) => {
      const previous = lastFrame.current ?? now;
      lastFrame.current = now;
      setTimeSeconds((current) => {
        const next = Math.min(
          10,
          current + ((now - previous) / 1_000) * playbackRate,
        );
        if (next >= 10) {
          setPlaying(false);
          setDemoState("WORLD_UPDATED");
        }
        return next;
      });
      animationFrame = requestAnimationFrame(advance);
    };
    animationFrame = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(animationFrame);
  }, [playing, playbackRate]);

  useEffect(() => {
    if (demoState !== "WORLD_UPDATED") return;
    const timer = window.setTimeout(() => setDemoState("REWARD_QUOTED"), 450);
    return () => window.clearTimeout(timer);
  }, [demoState]);

  const sample = useMemo(
    () => (bundle ? nearestSample(bundle, timeSeconds) : null),
    [bundle, timeSeconds],
  );

  if (loadError) {
    return (
      <main className="autonomy-demo autonomy-demo--message">
        <h1>Autonomy demo unavailable</h1>
        <p>{loadError}</p>
      </main>
    );
  }
  if (!bundle || !sample) {
    return (
      <main className="autonomy-demo autonomy-demo--message">
        <h1>Loading verified autonomy pipeline...</h1>
      </main>
    );
  }

  const worldUpdated =
    demoState === "WORLD_UPDATED" ||
    demoState === "REWARD_QUOTED" ||
    demoState === "SETTLED";
  const handlePlaying = (next: boolean) => {
    if (demoState === "BASELINE") return;
    if (next && timeSeconds >= 10) setTimeSeconds(0);
    if (next) setDemoState("REPLAYING");
    setPlaying(next);
  };

  return (
    <main className="autonomy-demo">
      <h1 className="visually-hidden">QVET Autonomy operational demo</h1>
      <header className="autonomy-demo__topbar">
        <Link href="/autonomy" className="autonomy-demo__brand">
          QVET / AUTONOMY
        </Link>
        <div>
          <span>SESSION SHA-256</span>
          <code title={bundle.session_metadata.mcap_sha256}>
            {bundle.session_metadata.mcap_sha256}
          </code>
        </div>
        <div>
          <span>ACTIVE H3 / R{bundle.target_h3_cell.resolution}</span>
          <strong>{bundle.target_h3_cell.index}</strong>
        </div>
        <div>
          <span>SOLANA</span>
          <strong>DEVNET / MOCK</strong>
        </div>
        <div
          className="autonomy-demo__view-controls"
          role="group"
          aria-label="Viewport mode"
        >
          <button
            type="button"
            className={viewMode === "bev" ? "is-active" : undefined}
            aria-pressed={viewMode === "bev"}
            onClick={() => setViewMode("bev")}
          >
            2D BEV
          </button>
          <button
            type="button"
            className={viewMode === "perspective" ? "is-active" : undefined}
            aria-pressed={viewMode === "perspective"}
            onClick={() => setViewMode("perspective")}
          >
            3D Perspective
          </button>
        </div>
        <div
          className="autonomy-demo__frame-controls"
          role="group"
          aria-label="Coordinate frame"
        >
          {(
            [
              ["sensor", "Sensor frame"],
              ["body", "Body frame"],
              ["enu", "Local ENU"],
              ["worldgraph", "WorldGraph frame"],
            ] as const
          ).map(([frame, label]) => (
            <button
              key={frame}
              type="button"
              className={coordinateFrame === frame ? "is-active" : undefined}
              aria-label={label}
              aria-pressed={coordinateFrame === frame}
              onClick={() => setCoordinateFrame(frame)}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      <section className="autonomy-demo__workspace">
        <div className="autonomy-demo__stage">
          <DemoViewport
            timeSeconds={timeSeconds}
            trajectory={bundle.trajectory}
            radarFrames={bundle.radar_frames}
            features={bundle.world_after.features}
            worldUpdated={worldUpdated}
            viewMode={viewMode}
            coordinateFrame={coordinateFrame}
          />
          <div className="autonomy-demo__telemetry" aria-live="off">
            <div>
              <span>SPEED</span>
              <strong>{sample.speed_mps.toFixed(1)} m/s</strong>
            </div>
            <div>
              <span>ACCEL</span>
              <strong>{sample.acceleration_mps2.toFixed(1)} m/s²</strong>
            </div>
            <div>
              <span>YAW RATE</span>
              <strong>{sample.yaw_rate_rps.toFixed(2)} rad/s</strong>
            </div>
            <div>
              <span>WORLD</span>
              <strong>
                v
                {worldUpdated
                  ? bundle.world_after.version
                  : bundle.world_before.version}
              </strong>
            </div>
          </div>
          <DemoTimeline
            timeSeconds={timeSeconds}
            playing={playing}
            playbackRate={playbackRate}
            trajectory={bundle.trajectory}
            onTimeChange={(value) => {
              setTimeSeconds(value);
              setPlaying(false);
            }}
            onPlayingChange={handlePlaying}
            onPlaybackRateChange={setPlaybackRate}
          />
        </div>
        <DemoMissionRail
          bundle={bundle}
          state={demoState}
          onFund={() => setDemoState("MISSION_FUNDED")}
          onSettled={() => setDemoState("SETTLED")}
        />
      </section>
      <div className="autonomy-demo__provenance">
        Bundle payload SHA-256: {bundle.bundle_payload_sha256}
      </div>
    </main>
  );
}
