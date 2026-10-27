"use client";

import Image from "next/image";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";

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

const DriverExperience = dynamic(
  () => import("./DriverExperience").then((module) => module.DriverExperience),
  {
    ssr: false,
    loading: () => (
      <section className="autonomy-demo__visual-loading" aria-busy="true">
        Preparing contributor map
      </section>
    ),
  },
);

const DEMO_STEPS = [
  "Fund coverage",
  "Replay capture",
  "Publish update",
  "Settle reward",
] as const;

function demoStepIndex(state: DemoState): number {
  if (state === "BASELINE") return 0;
  if (state === "MISSION_FUNDED" || state === "REPLAYING") return 1;
  if (state === "WORLD_UPDATED") return 2;
  if (state === "REWARD_QUOTED") return 3;
  return DEMO_STEPS.length;
}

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
  const [experience, setExperience] = useState<DemoExperience>("system");
  const [demoState, setDemoState] = useState<DemoState>("BASELINE");
  const [timeSeconds, setTimeSeconds] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [viewMode, setViewMode] = useState<DemoViewMode>("perspective");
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
          if (experience === "system" && demoState !== "BASELINE") {
            setDemoState("WORLD_UPDATED");
          }
        }
        return next;
      });
      animationFrame = requestAnimationFrame(advance);
    };
    animationFrame = requestAnimationFrame(advance);
    return () => cancelAnimationFrame(animationFrame);
  }, [demoState, durationSeconds, experience, playing, playbackRate]);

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
    setTimeSeconds(0);
    if (next === "system") {
      setViewMode("perspective");
      setCoordinateFrame("enu");
    }
    setExperience(next);
  };
  const changeSystemPlaying = (next: boolean) => {
    if (next && demoState === "BASELINE") return;
    if (next && timeSeconds >= durationSeconds) setTimeSeconds(0);
    if (next) setDemoState("REPLAYING");
    setPlaying(next);
  };
  const changeDriverPlaying = (next: boolean) => {
    if (next && timeSeconds >= durationSeconds) setTimeSeconds(0);
    setPlaying(next);
  };
  const currentStep = demoStepIndex(demoState);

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
            Contributor route
          </button>
          <button
            type="button"
            className={experience === "system" ? "is-active" : undefined}
            aria-pressed={experience === "system"}
            onClick={() => changeExperience("system")}
          >
            Customer workspace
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
            aria-label="System view mode"
          >
            <button
              type="button"
              className={systemMode === "replay" ? "is-active" : undefined}
              aria-pressed={systemMode === "replay"}
              onClick={() => setSystemMode("replay")}
            >
              Replay
            </button>
            <button
              type="button"
              className={systemMode === "campaign" ? "is-active" : undefined}
              aria-pressed={systemMode === "campaign"}
              onClick={() => setSystemMode("campaign")}
            >
              Coverage request
            </button>
          </div>
        )}
        <ol className="autonomy-demo__guide" aria-label="Guided demo progress">
          {DEMO_STEPS.map((step, index) => (
            <li
              key={step}
              data-status={
                index < currentStep
                  ? "complete"
                  : index === currentStep
                    ? "current"
                    : "upcoming"
              }
              aria-current={index === currentStep ? "step" : undefined}
            >
              <span aria-hidden="true" />
              <span className="autonomy-demo__guide-label">{step}</span>
            </li>
          ))}
        </ol>
      </header>

      {experience === "driver" ? (
        <DriverExperience
          bundle={missionBundle}
          timeSeconds={timeSeconds}
          durationSeconds={missionBundle.session_metadata.duration_s}
          playing={playing}
          viewMode={viewMode}
          worldUpdated={timeSeconds >= durationSeconds}
          onPlayingChange={changeDriverPlaying}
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
          onPlayingChange={changeSystemPlaying}
          onPlaybackRateChange={setPlaybackRate}
          onFund={() => {
            setDemoState("MISSION_FUNDED");
            setSystemMode("replay");
            setTimeSeconds(0);
          }}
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
