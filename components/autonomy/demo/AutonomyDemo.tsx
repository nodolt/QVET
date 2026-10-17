"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { DriverExperience } from "./DriverExperience";
import type { DemoState } from "./DemoMissionRail";
import { SystemExperience } from "./SystemExperience";
import {
  parseDemoBundle,
  type DemoBundle,
  type DemoCoordinateFrame,
  type DemoSystemMode,
  type DemoViewMode,
} from "./types";

type DemoExperience = "driver" | "system";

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
  const [experience, setExperience] = useState<DemoExperience>("driver");
  const [demoState, setDemoState] = useState<DemoState>("BASELINE");
  const [timeSeconds, setTimeSeconds] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [viewMode, setViewMode] = useState<DemoViewMode>("bev");
  const [coordinateFrame, setCoordinateFrame] =
    useState<DemoCoordinateFrame>("enu");
  const [systemMode, setSystemMode] = useState<DemoSystemMode>("replay");
  const lastFrame = useRef<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchDemoBundle("/autonomy/demo-bundle.json", controller.signal)
      .then(setBundle)
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Demo bundles could not be loaded",
          );
        }
      });
    return () => controller.abort();
  }, []);

  const durationSeconds = Math.max(
    0.001,
    bundle?.session_metadata.duration_s ?? 10,
  );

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
          durationSeconds,
          current + ((now - previous) / 1_000) * playbackRate,
        );
        if (next >= durationSeconds) {
          setPlaying(false);
          setDemoState("WORLD_UPDATED");
        }
        return next;
      });
      animationFrame = requestAnimationFrame(advance);
    };
    animationFrame = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(animationFrame);
  }, [durationSeconds, playing, playbackRate]);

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
        <Link href="/autonomy">Return to QVET Autonomy</Link>
      </main>
    );
  }
  if (!bundle || !sample) {
    return (
      <main
        className="autonomy-demo autonomy-demo--loading"
        aria-busy="true"
        aria-labelledby="autonomy-demo-loading-title"
      >
        <div className="autonomy-demo__loading-head">
          <Image
            src="/logo-button.svg"
            alt="QVET"
            width={233}
            height={78}
            priority
          />
          <p id="autonomy-demo-loading-title">Preparing environment view</p>
        </div>
        <div className="autonomy-demo__loading-grid" aria-hidden="true">
          <span />
          <span />
        </div>
      </main>
    );
  }

  const missionBundle = bundle;
  const worldUpdated =
    demoState === "WORLD_UPDATED" ||
    demoState === "REWARD_QUOTED" ||
    demoState === "SETTLED";

  const changeExperience = (next: DemoExperience) => {
    setPlaying(false);
    lastFrame.current = null;
    if (next === "system") {
      setViewMode("perspective");
      setCoordinateFrame("enu");
    }
    setExperience(next);
  };
  const changePlaying = (next: boolean) => {
    if (next && timeSeconds >= durationSeconds) setTimeSeconds(0);
    if (next) setDemoState("REPLAYING");
    setPlaying(next);
  };

  return (
    <main className="autonomy-demo" data-experience={experience}>
      <h1 className="visually-hidden">QVET Autonomy operational demo</h1>
      <header className="autonomy-demo__topbar">
        <Link href="/autonomy" className="autonomy-demo__brand">
          <Image
            src="/logo-button.svg"
            alt="QVET"
            width={233}
            height={78}
            priority
          />
        </Link>
        <div
          className="autonomy-demo__experience"
          role="group"
          aria-label="Demo view"
        >
          <button
            type="button"
            className={experience === "driver" ? "is-active" : undefined}
            aria-pressed={experience === "driver"}
            onClick={() => changeExperience("driver")}
          >
            Driver view
          </button>
          <button
            type="button"
            className={experience === "system" ? "is-active" : undefined}
            aria-pressed={experience === "system"}
            onClick={() => changeExperience("system")}
          >
            Environment view
          </button>
        </div>
        {experience === "driver" && (
          <div
            className="autonomy-demo__map-view"
            role="group"
            aria-label="Map view"
          >
            <button
              type="button"
              className={viewMode === "bev" ? "is-active" : undefined}
              aria-pressed={viewMode === "bev"}
              onClick={() => setViewMode("bev")}
            >
              2D map
            </button>
            <button
              type="button"
              className={viewMode === "perspective" ? "is-active" : undefined}
              aria-pressed={viewMode === "perspective"}
              onClick={() => setViewMode("perspective")}
            >
              3D map
            </button>
          </div>
        )}
        {experience === "system" && (
          <div
            className="autonomy-demo__system-mode"
            role="group"
            aria-label="Environment view mode"
          >
            <button
              type="button"
              className={systemMode === "replay" ? "is-active" : undefined}
              aria-pressed={systemMode === "replay"}
              onClick={() => setSystemMode("replay")}
            >
              Scene replay
            </button>
            <button
              type="button"
              className={systemMode === "campaign" ? "is-active" : undefined}
              aria-pressed={systemMode === "campaign"}
              onClick={() => setSystemMode("campaign")}
            >
              Coverage planner
            </button>
          </div>
        )}
        <div className="autonomy-demo__topbar-status">
          <span>Interactive scenario</span>
          <strong>Route, environment update, settlement</strong>
        </div>
      </header>

      {experience === "driver" ? (
        <DriverExperience
          bundle={missionBundle}
          timeSeconds={timeSeconds}
          durationSeconds={missionBundle.session_metadata.duration_s}
          playing={playing}
          viewMode={viewMode}
          worldUpdated={worldUpdated}
          onPlayingChange={changePlaying}
          onTimeChange={(value) => {
            setTimeSeconds(value);
            setPlaying(false);
          }}
          onOpenEnvironmentView={() => changeExperience("system")}
        />
      ) : (
        <SystemExperience
          missionBundle={missionBundle}
          systemMode={systemMode}
          demoState={demoState}
          timeSeconds={timeSeconds}
          durationSeconds={durationSeconds}
          playing={playing}
          playbackRate={playbackRate}
          viewMode={viewMode}
          coordinateFrame={coordinateFrame}
          sample={sample}
          worldUpdated={worldUpdated}
          onViewModeChange={setViewMode}
          onCoordinateFrameChange={setCoordinateFrame}
          onTimeChange={(value) => {
            setTimeSeconds(value);
            setPlaying(false);
          }}
          onPlayingChange={changePlaying}
          onPlaybackRateChange={setPlaybackRate}
          onFund={() => setDemoState("MISSION_FUNDED")}
          onSettled={() => setDemoState("SETTLED")}
        />
      )}
    </main>
  );
}

async function fetchDemoBundle(
  path: string,
  signal: AbortSignal,
): Promise<DemoBundle> {
  const response = await fetch(path, { signal });
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  const payload: unknown = await response.json();
  return parseDemoBundle(payload);
}
