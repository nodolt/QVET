"use client";

import { useMemo, useState } from "react";

export function FreshnessCoverageMap() {
  const [elapsedHours, setElapsedHours] = useState(12);

  const halfLifeHours = 168;
  const lambda = Math.LN2 / halfLifeHours;
  const freshnessScore = Math.exp(-lambda * elapsedHours);
  const freshnessGain = 1.0 - freshnessScore;
  const freshnessMultiplier = 1.0 + 0.5 * freshnessGain;

  // Neighboring mock H3 / ENU grid cells with varying elapsed times
  const gridCells = useMemo(() => {
    return [
      {
        id: "tile:enu:41.7151:44.8271",
        name: "Corridor Target (Active)",
        baseHours: elapsedHours,
      },
      {
        id: "tile:enu:41.7160:44.8271",
        name: "North Arterial Segment",
        baseHours: elapsedHours + 6,
      },
      {
        id: "tile:enu:41.7142:44.8271",
        name: "South Approach Ramp",
        baseHours: Math.max(1, elapsedHours - 8),
      },
      {
        id: "tile:enu:41.7151:44.8290",
        name: "East Highway Merge",
        baseHours: elapsedHours + 22,
      },
      {
        id: "tile:enu:41.7151:44.8250",
        name: "West Commercial Blvd",
        baseHours: elapsedHours + 40,
      },
    ].map((cell) => {
      const score = Math.exp(-lambda * cell.baseHours);
      return {
        ...cell,
        score,
        status: score > 0.7 ? "FRESH" : score > 0.35 ? "DEGRADED" : "STALE",
      };
    });
  }, [elapsedHours, lambda]);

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

      {/* Interactive Time Slider */}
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

      {/* Grid Cells Visual Representation */}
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
