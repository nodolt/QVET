"use client";

import { useMemo, useState } from "react";
import { cellToBoundary, gridDisk, latLngToCell } from "h3-js";

const TARGET_LATITUDE = 41.7151;
const TARGET_LONGITUDE = 44.8271;
const TARGET_RESOLUTION = 9;

function projectBoundary(
  boundary: readonly [number, number][],
  bounds: { minLat: number; maxLat: number; minLng: number; maxLng: number },
): string {
  return boundary
    .map(([latitude, longitude]) => {
      const x =
        10 +
        ((longitude - bounds.minLng) / (bounds.maxLng - bounds.minLng)) * 80;
      const y =
        90 -
        ((latitude - bounds.minLat) / (bounds.maxLat - bounds.minLat)) * 80;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
}

export function FreshnessCoverageMap() {
  const [elapsedHours, setElapsedHours] = useState(12);

  const halfLifeHours = 168;
  const lambda = Math.LN2 / halfLifeHours;
  const freshnessScore = Math.exp(-lambda * elapsedHours);
  const freshnessGain = 1.0 - freshnessScore;
  const freshnessMultiplier = 1.0 + 0.5 * freshnessGain;

  const gridCells = useMemo(() => {
    const target = latLngToCell(
      TARGET_LATITUDE,
      TARGET_LONGITUDE,
      TARGET_RESOLUTION,
    );
    return gridDisk(target, 1)
      .slice(0, 5)
      .map((id, index) => {
        const baseHours = Math.max(1, elapsedHours + [0, 6, -8, 22, 40][index]);
        const names = [
          "Corridor Target (Active)",
          "North Arterial Segment",
          "South Approach Ramp",
          "East Highway Merge",
          "West Commercial Boulevard",
        ];
        const cell = { id, name: names[index], baseHours };
        const score = Math.exp(-lambda * cell.baseHours);
        return {
          ...cell,
          boundary: cellToBoundary(id),
          score,
          status: score > 0.7 ? "FRESH" : score > 0.35 ? "DEGRADED" : "STALE",
        };
      });
  }, [elapsedHours, lambda]);

  const mapBounds = useMemo(() => {
    const points = gridCells.flatMap((cell) => cell.boundary);
    return {
      minLat: Math.min(...points.map(([latitude]) => latitude)),
      maxLat: Math.max(...points.map(([latitude]) => latitude)),
      minLng: Math.min(...points.map(([, longitude]) => longitude)),
      maxLng: Math.max(...points.map(([, longitude]) => longitude)),
    };
  }, [gridCells]);

  return (
    <section
      className="autonomy-panel"
      id="freshness"
      aria-labelledby="freshness-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 04 / 06</span>
          <h2 id="freshness-heading" className="autonomy-panel__title">
            Spatial Coverage &amp; Decaying Freshness Grid
          </h2>
        </div>
        <div className="autonomy-status-badge">
          <span className="mono-label">HALF-LIFE MODEL</span>
          <strong>t1/2 = 604,800s (7 Days)</strong>
        </div>
      </div>

      <p className="autonomy-panel__lede">
        Physical mobility environments mutate constantly due to construction,
        weather, and lane closures. QVET treats static world features as
        decaying probability fields. As time passes without new FMCW radar
        passes, freshness decays exponentially, boosting reward multipliers for
        fleets that refresh stale cells.
      </p>

      <div className="autonomy-freshness-simulator">
        <div className="autonomy-simulator-head">
          <span className="mono-label">
            SIMULATE TIME ELAPSED SINCE PRIOR PASS
          </span>
          <strong className="autonomy-sim-value">
            {elapsedHours} Hours Elapsed
          </strong>
        </div>

        <input
          type="range"
          min="0"
          max="504"
          step="1"
          value={elapsedHours}
          onChange={(e) => setElapsedHours(parseInt(e.target.value, 10))}
          className="autonomy-range"
          aria-label="Simulate elapsed hours since previous radar mapping pass"
          aria-valuetext={`${elapsedHours} hours elapsed`}
        />

        <div className="autonomy-sim-readout-grid">
          <div className="autonomy-sim-metric">
            <span className="mono-label">CURRENT FRESHNESS F(delta t)</span>
            <strong
              className={
                freshnessScore > 0.7
                  ? "text-nominal"
                  : freshnessScore > 0.35
                    ? "text-warning"
                    : "text-critical"
              }
            >
              {(freshnessScore * 100).toFixed(1)}%
            </strong>
            <small>F(delta t) = exp(-lambda x delta t)</small>
          </div>

          <div className="autonomy-sim-metric">
            <span className="mono-label">FRESHNESS GAIN</span>
            <strong>+{(freshnessGain * 100).toFixed(1)}%</strong>
            <small>Value added by new mobile pass</small>
          </div>

          <div className="autonomy-sim-metric">
            <span className="mono-label">REWARD MULTIPLIER</span>
            <strong className="text-nominal">
              {freshnessMultiplier.toFixed(3)}x
            </strong>
            <small>Applied to base USDC contributor bounty</small>
          </div>
        </div>
      </div>

      <figure className="autonomy-h3-map">
        <svg viewBox="0 0 100 100" role="img" aria-labelledby="h3-map-title">
          <title id="h3-map-title">
            Resolution 9 H3 coverage around the active Tbilisi corridor cell
          </title>
          {gridCells.map((cell) => (
            <polygon
              key={cell.id}
              points={projectBoundary(cell.boundary, mapBounds)}
              className={`autonomy-h3-map__cell autonomy-h3-map__cell--${cell.status.toLowerCase()}`}
            />
          ))}
        </svg>
        <figcaption>
          Genuine H3 resolution {TARGET_RESOLUTION} boundaries derived from{" "}
          {TARGET_LATITUDE}, {TARGET_LONGITUDE}
        </figcaption>
      </figure>

      <div className="autonomy-cells-grid">
        {gridCells.map((cell) => {
          const pct = (cell.score * 100).toFixed(0);
          return (
            <div key={cell.id} className="autonomy-cell-card">
              <div className="autonomy-cell-card__head">
                <span className="mono-label">{cell.name}</span>
                <span
                  className={`autonomy-badge ${
                    cell.status === "FRESH"
                      ? "autonomy-badge--nominal"
                      : cell.status === "DEGRADED"
                        ? "autonomy-badge--warning"
                        : "autonomy-badge--critical"
                  }`}
                >
                  {cell.status}
                </span>
              </div>

              <div className="autonomy-cell-card__meter">
                <div
                  className={`autonomy-cell-card__bar ${
                    cell.status === "FRESH"
                      ? "bg-nominal"
                      : cell.status === "DEGRADED"
                        ? "bg-warning"
                        : "bg-critical"
                  }`}
                  style={{ width: `${pct}%` }}
                />
              </div>

              <div className="autonomy-cell-card__foot">
                <code>{cell.id}</code>
                <span className="mono-label">{pct}% fresh</span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
