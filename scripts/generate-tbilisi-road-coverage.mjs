import { writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { latLngToCell } from "h3-js";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUTPUT = resolve(ROOT, "lib", "autonomy", "tbilisi-road-cells.json");
const OVERPASS_URLS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter",
];
const BOUNDS = [41.62, 44.65, 41.84, 45.02];
const ROAD_TYPES = [
  "motorway",
  "motorway_link",
  "trunk",
  "trunk_link",
  "primary",
  "primary_link",
  "secondary",
  "secondary_link",
  "tertiary",
  "tertiary_link",
  "residential",
  "living_street",
  "unclassified",
];
const query = `[out:json][timeout:180];way["highway"~"^(${ROAD_TYPES.join("|")})$"](${BOUNDS.join(",")});out tags geom;`;

const payload = await fetchRoadData();
if (!isOverpassPayload(payload)) {
  throw new TypeError("OpenStreetMap road query returned an invalid payload");
}

const cells = new Map();
for (const element of payload.elements) {
  if (!Array.isArray(element.geometry) || element.geometry.length < 2) continue;
  const roadClass =
    typeof element.tags?.highway === "string"
      ? element.tags.highway
      : "unclassified";
  const roadName =
    typeof element.tags?.name === "string"
      ? sanitizeText(element.tags.name)
      : null;
  for (let index = 1; index < element.geometry.length; index += 1) {
    const start = element.geometry[index - 1];
    const end = element.geometry[index];
    const distanceM = haversineDistanceM(
      start.lat,
      start.lon,
      end.lat,
      end.lon,
    );
    const steps = Math.max(1, Math.ceil(distanceM / 45));
    for (let step = 0; step <= steps; step += 1) {
      const ratio = step / steps;
      const latitude = start.lat + (end.lat - start.lat) * ratio;
      const longitude = start.lon + (end.lon - start.lon) * ratio;
      const cell = latLngToCell(latitude, longitude, 9);
      const current = cells.get(cell) ?? {
        cell,
        roadClasses: new Set(),
        roadNames: new Set(),
        roadSegments: 0,
      };
      current.roadClasses.add(roadClass);
      if (roadName) current.roadNames.add(roadName);
      current.roadSegments += 1;
      cells.set(cell, current);
    }
  }
}

const priority = new Map(
  ROAD_TYPES.map((roadType, index) => [roadType, index]),
);
const output = {
  schema: "qvet.tbilisi_road_cells/1",
  source: "OpenStreetMap contributors",
  sourceUrl: "https://www.openstreetmap.org/copyright",
  h3Resolution: 9,
  bounds: BOUNDS,
  cells: [...cells.values()]
    .sort((left, right) => left.cell.localeCompare(right.cell))
    .map((record) => {
      const roadClasses = [...record.roadClasses].sort(
        (left, right) =>
          (priority.get(left) ?? 99) - (priority.get(right) ?? 99),
      );
      return {
        cell: record.cell,
        primaryRoadClass: roadClasses[0] ?? "unclassified",
        roadNames: [...record.roadNames].sort().slice(0, 1),
        roadSegments: record.roadSegments,
      };
    }),
};

await writeFile(OUTPUT, `${JSON.stringify(output)}\n`, "utf8");
process.stdout.write(
  `Wrote ${output.cells.length} road-aligned H3 cells to ${OUTPUT}\n`,
);

async function fetchRoadData() {
  const failures = [];
  for (const url of OVERPASS_URLS) {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "content-type": "application/x-www-form-urlencoded",
        "user-agent": "QVET-Autonomy-Road-Coverage/1.0",
      },
      body: new URLSearchParams({ data: query }),
    });
    if (response.ok) return response.json();
    failures.push(`${url}: HTTP ${response.status}`);
  }
  throw new Error(`OpenStreetMap road query failed: ${failures.join(", ")}`);
}

function isOverpassPayload(value) {
  return (
    typeof value === "object" && value !== null && Array.isArray(value.elements)
  );
}

function sanitizeText(value) {
  return value.replaceAll("\u2014", " - ").replaceAll(/\s+/g, " ").trim();
}

function haversineDistanceM(startLat, startLng, endLat, endLng) {
  const radians = (value) => (value * Math.PI) / 180;
  const deltaLat = radians(endLat - startLat);
  const deltaLng = radians(endLng - startLng);
  const startLatRad = radians(startLat);
  const endLatRad = radians(endLat);
  const a =
    Math.sin(deltaLat / 2) ** 2 +
    Math.cos(startLatRad) * Math.cos(endLatRad) * Math.sin(deltaLng / 2) ** 2;
  return 6_371_008.8 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
