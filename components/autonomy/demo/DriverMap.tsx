"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type { FeatureCollection, LineString, Polygon } from "geojson";
import type {
  FilterSpecification,
  GeoJSONSource,
  Map as MapLibreMap,
  MapLayerMouseEvent,
  MapOptions,
  Marker,
} from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatUsdcAtomic } from "@/lib/autonomy/format";

import {
  CITY_EARNING_ZONES,
  DRIVER_ROUTES,
  RIDE_COVERAGE_ZONES,
  priorityEarningZones,
  routePoseAtProgress,
  zonesForTask,
  type DriverTaskMode,
  type DriverRouteId,
  type LngLat,
} from "./driver-data";
import type { DemoViewMode } from "./types";

interface DriverMapProps {
  readonly progress: number;
  readonly selectedRoute: DriverRouteId;
  readonly viewMode: DemoViewMode;
  readonly showRoute: boolean;
  readonly taskMode: DriverTaskMode;
}

type MapState = "loading" | "ready" | "fallback";

interface RewardMarkerRecord {
  readonly marker: Marker;
  readonly scope: DriverTaskMode;
}

interface HoveredEarningZone {
  readonly zone: (typeof CITY_EARNING_ZONES)[number];
  readonly x: number;
  readonly y: number;
}

const MAP_STYLE: MapOptions["style"] = {
  version: 8,
  sources: {
    openstreetmap: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [
    {
      id: "basemap",
      type: "raster",
      source: "openstreetmap",
      paint: {
        "raster-brightness-min": 0.08,
        "raster-brightness-max": 0.58,
        "raster-contrast": 0.24,
        "raster-saturation": -0.78,
      },
    },
  ],
};

const ROUTE_SOURCE_ID = "qvet-driver-routes";
const COVERAGE_SOURCE_ID = "qvet-coverage-zones";
const FEATURED_EARNING_ZONES = priorityEarningZones(16);

export function DriverMap({
  progress,
  selectedRoute,
  viewMode,
  showRoute,
  taskMode,
}: DriverMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const vehicleMarkerRef = useRef<Marker | null>(null);
  const selectedRouteRef = useRef(selectedRoute);
  const showRouteRef = useRef(showRoute);
  const taskModeRef = useRef(taskMode);
  const rewardMarkersRef = useRef<readonly RewardMarkerRecord[]>([]);
  const cameraBearingRef = useRef<number | null>(null);
  const hoveredCellRef = useRef<string | null>(null);
  const [mapState, setMapState] = useState<MapState>("loading");
  const [hoveredZone, setHoveredZone] = useState<HoveredEarningZone | null>(
    null,
  );
  const routes = useMemo(() => createRouteCollection(), []);
  const initialCoverage = useMemo(
    () => createCoverageCollection(0, "pickup"),
    [],
  );
  const activeCoverageProgress = taskMode === "pickup" ? progress : 0;
  const coverage = useMemo(
    () => createCoverageCollection(activeCoverageProgress, taskMode),
    [activeCoverageProgress, taskMode],
  );
  const zonesByCell = useMemo(
    () => new Map(CITY_EARNING_ZONES.map((zone) => [zone.cell, zone])),
    [],
  );

  useEffect(() => {
    selectedRouteRef.current = selectedRoute;
    showRouteRef.current = showRoute;
    taskModeRef.current = taskMode;
  }, [selectedRoute, showRoute, taskMode]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    let disposed = false;
    let map: MapLibreMap | null = null;
    const rewardMarkers: RewardMarkerRecord[] = [];
    let moveHandler: ((event: MapLayerMouseEvent) => void) | null = null;
    let clickHandler: ((event: MapLayerMouseEvent) => void) | null = null;
    let enterHandler: (() => void) | null = null;
    let leaveHandler: (() => void) | null = null;

    import("maplibre-gl")
      .then(({ Map, Marker: MapMarker, NavigationControl, setWorkerUrl }) => {
        if (disposed) return;
        setWorkerUrl("/api/autonomy/map-worker");
        map = new Map({
          container,
          style: MAP_STYLE,
          center: [44.8105, 41.7116],
          zoom: 13.6,
          bearing: 0,
          pitch: 0,
          maxPitch: 70,
          attributionControl: { compact: true },
          dragRotate: true,
          touchPitch: true,
        });
        mapRef.current = map;
        map.addControl(
          new NavigationControl({ showCompass: true, showZoom: true }),
          "bottom-left",
        );

        map.once("style.load", () => {
          if (!map || disposed) return;
          map.addSource(ROUTE_SOURCE_ID, { type: "geojson", data: routes });
          map.addLayer({
            id: "qvet-routes-shadow",
            type: "line",
            source: ROUTE_SOURCE_ID,
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": "#050607",
              "line-width": 10,
              "line-opacity": 0.75,
            },
          });
          map.addLayer({
            id: "qvet-routes",
            type: "line",
            source: ROUTE_SOURCE_ID,
            layout: { "line-cap": "round", "line-join": "round" },
            paint: {
              "line-color": routeColorExpression(selectedRouteRef.current),
              "line-width": routeWidthExpression(selectedRouteRef.current),
              "line-opacity": showRouteRef.current ? 1 : 0.22,
            },
          });
          map.addSource(COVERAGE_SOURCE_ID, {
            type: "geojson",
            data: initialCoverage,
          });
          map.addLayer({
            id: "qvet-coverage-fill",
            type: "fill",
            source: COVERAGE_SOURCE_ID,
            paint: {
              "fill-color": [
                "interpolate",
                ["linear"],
                ["get", "freshness"],
                0.27,
                "#d66f4e",
                1,
                "#27c6ad",
              ],
              "fill-opacity": 0.24,
            },
            filter: coverageFilter(taskModeRef.current),
          });
          map.addLayer({
            id: "qvet-coverage-outline",
            type: "line",
            source: COVERAGE_SOURCE_ID,
            paint: {
              "line-color": [
                "interpolate",
                ["linear"],
                ["get", "freshness"],
                0.27,
                "#e26d55",
                1,
                "#77e5d4",
              ],
              "line-width": 1.5,
              "line-opacity": 0.82,
            },
            filter: coverageFilter(taskModeRef.current),
          });

          const markerZones = [
            ...RIDE_COVERAGE_ZONES.map((zone) => ({
              zone,
              scope: "pickup" as const,
            })),
            ...FEATURED_EARNING_ZONES.map((zone) => ({
              zone,
              scope: "earn" as const,
            })),
          ];
          for (const { zone, scope } of markerZones) {
            const element = document.createElement("div");
            element.className = "qvet-driver-map__reward-marker";
            element.textContent = `+$${formatUsdcAtomic(zone.rewardAtomic)}`;
            element.setAttribute(
              "aria-label",
              `$${formatUsdcAtomic(zone.rewardAtomic)} priority reward near ${zone.roadNames[0] ?? zone.areaLabel}`,
            );
            const marker = new MapMarker({ element, anchor: "bottom" })
              .setLngLat(mutableLngLat(zone.center))
              .addTo(map);
            element.hidden =
              taskModeRef.current === "pickup" && scope !== "pickup";
            rewardMarkers.push({ marker, scope });
          }
          rewardMarkersRef.current = rewardMarkers;

          const updateHoveredZone = (event: MapLayerMouseEvent) => {
            const cell = event.features?.[0]?.properties.cell;
            if (typeof cell !== "string") return;
            const zone = zonesByCell.get(cell);
            if (!zone) return;
            if (hoveredCellRef.current === cell && event.type !== "click") {
              return;
            }
            hoveredCellRef.current = cell;
            setHoveredZone({ zone, x: event.point.x, y: event.point.y });
          };
          moveHandler = updateHoveredZone;
          clickHandler = updateHoveredZone;
          enterHandler = () => {
            if (map) map.getCanvas().style.cursor = "pointer";
          };
          leaveHandler = () => {
            if (map) map.getCanvas().style.cursor = "";
            hoveredCellRef.current = null;
            setHoveredZone(null);
          };
          map.on("mousemove", "qvet-coverage-fill", moveHandler);
          map.on("click", "qvet-coverage-fill", clickHandler);
          map.on("mouseenter", "qvet-coverage-fill", enterHandler);
          map.on("mouseleave", "qvet-coverage-fill", leaveHandler);

          const vehicle = document.createElement("div");
          vehicle.className = "qvet-driver-map__vehicle";
          vehicle.setAttribute("aria-label", "Contributor vehicle position");
          vehicleMarkerRef.current = new MapMarker({
            element: vehicle,
            anchor: "center",
            rotationAlignment: "map",
          })
            .setLngLat(
              mutableLngLat(
                DRIVER_ROUTES[selectedRouteRef.current].coordinates[0],
              ),
            )
            .addTo(map);
          setMapState("ready");
        });
      })
      .catch(() => setMapState("fallback"));

    return () => {
      disposed = true;
      if (map && moveHandler) {
        map.off("mousemove", "qvet-coverage-fill", moveHandler);
      }
      if (map && clickHandler) {
        map.off("click", "qvet-coverage-fill", clickHandler);
      }
      if (map && enterHandler) {
        map.off("mouseenter", "qvet-coverage-fill", enterHandler);
      }
      if (map && leaveHandler) {
        map.off("mouseleave", "qvet-coverage-fill", leaveHandler);
      }
      rewardMarkers.forEach(({ marker }) => marker.remove());
      rewardMarkersRef.current = [];
      vehicleMarkerRef.current?.remove();
      vehicleMarkerRef.current = null;
      mapRef.current = null;
      map?.remove();
    };
  }, [initialCoverage, routes, zonesByCell]);

  useEffect(() => {
    const source = mapRef.current?.getSource(COVERAGE_SOURCE_ID) as
      GeoJSONSource | undefined;
    source?.setData(coverage);
  }, [coverage]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getLayer("qvet-routes")) return;
    map.setPaintProperty(
      "qvet-routes",
      "line-color",
      routeColorExpression(selectedRoute),
    );
    map.setPaintProperty(
      "qvet-routes",
      "line-width",
      routeWidthExpression(selectedRoute),
    );
    map.setPaintProperty("qvet-routes", "line-opacity", showRoute ? 1 : 0.22);
    if (map.getLayer("qvet-coverage-fill")) {
      map.setFilter("qvet-coverage-fill", coverageFilter(taskMode));
      map.setFilter("qvet-coverage-outline", coverageFilter(taskMode));
    }
    rewardMarkersRef.current.forEach(({ marker, scope }) => {
      marker.getElement().hidden = taskMode === "pickup" && scope !== "pickup";
    });
    hoveredCellRef.current = null;
    setHoveredZone(null);
  }, [selectedRoute, showRoute, taskMode, mapState]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || mapState !== "ready") return;
    if (viewMode === "bev") fitTaskOverview(map, taskMode, selectedRoute);
  }, [mapState, selectedRoute, taskMode, viewMode]);

  useEffect(() => {
    const route = DRIVER_ROUTES[selectedRoute].coordinates;
    const pose = routePoseAtProgress(route, progress);
    const map = mapRef.current;
    let markerHeading = pose.headingDegrees;
    if (map && viewMode === "perspective") {
      const previousBearing = cameraBearingRef.current ?? pose.headingDegrees;
      const bearingDelta = shortestAngleDelta(
        previousBearing,
        pose.headingDegrees,
      );
      const smoothBearing = previousBearing + bearingDelta * 0.09;
      cameraBearingRef.current = smoothBearing;
      markerHeading = shortestAngleDelta(smoothBearing, pose.headingDegrees);
      map.jumpTo({
        center: mutableLngLat(pose.position),
        bearing: smoothBearing,
        pitch: 48,
        zoom: 15.2,
        padding: navigationPadding(map),
      });
    } else if (viewMode === "bev") {
      cameraBearingRef.current = null;
    }
    vehicleMarkerRef.current
      ?.setRotationAlignment(viewMode === "perspective" ? "viewport" : "map")
      .setLngLat(mutableLngLat(pose.position))
      .setRotation(markerHeading);
  }, [progress, selectedRoute, viewMode]);

  return (
    <div
      className="qvet-driver-map"
      data-map-state={mapState}
      data-view-mode={viewMode}
      data-zone-count={zonesForTask(taskMode).length}
      aria-label="Live route and paid coverage map"
    >
      <div className="qvet-driver-map__fallback" aria-hidden="true" />
      <div ref={containerRef} className="qvet-driver-map__canvas" />
      {hoveredZone && taskMode === "earn" && (
        <div
          className="qvet-driver-map__earning-tooltip"
          style={{ left: hoveredZone.x, top: hoveredZone.y }}
          role="status"
        >
          <span>Available mapping profit</span>
          <strong>+${formatUsdcAtomic(hoveredZone.zone.rewardAtomic)}</strong>
          <small>
            {hoveredZone.zone.roadNames[0] ?? hoveredZone.zone.areaLabel}
          </small>
          <dl>
            <div>
              <dt>Freshness</dt>
              <dd>{Math.round(hoveredZone.zone.freshness * 100)}%</dd>
            </div>
            <div>
              <dt>Coverage</dt>
              <dd>{Math.round(hoveredZone.zone.coverageScore * 100)}%</dd>
            </div>
            <div>
              <dt>Last mapped</dt>
              <dd>{hoveredZone.zone.lastUpdatedDays}d ago</dd>
            </div>
          </dl>
        </div>
      )}
      {mapState === "loading" && (
        <p className="qvet-driver-map__notice" role="status">
          Loading road map...
        </p>
      )}
      {mapState === "fallback" && (
        <p className="qvet-driver-map__notice" role="status">
          Road map unavailable. Check the network connection and retry.
        </p>
      )}
      <div className="qvet-driver-map__legend" aria-label="Coverage legend">
        <span>
          <i className="is-stale" /> Coverage needed
        </span>
        <span>
          <i className="is-fresh" /> Recently mapped
        </span>
      </div>
    </div>
  );
}

function createRouteCollection(): FeatureCollection<
  LineString,
  { routeId: DriverRouteId }
> {
  return {
    type: "FeatureCollection",
    features: Object.values(DRIVER_ROUTES).map((route) => ({
      type: "Feature",
      properties: { routeId: route.id },
      geometry: {
        type: "LineString",
        coordinates: route.coordinates.map(mutableLngLat),
      },
    })),
  };
}

function createCoverageCollection(
  progress: number,
  taskMode: DriverTaskMode,
): FeatureCollection<
  Polygon,
  { cell: string; freshness: number; scope: DriverTaskMode }
> {
  const rideCells = new Set(RIDE_COVERAGE_ZONES.map((zone) => zone.cell));
  const zones = zonesForTask(taskMode);
  return {
    type: "FeatureCollection",
    features: zones.map((zone) => ({
      type: "Feature",
      properties: {
        cell: zone.cell,
        freshness: rideCells.has(zone.cell)
          ? routeZoneFreshness(zone.freshness, zone.routeProgress, progress)
          : zone.freshness,
        scope: rideCells.has(zone.cell) ? "pickup" : "earn",
      },
      geometry: {
        type: "Polygon",
        coordinates: [[...zone.boundary, zone.boundary[0]].map(mutableLngLat)],
      },
    })),
  };
}

function routeZoneFreshness(
  baseline: number,
  routeProgress: number | null,
  playbackProgress: number,
): number {
  if (routeProgress === null) return baseline;
  const start = routeProgress - 0.045;
  const completion = Math.min(
    1,
    Math.max(0, (playbackProgress - start) / 0.09),
  );
  return baseline + (1 - baseline) * completion;
}

function shortestAngleDelta(fromDegrees: number, toDegrees: number): number {
  return ((toDegrees - fromDegrees + 540) % 360) - 180;
}

function coverageFilter(taskMode: DriverTaskMode): FilterSpecification {
  if (taskMode === "earn") return ["has", "scope"];
  return ["==", ["get", "scope"], "pickup"];
}

function fitTaskOverview(
  map: MapLibreMap,
  taskMode: DriverTaskMode,
  selectedRoute: DriverRouteId,
): void {
  const points =
    taskMode === "pickup"
      ? DRIVER_ROUTES[selectedRoute].coordinates
      : CITY_EARNING_ZONES.map((zone) => zone.center);
  const longitudes = points.map(([longitude]) => longitude);
  const latitudes = points.map(([, latitude]) => latitude);
  map.fitBounds(
    [
      [Math.min(...longitudes), Math.min(...latitudes)],
      [Math.max(...longitudes), Math.max(...latitudes)],
    ],
    {
      bearing: 0,
      duration: 500,
      padding: overviewPadding(map),
      pitch: 0,
      maxZoom: taskMode === "pickup" ? 14.5 : 12.8,
    },
  );
}

function navigationPadding(map: MapLibreMap): {
  top: number;
  right: number;
  bottom: number;
  left: number;
} {
  const width = map.getContainer().clientWidth;
  if (width <= 720) return { top: 80, right: 24, bottom: 260, left: 24 };
  return { top: 70, right: 420, bottom: 36, left: 36 };
}

function overviewPadding(map: MapLibreMap): {
  top: number;
  right: number;
  bottom: number;
  left: number;
} {
  const width = map.getContainer().clientWidth;
  if (width <= 720) return { top: 70, right: 28, bottom: 290, left: 28 };
  return { top: 70, right: 430, bottom: 60, left: 60 };
}

function routeColorExpression(
  selectedRoute: DriverRouteId,
): ["case", ["==", ["get", "routeId"], DriverRouteId], string, string] {
  return [
    "case",
    ["==", ["get", "routeId"], selectedRoute],
    selectedRoute === "coverage" ? "#65e0cf" : "#f0eee7",
    "#77808a",
  ];
}

function routeWidthExpression(
  selectedRoute: DriverRouteId,
): ["case", ["==", ["get", "routeId"], DriverRouteId], number, number] {
  return ["case", ["==", ["get", "routeId"], selectedRoute], 6, 3];
}

function mutableLngLat(value: LngLat): [number, number] {
  return [value[0], value[1]];
}
