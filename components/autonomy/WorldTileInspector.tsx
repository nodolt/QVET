"use client";

import { useState } from "react";

import {
  WORLD_TILE,
  WORLD_TILE_BOUNDS,
  type WorldFeatureV1,
} from "@/lib/autonomy/demo-data";

export function WorldTileInspector() {
  const [selectedFeature, setSelectedFeature] = useState<WorldFeatureV1>(
    WORLD_TILE.features[0],
  );
  const [showJson, setShowJson] = useState(false);

  return (
    <section
      className="autonomy-panel"
      id="world-tile"
      aria-labelledby="world-tile-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 02 / 06</span>
          <h2 id="world-tile-heading" className="autonomy-panel__title">
            WorldGraph Tile Reconstruction (WorldTileV1)
          </h2>
        </div>
        <div className="autonomy-controls">
          <button
            type="button"
            className={`autonomy-btn ${showJson ? "autonomy-btn--active" : ""}`}
            onClick={() => setShowJson(!showJson)}
          >
            {showJson ? "View Feature Table" : "View Raw JSON Contract"}
          </button>
        </div>
      </div>

      <div className="autonomy-tile-overview">
        <div className="autonomy-tile-stat">
          <span className="mono-label">TILE IDENTIFIER</span>
          <code>{WORLD_TILE.tile_id}</code>
        </div>
        <div className="autonomy-tile-stat">
          <span className="mono-label">CONTRACT / FRAME</span>
          <strong>
            {WORLD_TILE.schema} / {WORLD_TILE.coordinate_frame}
          </strong>
        </div>
        <div className="autonomy-tile-stat">
          <span className="mono-label">FRESHNESS SCORE</span>
          <strong className="text-nominal">
            {(WORLD_TILE.freshness_score * 100).toFixed(0)}% (Valid)
          </strong>
        </div>
        <div className="autonomy-tile-stat">
          <span className="mono-label">EXTRACTED STATIC FEATURES</span>
          <strong>{WORLD_TILE.features.length} Landmarks</strong>
        </div>
      </div>

      <p className="autonomy-contract-note">
        Local ENU extent: E {WORLD_TILE_BOUNDS.min_enu_m[0].toFixed(2)}m to{" "}
        {WORLD_TILE_BOUNDS.max_enu_m[0].toFixed(2)}m, N{" "}
        {WORLD_TILE_BOUNDS.min_enu_m[1].toFixed(2)}m to{" "}
        {WORLD_TILE_BOUNDS.max_enu_m[1].toFixed(2)}m. Source window and lineage
        remain encoded in nanoseconds and chunk identifiers in the raw contract.
      </p>

      {showJson ? (
        <div className="autonomy-json-viewer">
          <pre>
            <code>{JSON.stringify(WORLD_TILE, null, 2)}</code>
          </pre>
        </div>
      ) : (
        <div className="autonomy-tile-grid">
          <div className="autonomy-features-table-wrap">
            <table className="autonomy-table">
              <thead>
                <tr>
                  <th scope="col">FEATURE ID</th>
                  <th scope="col">TYPE</th>
                  <th scope="col">ENU (X, Y, Z)</th>
                  <th scope="col">OBSERVATIONS</th>
                  <th scope="col">CONFIDENCE</th>
                  <th scope="col">ACTION</th>
                </tr>
              </thead>
              <tbody>
                {WORLD_TILE.features.map((feat) => {
                  const [x, y, z] = feat.geometry_xyz_m[0];
                  const isSelected =
                    selectedFeature.feature_id === feat.feature_id;
                  return (
                    <tr
                      key={feat.feature_id}
                      className={isSelected ? "autonomy-row--selected" : ""}
                    >
                      <td>
                        <code>{feat.feature_id.slice(0, 18)}...</code>
                      </td>
                      <td>
                        <span className="autonomy-tag">
                          {feat.feature_type}
                        </span>
                      </td>
                      <td>
                        <code>
                          [{x >= 0 ? `+${x.toFixed(2)}` : x.toFixed(2)},{" "}
                          {y >= 0 ? `+${y.toFixed(2)}` : y.toFixed(2)}, +
                          {z.toFixed(2)}]
                        </code>
                      </td>
                      <td>{feat.observation_count} hits</td>
                      <td>{(feat.confidence * 100).toFixed(0)}%</td>
                      <td>
                        <button
                          type="button"
                          className="autonomy-link-btn"
                          onClick={() => setSelectedFeature(feat)}
                          aria-pressed={isSelected}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="autonomy-feature-detail-card">
            <span className="mono-label">FEATURE METADATA</span>
            <h3 className="autonomy-feature-title">
              {selectedFeature.feature_id}
            </h3>

            <dl className="autonomy-feature-meta">
              <div>
                <dt className="mono-label">FEATURE TYPE</dt>
                <dd>{selectedFeature.feature_type}</dd>
              </div>
              <div>
                <dt className="mono-label">LOCAL ENU CENTROID</dt>
                <dd>
                  <code>
                    X: {selectedFeature.geometry_xyz_m[0][0].toFixed(3)}m, Y:{" "}
                    {selectedFeature.geometry_xyz_m[0][1].toFixed(3)}m, Z:{" "}
                    {selectedFeature.geometry_xyz_m[0][2].toFixed(3)}m
                  </code>
                </dd>
              </div>
              <div>
                <dt className="mono-label">PERSISTENT OBSERVATIONS</dt>
                <dd>
                  <strong>{selectedFeature.observation_count} frames</strong>{" "}
                  across 6 chunks
                </dd>
              </div>
              <div>
                <dt className="mono-label">CONFIDENCE SCORE</dt>
                <dd className="text-nominal">
                  {(selectedFeature.confidence * 100).toFixed(1)}%
                </dd>
              </div>
              <div>
                <dt className="mono-label">CONTRIBUTION SOURCE</dt>
                <dd>
                  <code>{selectedFeature.source_session_ids.join(", ")}</code>
                </dd>
              </div>
              <div>
                <dt className="mono-label">CHUNK PROVENANCE</dt>
                <dd>
                  <small>
                    {selectedFeature.source_chunk_ids
                      .map((chunkId) => chunkId.split(":").at(-1))
                      .join(", ")}
                  </small>
                </dd>
              </div>
            </dl>
          </div>
        </div>
      )}
    </section>
  );
}
