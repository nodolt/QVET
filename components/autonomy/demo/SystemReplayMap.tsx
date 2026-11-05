"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import type {
  Feature,
  FeatureCollection,
  LineString,
  Point,
  Polygon,
} from "geojson";
import type { GeoJSONSource, Map as MapLibreMap, Marker } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  DRIVER_ROUTES,
  routePoseAtProgress,
  routeProgressAtPlaybackTime,
  type LngLat,
} from "./driver-data";
import {
  AUTONOMY_MAP_STYLE_URL,
  AUTONOMY_MAP_WORKER_URL,
  installBasemapDeadline,
  installMapImageFallback,
  preferEnglishMapLabels,
} from "./map-style";
import type {
  DemoCoordinateFrame,
  DemoRadarFrame,
  DemoViewMode,
  DemoWorldFeature,
} from "./types";

interface SystemReplayMapProps {
  readonly timeSeconds: number;
  readonly durationSeconds: number;
  readonly viewMode: DemoViewMode;
  readonly coordinateFrame: Extract<DemoCoordinateFrame, "enu" | "worldgraph">;
  readonly radarFrame: DemoRadarFrame;
  readonly features: readonly DemoWorldFeature[];
  readonly worldUpdated: boolean;
}

type MapState = "loading" | "ready" | "fallback";
const MAP_SOURCE = "qvet-replay-map";

export function SystemReplayMap({
  timeSeconds,
  durationSeconds,
  viewMode,
  coordinateFrame,
  radarFrame,
  features,
  worldUpdated,
}: SystemReplayMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const vehicleRef = useRef<Marker | null>(null);
  const cameraBearingRef = useRef<number | null>(null);
  const [mapState, setMapState] = useState<MapState>("loading");
  const [replayOnly, setReplayOnly] = useState(false);
  const playbackFraction = Math.min(1, timeSeconds / durationSeconds);
  const routeProgress = routeProgressAtPlaybackTime(
    DRIVER_ROUTES.coverage.coordinates,
    playbackFraction,
  );
  const pose = routePoseAtProgress(
    DRIVER_ROUTES.coverage.coordinates,
    routeProgress,
  );
  const data = useMemo(
    () =>
      createReplayCollection(
        pose.position,
        pose.headingDegrees,
        timeSeconds,
        coordinateFrame,
        radarFrame,
        features,
      ),
    [
      coordinateFrame,
      features,
      pose.headingDegrees,
      pose.position,
      radarFrame,
      timeSeconds,
    ],
  );
  const initialDataRef = useRef(data);
  const initialPoseRef = useRef(pose);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    let disposed = false;
    let map: MapLibreMap | null = null;
    let cancelBasemapDeadline: (() => void) | undefined;
    import("maplibre-gl")
      .then(({ Map, Marker: MapMarker, NavigationControl, setWorkerUrl }) => {
        if (disposed) return;
        setWorkerUrl(AUTONOMY_MAP_WORKER_URL);
        map = new Map({
          container,
          style: AUTONOMY_MAP_STYLE_URL,
          center: mutableLngLat(DRIVER_ROUTES.coverage.coordinates[0]),
          zoom: 14.4,
          pitch: 0,
          maxPitch: 70,
          attributionControl: { compact: true },
        });
        mapRef.current = map;
        installMapImageFallback(map);
        map.addControl(
          new NavigationControl({ showCompass: true, showZoom: true }),
          "bottom-left",
        );
        map.once("style.load", () => {
          if (!map || disposed) return;
          preferEnglishMapLabels(map);
          map.addSource(MAP_SOURCE, {
            type: "geojson",
            data: initialDataRef.current,
          });
          addReplayLayers(map);
          const vehicle = document.createElement("div");
          vehicle.className = "qvet-system-map__vehicle";
          vehicle.setAttribute("aria-label", "QVET contributor vehicle");
          vehicleRef.current = new MapMarker({
            element: vehicle,
            anchor: "center",
            rotationAlignment: "map",
          })
            .setLngLat(mutableLngLat(initialPoseRef.current.position))
            .setRotation(initialPoseRef.current.headingDegrees)
            .addTo(map);
          setMapState("ready");
        });
        cancelBasemapDeadline = installBasemapDeadline(map, () =>
          setReplayOnly(true),
        );
      })
      .catch(() => {
        if (!disposed) setMapState("fallback");
      });
    return () => {
      disposed = true;
      cancelBasemapDeadline?.();
      vehicleRef.current?.remove();
      vehicleRef.current = null;
      mapRef.current = null;
      map?.remove();
    };
  }, []);

  useEffect(() => {
    const source = mapRef.current?.getSource(MAP_SOURCE) as
      GeoJSONSource | undefined;
    source?.setData(data);
  }, [data, mapState]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || mapState !== "ready") return;
    let cameraBearing = 0;
    if (viewMode === "perspective") {
      const previous = cameraBearingRef.current ?? pose.headingDegrees;
      cameraBearing =
        previous + shortestAngleDelta(previous, pose.headingDegrees) * 0.055;
      cameraBearingRef.current = cameraBearing;
    } else {
      cameraBearingRef.current = null;
    }
    const markerRotation =
      viewMode === "perspective"
        ? shortestAngleDelta(cameraBearing, pose.headingDegrees)
        : pose.headingDegrees;
    vehicleRef.current
      ?.setRotationAlignment(viewMode === "perspective" ? "viewport" : "map")
      .setLngLat(mutableLngLat(pose.position))
      .setRotation(markerRotation);
    map.jumpTo({
      center: mutableLngLat(pose.position),
      bearing: viewMode === "perspective" ? cameraBearing : 0,
      pitch: viewMode === "perspective" ? 52 : 0,
      zoom: viewMode === "perspective" ? 14.8 : 14.2,
      padding: { top: 90, right: 30, bottom: 80, left: 30 },
    });
  }, [mapState, pose.headingDegrees, pose.position, viewMode]);

  return (
    <div
      className="qvet-system-map"
      data-map-state={mapState}
      data-coordinate-frame={coordinateFrame}
      data-view-mode={viewMode}
      aria-label="QVET replay on the live road map"
    >
      <div ref={containerRef} className="qvet-system-map__canvas" />
      <div className="qvet-system-map__mode">
        <strong>
          {coordinateFrame === "enu" ? "Road frame" : "Persistent WorldGraph"}
        </strong>
        <span>
          {coordinateFrame === "enu"
            ? `${radarFrame.detections.length} ego-stabilized returns`
            : `${features.length} persistent features / ${worldUpdated ? "updated" : "baseline"}`}
        </span>
        {replayOnly && mapState === "ready" && (
          <span>Replay geometry only</span>
        )}
      </div>
      {mapState !== "ready" && (
        <p className="qvet-system-map__notice" role="status">
          {mapState === "loading"
            ? "Loading road context..."
            : "Road map unavailable"}
        </p>
      )}
    </div>
  );
}

function addReplayLayers(map: MapLibreMap): void {
  map.addLayer({
    id: "qvet-replay-route",
    type: "line",
    source: MAP_SOURCE,
    filter: ["==", ["get", "kind"], "route"],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#dbe9e6", "line-opacity": 0.62, "line-width": 4 },
  });
  map.addLayer({
    id: "qvet-replay-range",
    type: "fill",
    source: MAP_SOURCE,
    filter: ["==", ["get", "kind"], "range"],
    paint: { "fill-color": "#42cbbb", "fill-opacity": 0.045 },
  });
  map.addLayer({
    id: "qvet-replay-pulses",
    type: "line",
    source: MAP_SOURCE,
    filter: ["==", ["get", "kind"], "pulse"],
    paint: {
      "line-color": "#a9fff1",
      "line-opacity": ["get", "opacity"],
      "line-width": 1.6,
    },
  });
  map.addLayer({
    id: "qvet-replay-points",
    type: "circle",
    source: MAP_SOURCE,
    filter: ["in", ["get", "kind"], ["literal", ["radar", "world"]]],
    paint: {
      "circle-color": [
        "case",
        ["==", ["get", "kind"], "world"],
        "#87eddb",
        "#f0a16f",
      ],
      "circle-radius": ["case", ["==", ["get", "kind"], "world"], 4, 2.5],
      "circle-opacity": ["case", ["==", ["get", "kind"], "world"], 0.88, 0.68],
      "circle-stroke-color": "#0a0d10",
      "circle-stroke-width": 1,
    },
  });
}

function createReplayCollection(
  position: LngLat,
  headingDegrees: number,
  timeSeconds: number,
  coordinateFrame: Extract<DemoCoordinateFrame, "enu" | "worldgraph">,
  radarFrame: DemoRadarFrame,
  features: readonly DemoWorldFeature[],
): FeatureCollection {
  const route: Feature<LineString> = {
    type: "Feature",
    properties: { kind: "route" },
    geometry: {
      type: "LineString",
      coordinates: DRIVER_ROUTES.coverage.coordinates.map(mutableLngLat),
    },
  };
  const range: Feature<Polygon> = circleFeature(position, 225, "range", 0.05);
  const pulses = [0, 0.34, 0.68].map((offset) => {
    const phase = (timeSeconds * 0.32 + offset) % 1;
    return circleFeature(
      position,
      18 + phase * 207,
      "pulse",
      (1 - phase) * 0.72,
    );
  });
  const points: Feature<Point>[] =
    coordinateFrame === "enu"
      ? radarFrame.detections.slice(0, 180).map((detection) => {
          const absoluteBearing =
            headingDegrees + (detection.azimuth_rad * 180) / Math.PI;
          return {
            type: "Feature",
            properties: { kind: "radar" },
            geometry: {
              type: "Point",
              coordinates: destination(
                position,
                absoluteBearing,
                detection.range_m,
              ),
            },
          };
        })
      : features.flatMap((feature) =>
          feature.geometry_xyz_m.slice(0, 5).map((point) => ({
            type: "Feature" as const,
            properties: { kind: "world" },
            geometry: {
              type: "Point" as const,
              coordinates: enuOffset(
                DRIVER_ROUTES.coverage.coordinates[0],
                point[0],
                point[1],
              ),
            },
          })),
        );
  return {
    type: "FeatureCollection",
    features: [route, range, ...pulses, ...points],
  };
}

function circleFeature(
  center: LngLat,
  radiusM: number,
  kind: "range" | "pulse",
  opacity: number,
): Feature<Polygon> {
  const coordinates = Array.from({ length: 49 }, (_, index) =>
    destination(center, (index / 48) * 360, radiusM),
  );
  return {
    type: "Feature",
    properties: { kind, opacity },
    geometry: { type: "Polygon", coordinates: [coordinates] },
  };
}

function destination(
  start: LngLat,
  bearingDegrees: number,
  distanceM: number,
): [number, number] {
  const bearing = (bearingDegrees * Math.PI) / 180;
  const latitudeScale = 111_320;
  const longitudeScale = latitudeScale * Math.cos((start[1] * Math.PI) / 180);
  return [
    start[0] + (Math.sin(bearing) * distanceM) / longitudeScale,
    start[1] + (Math.cos(bearing) * distanceM) / latitudeScale,
  ];
}

function enuOffset(
  origin: LngLat,
  eastM: number,
  northM: number,
): [number, number] {
  const latitudeScale = 111_320;
  const longitudeScale = latitudeScale * Math.cos((origin[1] * Math.PI) / 180);
  return [
    origin[0] + eastM / longitudeScale,
    origin[1] + northM / latitudeScale,
  ];
}

function shortestAngleDelta(fromDegrees: number, toDegrees: number): number {
  return ((toDegrees - fromDegrees + 540) % 360) - 180;
}

function mutableLngLat(value: LngLat): [number, number] {
  return [value[0], value[1]];
}
