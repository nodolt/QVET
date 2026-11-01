"use client";

import dynamic from "next/dynamic";
import { useCallback, useMemo, useState } from "react";

import {
  DemoMissionRail,
  type DemoState,
  type FundingMethod,
} from "./DemoMissionRail";
import { DemoTimeline } from "./DemoTimeline";
import { SystemReplayMap } from "./SystemReplayMap";
import {
  DRIVER_ROUTES,
  RIDE_COVERAGE_ZONES,
  trajectoryAlongRoute,
} from "./driver-data";
import type {
  DemoBundle,
  DemoCoordinateFrame,
  DemoSystemMode,
  DemoTrajectorySample,
  DemoViewMode,
} from "./types";

const CampaignPlannerMap = dynamic(
  () =>
    import("./CampaignPlannerMap").then((module) => module.CampaignPlannerMap),
  {
    ssr: false,
    loading: () => (
      <div className="autonomy-demo__visual-loading" aria-busy="true">
        Preparing coverage map
      </div>
    ),
  },
);

const DemoViewport = dynamic(
  () => import("./DemoViewport").then((module) => module.DemoViewport),
  {
    ssr: false,
    loading: () => (
      <div className="autonomy-demo__visual-loading" aria-busy="true">
        Preparing vehicle view
      </div>
    ),
  },
);

interface SystemExperienceProps {
  readonly missionBundle: DemoBundle;
  readonly systemMode: DemoSystemMode;
  readonly demoState: DemoState;
  readonly timeSeconds: number;
  readonly durationSeconds: number;
  readonly playing: boolean;
  readonly playbackRate: number;
  readonly viewMode: DemoViewMode;
  readonly coordinateFrame: DemoCoordinateFrame;
  readonly sample: DemoTrajectorySample;
  readonly worldUpdated: boolean;
  readonly onViewModeChange: (viewMode: DemoViewMode) => void;
  readonly onCoordinateFrameChange: (frame: DemoCoordinateFrame) => void;
  readonly onTimeChange: (timeSeconds: number) => void;
  readonly onPlayingChange: (playing: boolean) => void;
  readonly onPlaybackRateChange: (rate: number) => void;
  readonly onFund: () => void;
  readonly onSettled: () => void;
}

export function SystemExperience({
  missionBundle,
  systemMode,
  demoState,
  timeSeconds,
  durationSeconds,
  playing,
  playbackRate,
  viewMode,
  coordinateFrame,
  sample,
  worldUpdated,
  onViewModeChange,
  onCoordinateFrameChange,
  onTimeChange,
  onPlayingChange,
  onPlaybackRateChange,
  onFund,
  onSettled,
}: SystemExperienceProps) {
  const [selectedCells, setSelectedCells] = useState<ReadonlySet<string>>(
    () => new Set(RIDE_COVERAGE_ZONES.map((zone) => zone.cell)),
  );
  const [funding, setFunding] = useState<FundingMethod | null>(null);
  const toggleCell = useCallback(
    (cell: string) => {
      if (demoState !== "BASELINE" || funding !== null) return;
      setSelectedCells((current) => {
        const next = new Set(current);
        if (next.has(cell)) next.delete(cell);
        else next.add(cell);
        return next;
      });
    },
    [demoState, funding],
  );
  const activeRadarFrame = missionBundle.radar_frames.reduce(
    (nearest, frame) =>
      Math.abs(frame.time_s - timeSeconds) <
      Math.abs(nearest.time_s - timeSeconds)
        ? frame
        : nearest,
  );
  const visualTrajectory = useMemo(
    () =>
      trajectoryAlongRoute(missionBundle.trajectory, DRIVER_ROUTES.coverage),
    [missionBundle.trajectory],
  );
  const h3PlaybackProgress = worldUpdated ? 1 : timeSeconds / durationSeconds;
  const fundCampaign = () => {
    onFund();
  };

  return (
    <section
      className="autonomy-demo__system"
      data-system-mode={systemMode}
      aria-label="Environment intelligence view"
    >
      <div className="autonomy-demo__workspace">
        <div className="autonomy-demo__stage">
          {systemMode === "replay" ? (
            <>
              <details className="autonomy-demo__viewport-tools">
                <summary>View controls</summary>
                <div className="autonomy-demo__viewport-tools-panel">
                  <div role="group" aria-label="Viewport mode">
                    <span>Perspective</span>
                    <button
                      type="button"
                      aria-label="2D road view"
                      className={viewMode === "bev" ? "is-active" : undefined}
                      aria-pressed={viewMode === "bev"}
                      onClick={() => onViewModeChange("bev")}
                    >
                      2D
                    </button>
                    <button
                      type="button"
                      aria-label="3D perspective view"
                      className={
                        viewMode === "perspective" ? "is-active" : undefined
                      }
                      aria-pressed={viewMode === "perspective"}
                      onClick={() => onViewModeChange("perspective")}
                    >
                      3D
                    </button>
                  </div>
                  <div role="group" aria-label="Coordinate frame">
                    <span>Reference frame</span>
                    {(
                      [
                        ["body", "Vehicle 360"],
                        ["enu", "Road"],
                        ["worldgraph", "WorldGraph"],
                      ] as const
                    ).map(([frame, label]) => (
                      <button
                        key={frame}
                        type="button"
                        className={
                          coordinateFrame === frame ? "is-active" : undefined
                        }
                        aria-label={`${label} frame`}
                        aria-pressed={coordinateFrame === frame}
                        onClick={() => onCoordinateFrameChange(frame)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </details>
              {coordinateFrame === "enu" || coordinateFrame === "worldgraph" ? (
                <SystemReplayMap
                  timeSeconds={timeSeconds}
                  durationSeconds={durationSeconds}
                  viewMode={viewMode}
                  coordinateFrame={coordinateFrame}
                  radarFrame={activeRadarFrame}
                  features={missionBundle.world_after.features}
                  worldUpdated={worldUpdated}
                />
              ) : (
                <DemoViewport
                  timeSeconds={timeSeconds}
                  trajectory={visualTrajectory}
                  radarFrames={missionBundle.radar_frames}
                  features={missionBundle.world_after.features}
                  worldUpdated={worldUpdated}
                  viewMode={viewMode}
                  coordinateFrame={coordinateFrame}
                  targetH3Cell={missionBundle.target_h3_cell.index}
                  baselineFreshness={
                    missionBundle.target_h3_cell.baseline_freshness
                  }
                  refreshedFreshness={
                    missionBundle.target_h3_cell.refreshed_freshness
                  }
                  playbackProgress={h3PlaybackProgress}
                />
              )}
              <div
                className="autonomy-demo__telemetry is-overlay"
                aria-live="off"
              >
                <div>
                  <span>Speed</span>
                  <strong>{sample.speed_mps.toFixed(1)} m/s</strong>
                </div>
                <div>
                  <span>Acceleration</span>
                  <strong>{sample.acceleration_mps2.toFixed(1)} m/s^2</strong>
                </div>
                <div>
                  <span>Yaw rate</span>
                  <strong>{sample.yaw_rate_rps.toFixed(3)} rad/s</strong>
                </div>
                <div>
                  <span>Radar frame</span>
                  <strong>{activeRadarFrame.detections.length} returns</strong>
                </div>
                <div>
                  <span>World</span>
                  <strong>
                    v
                    {worldUpdated
                      ? missionBundle.world_after.version
                      : missionBundle.world_before.version}
                  </strong>
                </div>
              </div>
              <DemoTimeline
                timeSeconds={timeSeconds}
                playing={playing}
                playbackRate={playbackRate}
                durationSeconds={durationSeconds}
                showBehaviorCallouts
                trajectory={visualTrajectory}
                playbackDisabled={demoState === "BASELINE"}
                disabledReason="Fund the coverage request to unlock replay."
                onTimeChange={onTimeChange}
                onPlayingChange={onPlayingChange}
                onPlaybackRateChange={onPlaybackRateChange}
              />
            </>
          ) : (
            <div className="autonomy-campaign-stage">
              <CampaignPlannerMap
                selectedCells={selectedCells}
                onToggleCell={toggleCell}
                disabled={demoState !== "BASELINE" || funding !== null}
              />
              <div className="autonomy-campaign-stage__summary">
                <span>City coverage</span>
                <strong>{selectedCells.size} cells selected</strong>
              </div>
            </div>
          )}
        </div>
        <DemoMissionRail
          bundle={missionBundle}
          state={demoState}
          showPlanner={systemMode === "campaign"}
          selectedCells={selectedCells}
          funding={funding}
          onFundingChange={setFunding}
          onToggleCell={toggleCell}
          onSelectCells={setSelectedCells}
          onFund={fundCampaign}
          onSettled={onSettled}
        />
      </div>
    </section>
  );
}
