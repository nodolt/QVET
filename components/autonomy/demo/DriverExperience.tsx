"use client";

import { useState } from "react";

import { formatUsdcAtomic } from "@/lib/autonomy/format";

import { DriverMap } from "./DriverMap";
import {
  CITY_EARNING_ZONES,
  DRIVER_ROUTES,
  earnedRouteRewardAtomic,
  priorityEarningZones,
  routeProgressAtPlaybackTime,
  type DriverTaskMode,
  type DriverRouteId,
} from "./driver-data";
import type { DemoBundle, DemoViewMode } from "./types";

interface DriverExperienceProps {
  readonly bundle: DemoBundle;
  readonly timeSeconds: number;
  readonly durationSeconds: number;
  readonly playing: boolean;
  readonly viewMode: DemoViewMode;
  readonly worldUpdated: boolean;
  readonly onPlayingChange: (playing: boolean) => void;
  readonly onTimeChange: (timeSeconds: number) => void;
  readonly onOpenEnvironmentView: () => void;
}

const PRIORITY_NEARBY_ZONES = priorityEarningZones(6);

export function DriverExperience({
  bundle,
  timeSeconds,
  durationSeconds,
  playing,
  viewMode,
  worldUpdated,
  onPlayingChange,
  onTimeChange,
  onOpenEnvironmentView,
}: DriverExperienceProps) {
  const [taskMode, setTaskMode] = useState<DriverTaskMode>("pickup");
  const [selectedRoute, setSelectedRoute] = useState<DriverRouteId>("coverage");
  const selected = DRIVER_ROUTES[selectedRoute];
  const progress = routeProgressAtPlaybackTime(
    selected.coordinates,
    Math.min(1, timeSeconds / durationSeconds),
  );
  const earnedAtomic = earnedRouteRewardAtomic(selectedRoute, progress);
  const remainingDistanceMeters = Math.max(
    0,
    Math.round(selected.distanceMeters * (1 - progress)),
  );
  const contributorPayout =
    bundle.mission_and_reward.fee_breakdown.contributor_payout_atomic;
  const treasuryFee =
    bundle.mission_and_reward.fee_breakdown.treasury_fee_atomic;

  const togglePlayback = () => {
    if (worldUpdated) onTimeChange(0);
    onPlayingChange(!playing);
  };

  return (
    <section className="qvet-driver" aria-label="Driver route incentive demo">
      <DriverMap
        progress={progress}
        selectedRoute={selectedRoute}
        viewMode={viewMode}
        showRoute={taskMode === "pickup"}
        taskMode={taskMode}
      />

      <div className="qvet-driver__online" aria-label="Driver availability">
        <span className="qvet-driver__online-dot" />
        Online
      </div>

      <div className="qvet-driver__balance" aria-live="polite">
        <span>Coverage earnings</span>
        <strong data-testid="driver-earnings">
          ${formatUsdcAtomic(earnedAtomic)}
        </strong>
        <small>
          {earnedAtomic > 0 ? "Collecting along route" : "Starts at $0.00"}
        </small>
      </div>

      <div
        className="qvet-driver__task-switch"
        role="group"
        aria-label="Driver task"
      >
        <button
          type="button"
          className={taskMode === "pickup" ? "is-active" : undefined}
          aria-pressed={taskMode === "pickup"}
          onClick={() => setTaskMode("pickup")}
        >
          Rider pickup
        </button>
        <button
          type="button"
          className={taskMode === "earn" ? "is-active" : undefined}
          aria-pressed={taskMode === "earn"}
          onClick={() => setTaskMode("earn")}
        >
          Earn nearby
        </button>
      </div>

      {playing && (
        <div className="qvet-driver__navigation" aria-live="polite">
          <span aria-hidden="true">↑</span>
          <div>
            <small>
              {taskMode === "pickup" ? "Route guidance" : "Coverage drive"}
            </small>
            <strong>
              {taskMode === "pickup"
                ? "Continue toward the next coverage zone"
                : "Continue through the highlighted earning area"}
            </strong>
          </div>
          <b>
            {remainingDistanceMeters >= 1_000
              ? `${(remainingDistanceMeters / 1_000).toFixed(1)} km`
              : `${remainingDistanceMeters} m`}
          </b>
        </div>
      )}

      <aside
        className={
          playing ? "qvet-driver__sheet is-navigating" : "qvet-driver__sheet"
        }
        aria-live="polite"
      >
        {taskMode === "pickup" ? (
          <>
            <header className="qvet-driver__sheet-head">
              <div>
                <span>Rider pickup</span>
                <h2>Choose your route</h2>
              </div>
              <div className="qvet-driver__pickup-time">
                <strong>8 min</strong>
                <span>to rider</span>
              </div>
            </header>

            <div className="qvet-driver__route-options">
              {[DRIVER_ROUTES.fastest, DRIVER_ROUTES.coverage].map((route) => (
                <button
                  key={route.id}
                  type="button"
                  className={
                    selectedRoute === route.id ? "is-selected" : undefined
                  }
                  aria-pressed={selectedRoute === route.id}
                  onClick={() => {
                    setSelectedRoute(route.id);
                    onTimeChange(0);
                  }}
                >
                  <span>
                    <strong>{route.label}</strong>
                    <small>
                      {Math.round(route.durationSeconds / 60)} min /{" "}
                      {(route.distanceMeters / 1_000).toFixed(1)} km
                    </small>
                  </span>
                  <b>
                    {route.rewardAtomic > 0
                      ? `+$${formatUsdcAtomic(route.rewardAtomic)}`
                      : "Direct"}
                  </b>
                </button>
              ))}
            </div>
          </>
        ) : (
          <>
            <header className="qvet-driver__sheet-head">
              <div>
                <span>No active ride</span>
                <h2>Paid coverage near you</h2>
              </div>
              <strong>{CITY_EARNING_ZONES.length} zones</strong>
            </header>
            <ul className="qvet-driver__zones">
              {PRIORITY_NEARBY_ZONES.map((zone) => (
                <li key={zone.cell}>
                  <span>
                    <strong>{zone.roadNames[0] ?? zone.areaLabel}</strong>
                    <small>
                      {Math.round(zone.freshness * 100)}% fresh /{" "}
                      {Math.round(zone.coverageScore * 100)}% covered /{" "}
                      {zone.lastUpdatedDays}d
                    </small>
                  </span>
                  <b>+${formatUsdcAtomic(zone.rewardAtomic)}</b>
                </li>
              ))}
            </ul>
          </>
        )}

        <div className="qvet-driver__playback">
          <button
            type="button"
            className="qvet-driver__play"
            onClick={togglePlayback}
            aria-label={playing ? "Pause route preview" : "Play route preview"}
          >
            <span aria-hidden="true">{playing ? "II" : "PLAY"}</span>
            {playing
              ? "Pause preview"
              : worldUpdated
                ? "Replay route"
                : selected.rewardAtomic > 0
                  ? `Preview +$${formatUsdcAtomic(selected.rewardAtomic)} route`
                  : "Preview fastest route"}
          </button>
          <div className="qvet-driver__progress">
            <span style={{ width: `${progress * 100}%` }} />
          </div>
          <small>
            {timeSeconds.toFixed(1)} / {durationSeconds.toFixed(1)} sec replay
          </small>
        </div>

        {worldUpdated && selected.rewardAtomic > 0 && (
          <div className="qvet-driver__payout">
            <div>
              <span>Coverage confirmed</span>
              <strong>+${formatUsdcAtomic(earnedAtomic)} earned</strong>
            </div>
            <dl>
              <div>
                <dt>Driver payout</dt>
                <dd>${formatUsdcAtomic(contributorPayout)}</dd>
              </div>
              <div>
                <dt>Network fee</dt>
                <dd>${formatUsdcAtomic(treasuryFee)}</dd>
              </div>
            </dl>
            <button type="button" onClick={onOpenEnvironmentView}>
              View environment update
            </button>
          </div>
        )}
      </aside>
    </section>
  );
}
