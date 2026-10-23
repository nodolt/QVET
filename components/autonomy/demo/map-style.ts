import type { Map as MapLibreMap } from "maplibre-gl";

export const AUTONOMY_MAP_STYLE_URL =
  "https://tiles.openfreemap.org/styles/dark";
export const AUTONOMY_MAP_WORKER_URL = new URL(
  "maplibre-gl/dist/maplibre-gl-worker.mjs",
  import.meta.url,
).toString();

const TRANSPARENT_PIXEL = {
  width: 1,
  height: 1,
  data: new Uint8Array([0, 0, 0, 0]),
};

const ENGLISH_TEXT_FIELD: [
  "coalesce",
  ["get", "name_en"],
  ["get", "name:latin"],
  ["get", "name"],
] = ["coalesce", ["get", "name_en"], ["get", "name:latin"], ["get", "name"]];

export function preferEnglishMapLabels(map: MapLibreMap): void {
  map.getStyle().layers.forEach((layer) => {
    if (layer.type !== "symbol") return;
    const textField = map.getLayoutProperty(layer.id, "text-field");
    if (
      textField === undefined ||
      !JSON.stringify(textField).includes("name")
    ) {
      return;
    }
    map.setLayoutProperty(layer.id, "text-field", ENGLISH_TEXT_FIELD);
  });
}

export function installMapImageFallback(map: MapLibreMap): void {
  map.setMissingStyleImageResolver((imageId) => {
    if (imageId === "wood-pattern" && !map.hasImage(imageId)) {
      map.addImage(imageId, TRANSPARENT_PIXEL);
    }
  });
}
