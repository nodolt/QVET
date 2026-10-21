"use client";

import type { DemoTrajectorySample } from "./types";

interface DemoTimelineProps {
  timeSeconds: number;
  playing: boolean;
  playbackRate: number;
  durationSeconds: number;
  showBehaviorCallouts: boolean;
  trajectory: readonly DemoTrajectorySample[];
  playbackDisabled?: boolean;
  disabledReason?: string;
  onTimeChange: (value: number) => void;
  onPlayingChange: (value: boolean) => void;
  onPlaybackRateChange: (value: number) => void;
}

function graphPoints(
  trajectory: readonly DemoTrajectorySample[],
  key: "speed_mps" | "acceleration_mps2",
  durationSeconds: number,
): string {
  const max = key === "speed_mps" ? 12 : 6;
  return trajectory
    .map((sample) => {
      const x = (sample.time_s / durationSeconds) * 100;
      const value = sample[key];
      const y =
        key === "speed_mps" ? 32 - (value / max) * 24 : 50 - (value / max) * 12;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
}

export function DemoTimeline({
  timeSeconds,
  playing,
  playbackRate,
  durationSeconds,
  showBehaviorCallouts,
  trajectory,
  playbackDisabled = false,
  disabledReason,
  onTimeChange,
  onPlayingChange,
  onPlaybackRateChange,
}: DemoTimelineProps) {
  return (
    <section
      className="autonomy-demo__timeline"
      aria-label="Synchronized session playback"
    >
      <div className="autonomy-demo__timeline-controls">
        {playbackDisabled && disabledReason ? (
          <p className="autonomy-demo__timeline-guidance" id="replay-guidance">
            {disabledReason}
          </p>
        ) : null}
        <button
          type="button"
          className="autonomy-demo__timeline-play"
          aria-label={
            playing
              ? "Pause"
              : timeSeconds >= durationSeconds
                ? "Replay"
                : "Play"
          }
          aria-describedby={
            playbackDisabled && disabledReason ? "replay-guidance" : undefined
          }
          disabled={playbackDisabled}
          onClick={() => onPlayingChange(!playing)}
        >
          <span aria-hidden="true">{playing ? "Ⅱ" : "▶"}</span>
          {playing
            ? "Pause"
            : timeSeconds >= durationSeconds
              ? "Replay"
              : "Play"}
        </button>
        {[0.5, 1, 2].map((rate) => (
          <button
            type="button"
            key={rate}
            className={rate === playbackRate ? "is-active" : undefined}
            onClick={() => onPlaybackRateChange(rate)}
            aria-pressed={rate === playbackRate}
          >
            {rate}x
          </button>
        ))}
        <strong>{timeSeconds.toFixed(1)} s</strong>
      </div>
      <div className="autonomy-demo__chart">
        <svg
          viewBox="0 0 100 56"
          preserveAspectRatio="none"
          role="img"
          aria-label="Speed and acceleration over ten seconds"
        >
          <line x1="0" y1="32" x2="100" y2="32" className="chart-rule" />
          <line x1="0" y1="50" x2="100" y2="50" className="chart-rule" />
          <polyline
            points={graphPoints(trajectory, "speed_mps", durationSeconds)}
            className="chart-speed"
          />
          <polyline
            points={graphPoints(
              trajectory,
              "acceleration_mps2",
              durationSeconds,
            )}
            className="chart-accel"
          />
          <line
            x1={(timeSeconds / durationSeconds) * 100}
            y1="0"
            x2={(timeSeconds / durationSeconds) * 100}
            y2="56"
            className="chart-playhead"
          />
          {showBehaviorCallouts && (
            <>
              <line x1="58" y1="0" x2="58" y2="56" className="chart-event" />
              <line x1="77" y1="0" x2="77" y2="56" className="chart-event" />
            </>
          )}
        </svg>
        {showBehaviorCallouts ? (
          <>
            <span
              className={
                timeSeconds >= 5.8 && timeSeconds < 7.5
                  ? "event-callout is-active"
                  : "event-callout"
              }
            >
              5.8s DECELERATE
            </span>
            <span
              className={
                timeSeconds >= 7.7 && timeSeconds < 8.5
                  ? "event-callout is-active"
                  : "event-callout"
              }
            >
              7.7s STOP
            </span>
          </>
        ) : (
          <span className="event-callout is-active">
            APPLANIX + NAVTECH SOURCE CLOCK
          </span>
        )}
      </div>
      <input
        className="autonomy-demo__scrubber"
        type="range"
        min="0"
        max={durationSeconds}
        step="0.01"
        value={timeSeconds}
        onChange={(event) => onTimeChange(Number(event.target.value))}
        aria-label="Session time"
        aria-valuetext={`${timeSeconds.toFixed(1)} seconds`}
        disabled={playbackDisabled}
      />
    </section>
  );
}
