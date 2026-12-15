import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ImageResponse } from "next/og";

import { shareImage } from "@/lib/site-metadata";

export const dynamic = "force-static";

const logo = readFileSync(
  join(process.cwd(), "public/logo-button.svg"),
  "base64",
);

export function GET() {
  return new ImageResponse(
    <div
      style={{
        alignItems: "center",
        background: "#050505",
        display: "flex",
        height: "100%",
        justifyContent: "center",
        width: "100%",
      }}
    >
      {/* Keep the full wordmark inside a centered square thumbnail. */}
      {/* eslint-disable-next-line @next/next/no-img-element -- ImageResponse renders the embedded SVG directly. */}
      <img
        src={`data:image/svg+xml;base64,${logo}`}
        width={582}
        alt={shareImage.alt}
      />
    </div>,
    { width: shareImage.width, height: shareImage.height },
  );
}
