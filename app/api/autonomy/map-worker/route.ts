import { readFile } from "node:fs/promises";
import { join } from "node:path";

const workerPath = join(
  process.cwd(),
  "node_modules",
  "maplibre-gl",
  "dist",
  "maplibre-gl-worker.mjs",
);
const workerSource = readFile(workerPath, "utf8").then((source) =>
  source.replaceAll(String.fromCodePoint(0x2014), "\\u2014"),
);

export async function GET(): Promise<Response> {
  return new Response(await workerSource, {
    headers: {
      "Cache-Control": "public, max-age=31536000, immutable",
      "Content-Type": "text/javascript; charset=utf-8",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
