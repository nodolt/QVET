"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type { FeatureCollection, Polygon } from "geojson";
import type {
  GeoJSONSource,
  Map as MapLibreMap,
  MapLayerMouseEvent,
} from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatUsdcAtomic } from "@/lib/autonomy/format";

import { quoteCoverageCell } from "./campaign-pricing";
import {
  CITY_EARNING_ZONES,
  coverageZoneLabel,
  type CoverageZone,
  type LngLat,
} from "./driver-data";
import {
  AUTONOMY_MAP_STYLE_URL,
  AUTONOMY_MAP_WORKER_URL,
  installBasemapDeadline,
  installMapImageFallback,
  preferEnglishMapLabels,
} from "./map-style";

interface CampaignPlannerMapProps {
  readonly selectedCells: ReadonlySet<string>;
  readonly onToggleCell: (cell: string) => void;
  readonly disabled?: boolean;
}

type MapState = "loading" | "ready" | "fallback";
interface HoveredCoverageCell {
  readonly zone: CoverageZone;
  readonly x: number;
  readonly y: number;
}

const SOURCE_ID = "qvet-campaign-cells";
const FILL_LAYER_ID = "qvet-campaign-cell-fill";
const OUTLINE_LAYER_ID = "qvet-campaign-cell-outline";

export function CampaignPlannerMap({
  selectedCells,
  onToggleCell,
  disabled = false,
}: CampaignPlannerMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const toggleRef = useRef(onToggleCell);
  const disabledRef = useRef(disabled);
  const hoveredCellRef = useRef<string | null>(null);
  const initialDataRef = useRef<ReturnType<
    typeof createCoverageCollection
  > | null>(null);
  const [mapState, setMapState] = useState<MapState>("loading");
  const [geometryOnly, setGeometryOnly] = useState(false);
  const [hoveredCell, setHoveredCell] = useState<HoveredCoverageCell | null>(
    null,
  );
  const zonesByCell = useMemo(
    () => new Map(CITY_EARNING_ZONES.map((zone) => [zone.cell, zone])),
    [],
  );
  const data = useMemo(
    () => createCoverageCollection(CITY_EARNING_ZONES, selectedCells),
    [selectedCells],
  );
  if (initialDataRef.current === null) initialDataRef.current = data;

  useEffect(() => {
    toggleRef.current = onToggleCell;
    disabledRef.current = disabled;
  }, [disabled, onToggleCell]);

  useEffect(() => {
    const container = containerRef.current;
    const initialData = initialDataRef.current;
    if (!container || !initialData) return;
    let disposed = false;
    let map: MapLibreMap | null = null;
    let cancelBasemapDeadline: (() => void) | undefined;
    let clickHandler: ((event: MapLayerMouseEvent) => void) | null = null;
    let moveHandler: ((event: MapLayerMouseEvent) => void) | null = null;

    import("maplibre-gl")
      .then(({ Map, NavigationControl, setWorkerUrl }) => {
        if (disposed) return;
        setWorkerUrl(AUTONOMY_MAP_WORKER_URL);
        map = new Map({
          container,
          style: AUTONOMY_MAP_STYLE_URL,
          center: [44.805, 41.713],
          zoom: 11.6,
          attributionControl: { compact: true },
        });
        mapRef.current = map;
        installMapImageFallback(map);
        map.addControl(
          new NavigationControl({ showCompass: false, showZoom: true }),
          "bottom-right",
        );
        map.once("style.load", () => {
          if (!map || disposed) return;
          preferEnglishMapLabels(map);
          map.addSource(SOURCE_ID, {
            type: "geojson",
            data: initialData,
          });
          map.addLayer({
            id: FILL_LAYER_ID,
            type: "fill",
            source: SOURCE_ID,
            paint: {
              "fill-color": [
                "case",
                ["==", ["get", "selected"], 1],
                "#62e0cf",
                [
                  "interpolate",
                  ["linear"],
                  ["get", "freshness"],
                  0.15,
                  "#c95644",
                  0.45,
                  "#d89958",
                  0.75,
                  "#5ba99d",
                ],
              ],
              "fill-opacity": [
                "case",
                ["==", ["get", "selected"], 1],
                0.48,
                0.24,
              ],
            },
          });
          map.addLayer({
            id: OUTLINE_LAYER_ID,
            type: "line",
            source: SOURCE_ID,
            paint: {
              "line-color": [
                "case",
                ["==", ["get", "selected"], 1],
                "#dffbf6",
                "#74808b",
              ],
              "line-width": ["case", ["==", ["get", "selected"], 1], 2.2, 0.8],
            },
          });
          clickHandler = (event) => {
            if (disabledRef.current) return;
            const cell = event.features?.[0]?.properties.cell;
            if (typeof cell === "string") toggleRef.current(cell);
          };
          moveHandler = (event) => {
            const cell = event.features?.[0]?.properties.cell;
            if (typeof cell !== "string") return;
            if (hoveredCellRef.current === cell) return;
            const zone = zonesByCell.get(cell);
            if (!zone) return;
            hoveredCellRef.current = cell;
            setHoveredCell({ zone, x: event.point.x, y: event.point.y });
          };
          map.on("click", FILL_LAYER_ID, clickHandler);
          map.on("mousemove", FILL_LAYER_ID, moveHandler);
          map.on("mouseenter", FILL_LAYER_ID, () => {
            if (map) map.getCanvas().style.cursor = "pointer";
          });
          map.on("mouseleave", FILL_LAYER_ID, () => {
            if (map) map.getCanvas().style.cursor = "";
            hoveredCellRef.current = null;
            setHoveredCell(null);
          });
          fitCoverage(map, CITY_EARNING_ZONES);
          setMapState("ready");
        });
        cancelBasemapDeadline = installBasemapDeadline(map, () =>
          setGeometryOnly(true),
        );
      })
      .catch(() => {
        if (!disposed) setMapState("fallback");
      });

    return () => {
      disposed = true;
      cancelBasemapDeadline?.();
      if (map && clickHandler) map.off("click", FILL_LAYER_ID, clickHandler);
      if (map && moveHandler) map.off("mousemove", FILL_LAYER_ID, moveHandler);
      mapRef.current = null;
      map?.remove();
    };
  }, [zonesByCell]);

  useEffect(() => {
    const source = mapRef.current?.getSource(SOURCE_ID) as
      GeoJSONSource | undefined;
    source?.setData(data);
  }, [data, mapState]);

  return (
    <div
      className="autonomy-campaign-map"
      data-map-state={mapState}
      data-selected-count={selectedCells.size}
      data-cell-count={CITY_EARNING_ZONES.length}
      data-disabled={disabled}
      aria-label="Enterprise campaign freshness map"
    >
      <div ref={containerRef} className="autonomy-campaign-map__canvas" />
      {hoveredCell && (
        <div
          className="autonomy-campaign-map__tooltip"
          style={{ left: hoveredCell.x, top: hoveredCell.y }}
          role="status"
        >
          <strong>{coverageZoneLabel(hoveredCell.zone)}</strong>
          <span>{hoveredCell.zone.cell}</span>
          <dl>
            <div>
              <dt>Campaign price</dt>
              <dd>
                $
                {formatUsdcAtomic(
                  quoteCoverageCell(hoveredCell.zone).amountAtomic,
                )}
              </dd>
            </div>
            <div>
              <dt>Freshness</dt>
              <dd>{Math.round(hoveredCell.zone.freshness * 100)}%</dd>
            </div>
            <div>
              <dt>Coverage</dt>
              <dd>{Math.round(hoveredCell.zone.coverageScore * 100)}%</dd>
            </div>
            <div>
              <dt>Last pass</dt>
              <dd>{hoveredCell.zone.lastUpdatedDays} days ago</dd>
            </div>
            <div>
              <dt>Road priority</dt>
              <dd>{formatRoadClass(hoveredCell.zone.roadClass)}</dd>
            </div>
          </dl>
        </div>
      )}
      <div className="autonomy-campaign-map__hint">
        {mapState === "loading"
          ? "Loading coverage map..."
          : mapState === "fallback"
            ? "Select campaign cells from the sidebar"
            : disabled
              ? "Campaign selection locked"
              : geometryOnly
                ? "Click a coverage cell to select or remove it"
                : "Click a road cell to select or remove it"}
      </div>
      <div className="autonomy-campaign-map__legend" aria-hidden="true">
        <span>
          <i className="is-urgent" />
          Low freshness
        </span>
        <span>
          <i className="is-selected" />
          Selected
        </span>
      </div>
    </div>
  );
}

function formatRoadClass(value: string): string {
  return value.replaceAll("_", " ");
}

function createCoverageCollection(
  zones: readonly CoverageZone[],
  selectedCells: ReadonlySet<string>,
): FeatureCollection<
  Polygon,
  { cell: string; freshness: number; selected: 0 | 1 }
> {
  return {
    type: "FeatureCollection",
    features: zones.map((zone) => ({
      type: "Feature",
      properties: {
        cell: zone.cell,
        freshness: zone.freshness,
        selected: selectedCells.has(zone.cell) ? 1 : 0,
      },
      geometry: {
        type: "Polygon",
        coordinates: [[...zone.boundary, zone.boundary[0]].map(mutableLngLat)],
      },
    })),
  };
}

function fitCoverage(map: MapLibreMap, zones: readonly CoverageZone[]): void {
  const longitudes = zones.map((zone) => zone.center[0]);
  const latitudes = zones.map((zone) => zone.center[1]);
  map.fitBounds(
    [
      [Math.min(...longitudes), Math.min(...latitudes)],
      [Math.max(...longitudes), Math.max(...latitudes)],
    ],
    { padding: 18, duration: 0, maxZoom: 12.2 },
  );
}

function mutableLngLat(value: LngLat): [number, number] {
  return [value[0], value[1]];
}
