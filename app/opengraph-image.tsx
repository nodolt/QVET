import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ImageResponse } from "next/og";

export const alt = "QVET";
export const size = {
  width: 1200,
  height: 630,
};
export const contentType = "image/png";

const logo = readFileSync(
  join(process.cwd(), "public/logo-button.svg"),
  "base64",
);

export default function OpenGraphImage() {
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
      <img src={`data:image/svg+xml;base64,${logo}`} width={582} alt={alt} />
    </div>,
    size,
  );
}
