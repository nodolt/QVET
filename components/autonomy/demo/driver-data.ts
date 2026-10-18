import { cellToBoundary, cellToLatLng, latLngToCell } from "h3-js";

import { wgs84ToEnu } from "@/lib/autonomy/geodesy";
import tbilisiRoadCoverage from "@/lib/autonomy/tbilisi-road-cells.json";

import type { DemoTrajectorySample } from "./types";

export type LngLat = readonly [longitude: number, latitude: number];
export type DriverRouteId = "fastest" | "coverage";
export type DriverTaskMode = "pickup" | "earn";

export interface DriverRoute {
  readonly id: DriverRouteId;
  readonly label: string;
  readonly distanceMeters: number;
  readonly durationSeconds: number;
  readonly rewardAtomic: number;
  readonly coordinates: readonly LngLat[];
}

export interface CoverageZone {
  readonly cell: string;
  readonly center: LngLat;
  readonly boundary: readonly LngLat[];
  readonly rewardAtomic: number;
  readonly freshness: number;
  readonly areaLabel: string;
  readonly routeProgress: number | null;
  readonly importanceScore: number;
  readonly accessDifficultyScore: number;
  readonly coverageScore: number;
  readonly lastUpdatedDays: number;
  readonly roadClass: string;
  readonly roadNames: readonly string[];
  readonly roadSegments: number;
}

export interface DriverRoutePose {
  readonly position: LngLat;
  readonly headingDegrees: number;
}

const routeLengthCache = new WeakMap<readonly LngLat[], readonly number[]>();
const routeTimingCache = new WeakMap<readonly LngLat[], readonly number[]>();

const FASTEST_ROUTE: readonly LngLat[] = [
  [44.826908, 41.715133],
  [44.826485, 41.715502],
  [44.825089, 41.713953],
  [44.824538, 41.712419],
  [44.823823, 41.711971],
  [44.822809, 41.712048],
  [44.822009, 41.711325],
  [44.81922, 41.711401],
  [44.81633, 41.711495],
  [44.813514, 41.711469],
  [44.812764, 41.711654],
  [44.810996, 41.711515],
  [44.808279, 41.711801],
  [44.806061, 41.71146],
  [44.804382, 41.710759],
  [44.803738, 41.710371],
  [44.803888, 41.710125],
  [44.803877, 41.709904],
  [44.803403, 41.708936],
  [44.80314, 41.708387],
  [44.802349, 41.706894],
  [44.80062, 41.706147],
  [44.800171, 41.705351],
  [44.79918, 41.704586],
  [44.798865, 41.704421],
  [44.79798, 41.704232],
  [44.795515, 41.705273],
  [44.794127, 41.707188],
  [44.793763, 41.708085],
  [44.793798, 41.7082],
];

const COVERAGE_ROUTE: readonly LngLat[] = [
  [44.826908, 41.715133],
  [44.826485, 41.715502],
  [44.827668, 41.717127],
  [44.825565, 41.718036],
  [44.823768, 41.717968],
  [44.821729, 41.717786],
  [44.820168, 41.717394],
  [44.818672, 41.716245],
  [44.818182, 41.715552],
  [44.818036, 41.714394],
  [44.817667, 41.714115],
  [44.81565, 41.713859],
  [44.814893, 41.712896],
  [44.813031, 41.711853],
  [44.811556, 41.711455],
  [44.808802, 41.711827],
  [44.806372, 41.711567],
  [44.804707, 41.710853],
  [44.803748, 41.710394],
  [44.803789, 41.710284],
  [44.803902, 41.70992],
  [44.803699, 41.709556],
  [44.803163, 41.708435],
  [44.802453, 41.706973],
  [44.80123, 41.70641],
  [44.800406, 41.7055],
  [44.799349, 41.704725],
  [44.798901, 41.704446],
  [44.798364, 41.704047],
  [44.796139, 41.705012],
  [44.794449, 41.706546],
  [44.793716, 41.708061],
  [44.793798, 41.7082],
];

export const DRIVER_ROUTES: Readonly<Record<DriverRouteId, DriverRoute>> = {
  fastest: {
    id: "fastest",
    label: "Fastest route",
    distanceMeters: 4_008,
    durationSeconds: 440,
    rewardAtomic: 0,
    coordinates: FASTEST_ROUTE,
  },
  coverage: {
    id: "coverage",
    label: "Coverage route",
    distanceMeters: 4_463,
    durationSeconds: 451,
    rewardAtomic: 2_500_000,
    coordinates: COVERAGE_ROUTE,
  },
};

const RIDE_COVERAGE_CENTERS: readonly (readonly [
  LngLat,
  number,
  number,
  string,
  number,
])[] = [
  [[44.8271, 41.7151], 650_000, 0.27, "Freedom Square", 0.08],
  [[44.8182, 41.7155], 1_050_000, 0.43, "Rustaveli corridor", 0.38],
  [[44.8088, 41.7118], 800_000, 0.61, "Vera approach", 0.63],
];

const EARNING_HUBS: readonly (readonly [LngLat, string])[] = [
  [[44.8271, 41.7151], "Central Tbilisi"],
  [[44.7858, 41.7091], "Vake"],
  [[44.7782, 41.7246], "Saburtalo south"],
  [[44.7709, 41.7319], "Saburtalo north"],
  [[44.8012, 41.7302], "Heroes Square"],
  [[44.8109, 41.7427], "Didube approach"],
  [[44.8405, 41.7201], "Avlabari"],
  [[44.8567, 41.6936], "Isani"],
  [[44.8711, 41.6838], "Samgori"],
  [[44.7527, 41.7207], "Dighomi connector"],
  [[44.7444, 41.7011], "University corridor"],
  [[44.7956, 41.6878], "Ortachala"],
];

function createCoverageZones(
  centers: readonly (readonly [LngLat, number, number, string, number])[],
): readonly CoverageZone[] {
  return centers.map(
    ([center, rewardAtomic, freshness, areaLabel, routeProgress], index) => {
      const cell = latLngToCell(center[1], center[0], 9);
      return {
        cell,
        center,
        boundary: cellToBoundary(cell).map<LngLat>(([latitude, longitude]) => [
          longitude,
          latitude,
        ]),
        rewardAtomic,
        freshness,
        areaLabel,
        routeProgress,
        importanceScore: 0.72 + (index % 3) * 0.11,
        accessDifficultyScore: 0.58 + (index % 2) * 0.18,
        coverageScore: 0.36 + index * 0.13,
        lastUpdatedDays: 21 - index * 5,
        roadClass: index === 0 ? "primary" : "secondary",
        roadNames: [areaLabel],
        roadSegments: 4 + index,
      };
    },
  );
}

function createCityCoverageZones(): readonly CoverageZone[] {
  const rideByCell = new Map(
    createCoverageZones(RIDE_COVERAGE_CENTERS).map((zone) => [zone.cell, zone]),
  );
  const cells = new Map<string, CoverageZone>(rideByCell);
  tbilisiRoadCoverage.cells.forEach((roadCell) => {
    const cell = roadCell.cell;
    if (cells.has(cell)) return;
    const [latitude, longitude] = cellToLatLng(cell);
    const center: LngLat = [longitude, latitude];
    const seed = deterministicCellSeed(cell);
    const nearestHub = EARNING_HUBS.reduce((nearest, hub) =>
      squaredDistance(center, hub[0]) < squaredDistance(center, nearest[0])
        ? hub
        : nearest,
    );
    const freshnessPercent = 14 + (seed % 68);
    const lastUpdatedDays = Math.max(
      1,
      Math.round((1 - freshnessPercent / 100) * 38 + (seed % 6)),
    );
    cells.set(cell, {
      cell,
      center,
      boundary: cellToBoundary(cell).map<LngLat>(
        ([boundaryLatitude, boundaryLongitude]) => [
          boundaryLongitude,
          boundaryLatitude,
        ],
      ),
      rewardAtomic: 550_000 + (seed % 13) * 75_000,
      freshness: freshnessPercent / 100,
      areaLabel: nearestHub[1],
      routeProgress: null,
      importanceScore: roadImportance(roadCell.primaryRoadClass),
      accessDifficultyScore: 0.42 + ((seed * 7) % 49) / 100,
      coverageScore: 0.28 + ((seed * 11) % 64) / 100,
      lastUpdatedDays,
      roadClass: roadCell.primaryRoadClass,
      roadNames: roadCell.roadNames,
      roadSegments: roadCell.roadSegments,
    });
  });
  return [...cells.values()];
}

function roadImportance(roadClass: string): number {
  if (roadClass === "motorway" || roadClass === "trunk") return 1;
  if (roadClass === "primary") return 0.94;
  if (roadClass === "secondary") return 0.84;
  if (roadClass === "tertiary") return 0.74;
  return 0.58;
}

function deterministicCellSeed(cell: string): number {
  return [...cell].reduce(
    (value, character) => (value * 31 + character.charCodeAt(0)) % 10_007,
    17,
  );
}

function squaredDistance(start: LngLat, end: LngLat): number {
  return (start[0] - end[0]) ** 2 + (start[1] - end[1]) ** 2;
}

export const RIDE_COVERAGE_ZONES = createCoverageZones(RIDE_COVERAGE_CENTERS);
export const CITY_EARNING_ZONES = createCityCoverageZones();

export function coverageZoneLabel(zone: CoverageZone): string {
  return zone.areaLabel;
}

export function coverageZoneDescriptor(zone: CoverageZone): string {
  const roadClass = zone.roadClass.replaceAll("_", " ");
  return `${roadClass} corridor / ${Math.round(zone.freshness * 100)}% fresh`;
}

export function priorityEarningZones(limit: number): readonly CoverageZone[] {
  const rideCells = new Set(RIDE_COVERAGE_ZONES.map((zone) => zone.cell));
  const areaCounts = new Map<string, number>();
  const ordered = CITY_EARNING_ZONES.filter(
    (zone) => !rideCells.has(zone.cell),
  ).sort((left, right) => {
    const leftScore =
      left.rewardAtomic * (1 + left.importanceScore) * (2 - left.freshness);
    const rightScore =
      right.rewardAtomic * (1 + right.importanceScore) * (2 - right.freshness);
    return rightScore - leftScore || left.cell.localeCompare(right.cell);
  });
  const selected: CoverageZone[] = [];
  for (const zone of ordered) {
    if ((areaCounts.get(zone.areaLabel) ?? 0) >= 2) continue;
    const overlaps = selected.some(
      (candidate) => squaredDistance(candidate.center, zone.center) < 0.00006,
    );
    if (overlaps) continue;
    selected.push(zone);
    areaCounts.set(zone.areaLabel, (areaCounts.get(zone.areaLabel) ?? 0) + 1);
    if (selected.length === limit) break;
  }
  return selected;
}

export function zonesForTask(
  taskMode: DriverTaskMode,
): readonly CoverageZone[] {
  return taskMode === "pickup" ? RIDE_COVERAGE_ZONES : CITY_EARNING_ZONES;
}

export function pointAlongRoute(
  coordinates: readonly LngLat[],
  progress: number,
): LngLat {
  return routePoseAtProgress(coordinates, progress).position;
}

export function routePoseAtProgress(
  coordinates: readonly LngLat[],
  progress: number,
): DriverRoutePose {
  const boundedProgress = Math.min(1, Math.max(0, progress));
  const lengths = routeSegmentLengths(coordinates);
  const totalLength = lengths.reduce((sum, value) => sum + value, 0);
  const targetDistance = totalLength * boundedProgress;
  const position = routePositionAtDistance(
    coordinates,
    lengths,
    targetDistance,
  );
  const headingWindowMeters = Math.min(95, totalLength * 0.035);
  const headingStart = routePositionAtDistance(
    coordinates,
    lengths,
    Math.max(0, targetDistance - headingWindowMeters),
  );
  const headingEnd = routePositionAtDistance(
    coordinates,
    lengths,
    Math.min(totalLength, targetDistance + headingWindowMeters),
  );
  return {
    position,
    headingDegrees: bearingBetween(headingStart, headingEnd),
  };
}

export function routeProgressAtPlaybackTime(
  coordinates: readonly LngLat[],
  elapsedFraction: number,
): number {
  const boundedTime = Math.min(1, Math.max(0, elapsedFraction));
  const sampleCount = 180;
  const cumulativeTime = routeTimingProfile(coordinates, sampleCount);
  const totalTime = cumulativeTime.at(-1) ?? 1;
  const targetTime = boundedTime * totalTime;
  const upperIndex = cumulativeTime.findIndex((value) => value >= targetTime);
  if (upperIndex <= 0) return boundedTime >= 1 ? 1 : 0;
  const lowerTime = cumulativeTime[upperIndex - 1];
  const upperTime = cumulativeTime[upperIndex];
  const withinStep =
    (targetTime - lowerTime) / Math.max(upperTime - lowerTime, 0.001);
  return (upperIndex - 1 + withinStep) / sampleCount;
}

function routeTimingProfile(
  coordinates: readonly LngLat[],
  sampleCount: number,
): readonly number[] {
  const cached = routeTimingCache.get(coordinates);
  if (cached) return cached;
  const cumulativeTime: number[] = [0];
  let totalTime = 0;
  for (let index = 1; index <= sampleCount; index += 1) {
    const progress = index / sampleCount;
    const before = routePoseAtProgress(
      coordinates,
      Math.max(0, progress - 1 / sampleCount),
    );
    const after = routePoseAtProgress(
      coordinates,
      Math.min(1, progress + 1 / sampleCount),
    );
    const turnDegrees = Math.abs(
      shortestHeadingDelta(before.headingDegrees, after.headingDegrees),
    );
    const cornerSpeedFactor = Math.max(0.38, 1 - turnDegrees / 82);
    totalTime += 1 / cornerSpeedFactor;
    cumulativeTime.push(totalTime);
  }
  routeTimingCache.set(coordinates, cumulativeTime);
  return cumulativeTime;
}

function shortestHeadingDelta(fromDegrees: number, toDegrees: number): number {
  return ((toDegrees - fromDegrees + 540) % 360) - 180;
}

function routePositionAtDistance(
  coordinates: readonly LngLat[],
  lengths: readonly number[],
  targetDistance: number,
): LngLat {
  let traversed = 0;
  let startIndex = 0;
  for (let index = 0; index < lengths.length; index += 1) {
    if (traversed + lengths[index] >= targetDistance) {
      startIndex = index;
      break;
    }
    traversed += lengths[index];
    startIndex = index;
  }
  const endIndex = Math.min(coordinates.length - 1, startIndex + 1);
  const segmentLength = lengths[startIndex] ?? 1;
  const segmentProgress = Math.min(
    1,
    Math.max(0, (targetDistance - traversed) / segmentLength),
  );
  const start = coordinates[startIndex];
  const end = coordinates[endIndex];
  return [
    start[0] + (end[0] - start[0]) * segmentProgress,
    start[1] + (end[1] - start[1]) * segmentProgress,
  ];
}

export function earnedRouteRewardAtomic(
  routeId: DriverRouteId,
  progress: number,
): number {
  if (routeId !== "coverage") return 0;
  const boundedProgress = Math.min(1, Math.max(0, progress));
  return RIDE_COVERAGE_ZONES.reduce((sum, zone) => {
    const center = zone.routeProgress ?? 1;
    const entry = center - 0.035;
    const exit = center + 0.035;
    const completion = Math.min(
      1,
      Math.max(0, (boundedProgress - entry) / (exit - entry)),
    );
    return sum + Math.round(zone.rewardAtomic * completion);
  }, 0);
}

export function trajectoryAlongRoute(
  trajectory: readonly DemoTrajectorySample[],
  route: DriverRoute,
): readonly DemoTrajectorySample[] {
  const first = route.coordinates[0];
  const duration = Math.max(trajectory.at(-1)?.time_s ?? 1, 0.001);
  return trajectory.map((sample) => {
    const pose = routePoseAtProgress(
      route.coordinates,
      routeProgressAtPlaybackTime(route.coordinates, sample.time_s / duration),
    );
    const position = wgs84ToEnu(
      pose.position[1],
      pose.position[0],
      0,
      first[1],
      first[0],
      0,
    );
    const yawRad = (pose.headingDegrees * Math.PI) / 180;
    return {
      ...sample,
      position_enu_m: position,
      velocity_enu_mps: [
        Math.sin(yawRad) * sample.speed_mps,
        Math.cos(yawRad) * sample.speed_mps,
        0,
      ],
      yaw_rad: yawRad,
    };
  });
}

function routeSegmentLengths(
  coordinates: readonly LngLat[],
): readonly number[] {
  const cached = routeLengthCache.get(coordinates);
  if (cached) return cached;
  const lengths = coordinates
    .slice(0, -1)
    .map((start, index) => haversineMeters(start, coordinates[index + 1]));
  routeLengthCache.set(coordinates, lengths);
  return lengths;
}

function haversineMeters(start: LngLat, end: LngLat): number {
  const latitudeDelta = ((end[1] - start[1]) * Math.PI) / 180;
  const longitudeDelta = ((end[0] - start[0]) * Math.PI) / 180;
  const startLatitude = (start[1] * Math.PI) / 180;
  const endLatitude = (end[1] * Math.PI) / 180;
  const value =
    Math.sin(latitudeDelta / 2) ** 2 +
    Math.cos(startLatitude) *
      Math.cos(endLatitude) *
      Math.sin(longitudeDelta / 2) ** 2;
  return 6_371_000 * 2 * Math.atan2(Math.sqrt(value), Math.sqrt(1 - value));
}

function bearingBetween(start: LngLat, end: LngLat): number {
  const longitudeDelta = ((end[0] - start[0]) * Math.PI) / 180;
  const startLatitude = (start[1] * Math.PI) / 180;
  const endLatitude = (end[1] * Math.PI) / 180;
  const y = Math.sin(longitudeDelta) * Math.cos(endLatitude);
  const x =
    Math.cos(startLatitude) * Math.sin(endLatitude) -
    Math.sin(startLatitude) * Math.cos(endLatitude) * Math.cos(longitudeDelta);
  return (Math.atan2(y, x) * 180) / Math.PI;
}
