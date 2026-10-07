"use client";

import { useState } from "react";

import {
  BEHAVIOR_EVENTS,
  SPATIAL_PROFILES,
  TRAJECTORY_POINTS,
  type BehaviorEventV1,
} from "@/lib/autonomy/demo-data";
import { sessionSecondsFromNs } from "@/lib/autonomy/format";

export function BehaviorInspector() {
  const [selectedEvent, setSelectedEvent] = useState<BehaviorEventV1>(
    BEHAVIOR_EVENTS[1],
  );

  return (
    <section
      className="autonomy-panel"
      id="behavior"
      aria-labelledby="behavior-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 03 / 06</span>
          <h2 id="behavior-heading" className="autonomy-panel__title">
            Kinematic Behavior Extraction &amp; Privacy-Safe Aggregation
          </h2>
        </div>
        <div className="autonomy-status-badge">
          <span className="mono-label">PRIVACY INVARIANT</span>
          <strong>Zero Driver Identity Linked</strong>
        </div>
      </div>

      <p className="autonomy-panel__lede">
        Kinematic trajectories are differentiated and classified into discrete
        safety events (acceleration bursts, harsh braking, and acute
        intersection turns). Events are aggregated into 10-meter spatial
        profiles without persisting continuous vehicle routes.
      </p>

      <div className="autonomy-behavior-cards-grid">
        {BEHAVIOR_EVENTS.map((ev) => {
          const isSelected = selectedEvent.event_id === ev.event_id;
          return (
            <button
              type="button"
              key={ev.event_id}
              className={`autonomy-event-card ${isSelected ? "autonomy-event-card--selected" : ""}`}
              onClick={() => setSelectedEvent(ev)}
              aria-pressed={isSelected}
            >
              <div className="autonomy-event-card__head">
                <span
                  className={`autonomy-badge ${
                    ev.event_type === "ACCELERATE"
                      ? "autonomy-badge--nominal"
                      : ev.event_type === "DECELERATE"
                        ? "autonomy-badge--critical"
                        : "autonomy-badge--warning"
                  }`}
                >
                  {ev.event_type}
                </span>
                <span className="mono-label">
                  t = {sessionSecondsFromNs(ev.start_time_ns).toFixed(1)}s -{" "}
                  {sessionSecondsFromNs(ev.end_time_ns).toFixed(1)}s
                </span>
              </div>

              <div className="autonomy-event-card__metrics">
                <div>
                  <span className="mono-label">PEAK ACCEL</span>
                  <strong>{ev.metrics.peak_accel_mps2.toFixed(2)} m/s²</strong>
                </div>
                <div>
                  <span className="mono-label">SPEED DELTA</span>
                  <strong>{ev.metrics.speed_delta_mps.toFixed(1)} m/s</strong>
                </div>
                {ev.metrics.turn_radius_m && (
                  <div>
                    <span className="mono-label">TURN RADIUS</span>
                    <strong>{ev.metrics.turn_radius_m.toFixed(2)} m</strong>
                  </div>
                )}
                {ev.metrics.high_severity_braking === 1 && (
                  <div>
                    <span className="mono-label">SEVERITY</span>
                    <strong className="text-critical">HARSH BRAKING</strong>
                  </div>
                )}
              </div>

              <div className="autonomy-event-card__footer">
                <span className="mono-label">ID: {ev.event_id}</span>
                <span className="mono-label">
                  CONFIDENCE: {(ev.confidence * 100).toFixed(0)}%
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* Kinematic Curve Graph */}
      <div className="autonomy-kinematics-chart-wrap">
        <div className="autonomy-chart-header">
          <span className="mono-label">
            KINEMATIC PROFILE (SPEED &amp; ACCELERATION OVER TIME)
          </span>
          <div className="autonomy-chart-legend">
            <span className="autonomy-legend-item">
              <span className="autonomy-legend-color autonomy-legend-color--speed" />{" "}
              Speed (m/s)
            </span>
            <span className="autonomy-legend-item">
              <span className="autonomy-legend-color autonomy-legend-color--accel" />{" "}
              Longitudinal Accel (m/s²)
            </span>
          </div>
        </div>

        <div className="autonomy-chart-svg-container">
          <svg
            viewBox="0 0 1000 220"
            className="autonomy-chart-svg"
            preserveAspectRatio="none"
            role="img"
            aria-labelledby="kinematic-chart-title kinematic-chart-description"
          >
            <title id="kinematic-chart-title">
              Kinematic trajectory curve chart
            </title>
            <desc id="kinematic-chart-description">
              Speed and longitudinal acceleration across the deterministic
              ten-second capture, with acceleration, braking, and turn windows.
            </desc>
            {/* Horizontal Grid lines */}
            <line
              x1="0"
              y1="30"
              x2="1000"
              y2="30"
              stroke="#1f1f23"
              strokeDasharray="4 4"
            />
            <line
              x1="0"
              y1="90"
              x2="1000"
              y2="90"
              stroke="#1f1f23"
              strokeDasharray="4 4"
            />
            <line x1="0" y1="150" x2="1000" y2="150" stroke="#303036" />
            <line
              x1="0"
              y1="200"
              x2="1000"
              y2="200"
              stroke="#1f1f23"
              strokeDasharray="4 4"
            />

            {/* Zero Accel Baseline Label */}
            <text
              x="10"
              y="145"
              fill="#666"
              fontSize="10"
              fontFamily="monospace"
            >
              0 m/s² (Baseline)
            </text>
            <text
              x="10"
              y="40"
              fill="#666"
              fontSize="10"
              fontFamily="monospace"
            >
              +12 m/s (Speed) / +6 m/s²
            </text>
            <text
              x="10"
              y="210"
              fill="#666"
              fontSize="10"
              fontFamily="monospace"
            >
              -6 m/s² (Harsh Braking)
            </text>

            {/* Acceleration curve (mapped to y in [30, 210], center at 150) */}
            <path
              d={TRAJECTORY_POINTS.reduce((acc, pt, idx) => {
                const x = (pt.time_s / 10.0) * 1000;
                // accel from -6 to +6 maps to 150 - (accel/6)*60
                const y = Math.max(
                  30,
                  Math.min(210, 150 - (pt.accel_mps2 / 6.0) * 60),
                );
                return `${acc} ${idx === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
              }, "")}
              fill="none"
              stroke="#c36b62"
              strokeWidth="2"
            />

            {/* Speed curve (mapped to y in [150, 30], 0 to 12 m/s) */}
            <path
              d={TRAJECTORY_POINTS.reduce((acc, pt, idx) => {
                const x = (pt.time_s / 10.0) * 1000;
                const y = Math.max(
                  30,
                  Math.min(150, 150 - (pt.speed_mps / 12.0) * 110),
                );
                return `${acc} ${idx === 0 ? "M" : "L"} ${x.toFixed(1)} ${y.toFixed(1)}`;
              }, "")}
              fill="none"
              stroke="#77a77b"
              strokeWidth="2.5"
            />

            {/* Event Highlight bands */}
            <rect
              x="0"
              y="20"
              width="200"
              height="190"
              fill="rgba(119, 167, 123, 0.08)"
            />
            <rect
              x="550"
              y="20"
              width="200"
              height="190"
              fill="rgba(195, 107, 98, 0.12)"
            />
            <rect
              x="850"
              y="20"
              width="150"
              height="190"
              fill="rgba(198, 167, 91, 0.10)"
            />
          </svg>
        </div>
      </div>

      {/* Spatial Behavior Profiles */}
      <div className="autonomy-profiles-section">
        <span className="mono-label">
          SPATIAL BEHAVIOR AGGREGATION PROFILES (10M ROAD BINS)
        </span>
        <div className="autonomy-profiles-grid">
          {SPATIAL_PROFILES.map((prof) => (
            <div key={prof.profile_id} className="autonomy-profile-card">
              <div className="autonomy-profile-head">
                <span className="mono-label">
                  GRID CELL: [{prof.grid_cell_enu[0]}, {prof.grid_cell_enu[1]}]
                </span>
                <span className="autonomy-tag">{prof.event_type}</span>
              </div>
              <div className="autonomy-profile-body">
                <p>
                  <strong>{prof.event_count} Event Observed</strong> (Mean Conf:{" "}
                  {(prof.mean_confidence * 100).toFixed(0)}%)
                </p>
                <small className="mono-label">
                  ENU Centroid: [{prof.position_enu_m[0].toFixed(2)}m,{" "}
                  {prof.position_enu_m[1].toFixed(2)}m]
                </small>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
