"use client";

import { useEffect, useRef, useState } from "react";

import {
  AUTONOMY_DURATION_S,
  BEHAVIOR_EVENTS,
  TRAJECTORY_POINTS,
  WORLD_TILE,
  type TrajectoryPoint,
} from "@/lib/autonomy/demo-data";
import { sessionSecondsFromNs } from "@/lib/autonomy/format";

type CameraMode = "bev" | "chase";
type PlaybackSpeed = 0.5 | 1 | 2;

const CAMERA_MODES: readonly CameraMode[] = ["bev", "chase"];
const PLAYBACK_SPEEDS: readonly PlaybackSpeed[] = [0.5, 1, 2];

function interpolateTrajectory(timeS: number): TrajectoryPoint {
  const normalized = Math.min(Math.max(timeS / AUTONOMY_DURATION_S, 0), 1);
  const exactIndex = normalized * (TRAJECTORY_POINTS.length - 1);
  const lowerIndex = Math.floor(exactIndex);
  const upperIndex = Math.min(lowerIndex + 1, TRAJECTORY_POINTS.length - 1);
  const mix = exactIndex - lowerIndex;
  const lower = TRAJECTORY_POINTS[lowerIndex];
  const upper = TRAJECTORY_POINTS[upperIndex];
  const lerp = (start: number, end: number) => start + (end - start) * mix;

  return {
    coordinate_frame: "local_enu",
    time_s: timeS,
    x_m: lerp(lower.x_m, upper.x_m),
    y_m: lerp(lower.y_m, upper.y_m),
    z_m: lerp(lower.z_m, upper.z_m),
    speed_mps: lerp(lower.speed_mps, upper.speed_mps),
    speed_kmh: lerp(lower.speed_kmh, upper.speed_kmh),
    accel_mps2: lerp(lower.accel_mps2, upper.accel_mps2),
    lat_accel_mps2: lerp(lower.lat_accel_mps2, upper.lat_accel_mps2),
    yaw_rad: lerp(lower.yaw_rad, upper.yaw_rad),
    yaw_deg: lerp(lower.yaw_deg, upper.yaw_deg),
    yaw_rate_deg_s: lerp(lower.yaw_rate_deg_s, upper.yaw_rate_deg_s),
  };
}

export function VehicleRadarVisualizer() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [currentTime, setCurrentTime] = useState(0.0);
  const [isPlaying, setIsPlaying] = useState(true);
  const [playbackSpeed, setPlaybackSpeed] = useState<PlaybackSpeed>(1);
  const [cameraMode, setCameraMode] = useState<CameraMode>("bev");
  const [canvasRevision, setCanvasRevision] = useState(0);

  const duration = AUTONOMY_DURATION_S;
  const currentPose = interpolateTrajectory(currentTime);

  // Active behavior event at this timestamp
  const activeEvent = BEHAVIOR_EVENTS.find(
    (event) =>
      currentTime >= sessionSecondsFromNs(event.start_time_ns) &&
      currentTime <= sessionSecondsFromNs(event.end_time_ns),
  );

  useEffect(() => {
    const motionPreference = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    );
    const pauseForReducedMotion = () => {
      if (motionPreference.matches) {
        setIsPlaying(false);
      }
    };
    pauseForReducedMotion();
    motionPreference.addEventListener("change", pauseForReducedMotion);
    return () =>
      motionPreference.removeEventListener("change", pauseForReducedMotion);
  }, []);

  // Animation frame loop
  useEffect(() => {
    if (!isPlaying) {
      return;
    }
    let animationFrameId: number;
    let lastTimestamp = performance.now();

    const loop = (now: number) => {
      const deltaSeconds = (now - lastTimestamp) / 1000;
      lastTimestamp = now;

      setCurrentTime((previousTime) => {
        const nextTime = previousTime + deltaSeconds * playbackSpeed;
        return nextTime >= duration ? 0 : nextTime;
      });
      animationFrameId = window.requestAnimationFrame(loop);
    };

    animationFrameId = window.requestAnimationFrame(loop);
    return () => window.cancelAnimationFrame(animationFrameId);
  }, [duration, isPlaying, playbackSpeed]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const observer = new ResizeObserver(() => {
      setCanvasRevision((revision) => revision + 1);
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, []);

  // Canvas drawing
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Handle high DPI
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const pixelWidth = Math.round(width * dpr);
    const pixelHeight = Math.round(height * dpr);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    ctx.resetTransform();
    ctx.scale(dpr, dpr);

    // Dark background
    ctx.fillStyle = "#09090b";
    ctx.fillRect(0, 0, width, height);

    // World to Screen Coordinate Transform
    // Local ENU: x in [-12, +12] meters, y in [-5, +100] meters
    let originX = width / 2;
    let originY = height - 50;
    let scale = height / 115; // default full BEV

    if (cameraMode === "chase") {
      scale = height / 45;
      originX = width / 2 - currentPose.x_m * scale;
      originY = height * 0.7 + currentPose.y_m * scale;
    }

    const worldToScreen = (x_m: number, y_m: number) => {
      return {
        sx: originX + x_m * scale,
        sy: originY - y_m * scale,
      };
    };

    // Draw Grid Lines (every 10 meters)
    ctx.strokeStyle = "#1a1a1c";
    ctx.lineWidth = 1;
    for (let y = 0; y <= 100; y += 10) {
      const { sx: x1, sy } = worldToScreen(-15, y);
      const { sx: x2 } = worldToScreen(15, y);
      ctx.beginPath();
      ctx.moveTo(x1, sy);
      ctx.lineTo(x2, sy);
      ctx.stroke();

      // Label meters
      ctx.fillStyle = "#4a4a4e";
      ctx.font = "10px monospace";
      ctx.fillText(`${y}m`, x1 - 28, sy + 3);
    }

    // Draw Road Edges and Centerline
    // West shoulder (x = -6m), East shoulder (x = +6m)
    const { sx: roadLeft, sy: roadBottom } = worldToScreen(-6, -5);
    const { sx: roadRight, sy: roadTop } = worldToScreen(6, 95);
    ctx.fillStyle = "#121214";
    ctx.fillRect(roadLeft, roadTop, roadRight - roadLeft, roadBottom - roadTop);

    // Road side boundary lines
    ctx.strokeStyle = "#38383c";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(roadLeft, roadBottom);
    ctx.lineTo(roadLeft, roadTop);
    ctx.moveTo(roadRight, roadBottom);
    ctx.lineTo(roadRight, roadTop);
    ctx.stroke();

    // Center dash line (x = 0m)
    const { sx: centerLine } = worldToScreen(0, 0);
    ctx.strokeStyle = "#404046";
    ctx.lineWidth = 1.5;
    ctx.setLineDash([8, 8]);
    ctx.beginPath();
    ctx.moveTo(centerLine, roadBottom);
    ctx.lineTo(centerLine, roadTop);
    ctx.stroke();
    ctx.setLineDash([]);

    // Turn exit branch at y = 66m toward East (x > 0)
    const { sx: turnExitX, sy: turnExitY } = worldToScreen(6, 66);
    ctx.fillStyle = "#161619";
    ctx.fillRect(turnExitX, turnExitY - 15 * scale, 15 * scale, 12 * scale);

    // Draw Trajectory Trace
    ctx.strokeStyle = "rgba(119, 167, 123, 0.4)";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    TRAJECTORY_POINTS.forEach((pt, idx) => {
      const { sx, sy } = worldToScreen(pt.x_m, pt.y_m);
      if (idx === 0) ctx.moveTo(sx, sy);
      else ctx.lineTo(sx, sy);
    });
    ctx.stroke();

    // Draw Static Radar Landmarks (WorldTileV1 features)
    WORLD_TILE.features.forEach((feature) => {
      const [fx, fy] = feature.geometry_xyz_m[0];
      const { sx, sy } = worldToScreen(fx, fy);

      // Radar reflection aura
      const grad = ctx.createRadialGradient(sx, sy, 2, sx, sy, 12);
      grad.addColorStop(0, "rgba(79, 195, 247, 0.8)");
      grad.addColorStop(0.5, "rgba(79, 195, 247, 0.2)");
      grad.addColorStop(1, "rgba(79, 195, 247, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(sx, sy, 12, 0, Math.PI * 2);
      ctx.fill();

      // Feature core dot
      ctx.fillStyle = "#4fc3f7";
      ctx.beginPath();
      ctx.arc(sx, sy, 3, 0, Math.PI * 2);
      ctx.fill();

      // Label coordinate
      ctx.fillStyle = "#8a8a92";
      ctx.font = "9px monospace";
      ctx.fillText(`${fy.toFixed(0)}m`, sx + (fx > 0 ? 8 : -22), sy + 3);
    });

    // Draw Vehicle Footprint and Heading
    const { sx: vehX, sy: vehY } = worldToScreen(
      currentPose.x_m,
      currentPose.y_m,
    );
    const headingRad = -currentPose.yaw_rad;

    ctx.save();
    ctx.translate(vehX, vehY);
    ctx.rotate(headingRad);

    // Radar Transceiver Emission Beam (60 degree front fan)
    const beamRadius = Math.min(90 * scale, height * 2);
    const beamGrad = ctx.createRadialGradient(
      0,
      0,
      5,
      0,
      -beamRadius * 0.45,
      beamRadius,
    );
    beamGrad.addColorStop(0, "rgba(119, 167, 123, 0.35)");
    beamGrad.addColorStop(0.7, "rgba(119, 167, 123, 0.08)");
    beamGrad.addColorStop(1, "rgba(119, 167, 123, 0)");

    ctx.fillStyle = beamGrad;
    ctx.beginPath();
    ctx.moveTo(0, -6);
    ctx.arc(0, -6, beamRadius, -Math.PI / 2 - 0.55, -Math.PI / 2 + 0.55);
    ctx.closePath();
    ctx.fill();

    const forwardEast = Math.sin(headingRad);
    const forwardNorth = Math.cos(headingRad);
    const lateralEast = Math.cos(headingRad);
    const lateralNorth = -Math.sin(headingRad);

    // Radar detections use the same ego-motion Doppler equation as the fixture.
    WORLD_TILE.features.forEach((feat) => {
      const [lx, ly] = feat.geometry_xyz_m[0];
      const dx = lx - currentPose.x_m;
      const dy = ly - currentPose.y_m;
      const dist = Math.hypot(dx, dy);
      const forwardM = dx * forwardEast + dy * forwardNorth;
      const lateralM = dx * lateralEast + dy * lateralNorth;

      if (dist > 1 && dist <= 90 && forwardM > 1) {
        const localAngle = Math.atan2(lateralM, forwardM);
        if (Math.abs(localAngle) < 0.6) {
          const radialVelocityMps =
            -(currentPose.speed_mps * forwardM) / Math.max(dist, 0.001);
          const pulseRadius =
            2.5 +
            Math.min(Math.abs(radialVelocityMps) * 0.12, 2) +
            Math.sin(currentTime * 8 + dist) * 0.35;
          ctx.fillStyle = radialVelocityMps <= 0 ? "#bef264" : "#c6a75b";
          ctx.beginPath();
          ctx.arc(
            lateralM * scale,
            -forwardM * scale,
            pulseRadius,
            0,
            Math.PI * 2,
          );
          ctx.fill();

          ctx.strokeStyle = "rgba(190, 242, 100, 0.5)";
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
    });

    // Vehicle Hull (4.5m x 2.0m)
    const vehWidthPx = 2.0 * scale;
    const vehLengthPx = 4.5 * scale;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(-vehWidthPx / 2, -vehLengthPx / 2, vehWidthPx, vehLengthPx);

    // Front direction stripe
    ctx.fillStyle = "#77a77b";
    ctx.fillRect(-vehWidthPx / 2, -vehLengthPx / 2, vehWidthPx, 4);

    // Front sensor pod
    ctx.fillStyle = "#bef264";
    ctx.beginPath();
    ctx.arc(0, -vehLengthPx / 2, 3, 0, Math.PI * 2);
    ctx.fill();

    ctx.restore();

    // Draw Event Callout on Canvas if active
    if (activeEvent) {
      const { sx: evX, sy: evY } = worldToScreen(
        activeEvent.position_enu_m[0],
        activeEvent.position_enu_m[1],
      );

      ctx.fillStyle = "rgba(195, 107, 98, 0.9)";
      if (activeEvent.event_type === "ACCELERATE")
        ctx.fillStyle = "rgba(119, 167, 123, 0.9)";
      if (activeEvent.event_type === "TURN")
        ctx.fillStyle = "rgba(198, 167, 91, 0.9)";

      ctx.fillRect(evX - 45, evY - 30, 90, 20);
      ctx.fillStyle = "#000000";
      ctx.font = "bold 10px monospace";
      ctx.textAlign = "center";
      ctx.fillText(activeEvent.event_type, evX, evY - 17);
      ctx.textAlign = "left";
    }
  }, [currentTime, cameraMode, currentPose, activeEvent, canvasRevision]);

  return (
    <section
      className="autonomy-panel"
      id="visualizer"
      aria-labelledby="visualizer-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 01 / 06</span>
          <h2 id="visualizer-heading" className="autonomy-panel__title">
            Mobile Radar Replay &amp; Kinematic Trajectory
          </h2>
        </div>
        <div className="autonomy-controls">
          <button
            type="button"
            className="autonomy-btn"
            onClick={() => setIsPlaying(!isPlaying)}
            aria-label={isPlaying ? "Pause playback" : "Start playback"}
          >
            {isPlaying ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            className="autonomy-btn"
            onClick={() => setCurrentTime(0.0)}
          >
            Reset
          </button>
          <div className="autonomy-segmented">
            {CAMERA_MODES.map((mode) => (
              <button
                key={mode}
                type="button"
                className={`autonomy-segmented__btn ${cameraMode === mode ? "autonomy-segmented__btn--active" : ""}`}
                onClick={() => setCameraMode(mode)}
                aria-pressed={cameraMode === mode}
              >
                {mode === "bev" ? "Full BEV" : "Chase Cam"}
              </button>
            ))}
          </div>
          <div className="autonomy-segmented">
            {PLAYBACK_SPEEDS.map((speed) => (
              <button
                key={speed}
                type="button"
                className={`autonomy-segmented__btn ${playbackSpeed === speed ? "autonomy-segmented__btn--active" : ""}`}
                onClick={() => setPlaybackSpeed(speed)}
                aria-pressed={playbackSpeed === speed}
              >
                {speed}x
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="autonomy-visualizer-grid">
        <div className="autonomy-visualizer-canvas-wrap">
          <canvas
            ref={canvasRef}
            className="autonomy-canvas"
            role="img"
            aria-label="Interactive 76-81 GHz mobile radar corridor visualizer"
          >
            Bird&apos;s-eye replay of the local ENU trajectory, twelve
            persistent radar landmarks, and ego-motion Doppler returns.
          </canvas>
          <div
            className="autonomy-radar-legend"
            aria-label="Radar return legend"
          >
            <span>
              <i className="autonomy-radar-legend__dot autonomy-radar-legend__dot--approaching" />
              Negative radial Doppler
            </span>
            <span>
              <i className="autonomy-radar-legend__dot autonomy-radar-legend__dot--receding" />
              Positive radial Doppler
            </span>
            <span>Frame: local_enu</span>
          </div>
          <div className="autonomy-scrubber">
            <span className="mono-label">{currentTime.toFixed(1)}s</span>
            <input
              type="range"
              min="0"
              max={duration}
              step="0.05"
              value={currentTime}
              onChange={(e) => setCurrentTime(parseFloat(e.target.value))}
              className="autonomy-range"
              aria-label="Playback time scrub slider"
            />
            <span className="mono-label">{duration.toFixed(1)}s</span>
          </div>
        </div>

        <div className="autonomy-telemetry-card">
          <div className="autonomy-telemetry-header">
            <span className="mono-label">MCAP REPLAY TELEMETRY</span>
            <span className="autonomy-badge autonomy-badge--live">
              {isPlaying ? "REPLAYING" : "PAUSED"}
            </span>
          </div>

          <dl className="autonomy-telemetry-list">
            <div>
              <dt className="mono-label">LOCAL ENU POSITION</dt>
              <dd>
                X:{" "}
                <code>
                  {currentPose.x_m >= 0
                    ? `+${currentPose.x_m.toFixed(2)}`
                    : currentPose.x_m.toFixed(2)}
                  m
                </code>
                <br />
                Y:{" "}
                <code>
                  {currentPose.y_m >= 0
                    ? `+${currentPose.y_m.toFixed(2)}`
                    : currentPose.y_m.toFixed(2)}
                  m
                </code>
                <br />
                Z: <code>{currentPose.z_m.toFixed(2)}m</code>
              </dd>
            </div>

            <div>
              <dt className="mono-label">LONGITUDINAL SPEED</dt>
              <dd className="autonomy-metric-big">
                {currentPose.speed_kmh.toFixed(1)} <small>km/h</small>
                <span className="mono-label">
                  ({currentPose.speed_mps.toFixed(2)} m/s)
                </span>
              </dd>
            </div>

            <div>
              <dt className="mono-label">ACCELERATION</dt>
              <dd>
                <span
                  className={
                    currentPose.accel_mps2 > 0.5
                      ? "text-nominal"
                      : currentPose.accel_mps2 < -1.0
                        ? "text-critical"
                        : "text-muted"
                  }
                >
                  {currentPose.accel_mps2 >= 0
                    ? `+${currentPose.accel_mps2.toFixed(2)}`
                    : currentPose.accel_mps2.toFixed(2)}{" "}
                  m/s²
                </span>
              </dd>
            </div>

            <div>
              <dt className="mono-label">HEADING / YAW RATE</dt>
              <dd>
                <code>{currentPose.yaw_deg.toFixed(1)}°</code> (
                {currentPose.yaw_rate_deg_s.toFixed(1)}°/s)
              </dd>
            </div>

            <div>
              <dt className="mono-label">FMCW SENSOR STATUS</dt>
              <dd>
                <span className="text-nominal">
                  Front 77 GHz Transceiver Active
                </span>
                <br />
                <span className="mono-label">
                  {WORLD_TILE.features.length} Static Ground Landmarks Tracked
                </span>
              </dd>
            </div>

            {activeEvent && (
              <div className="autonomy-active-event-alert">
                <dt className="mono-label">DETECTED KINEMATIC EVENT</dt>
                <dd>
                  <strong>{activeEvent.event_type}</strong>
                  <p>
                    Confidence: {(activeEvent.confidence * 100).toFixed(0)}%
                    <br />
                    Peak: {activeEvent.metrics.peak_accel_mps2.toFixed(2)} m/s²
                  </p>
                </dd>
              </div>
            )}
          </dl>
        </div>
      </div>
    </section>
  );
}
