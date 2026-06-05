import { ImageResponse } from "next/og";

export const alt = "QVET, radar-powered edge AI for coordinated city traffic";
export const size = {
  width: 1200,
  height: 630,
};
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    <div
      style={{
        alignItems: "stretch",
        background: "#050505",
        color: "#f4f4f0",
        display: "flex",
        flexDirection: "column",
        fontFamily: "Arial, sans-serif",
        height: "100%",
        justifyContent: "space-between",
        padding: "72px 80px",
        width: "100%",
      }}
    >
      <div
        style={{
          display: "flex",
          fontSize: 26,
          letterSpacing: "0.08em",
        }}
      >
        QVET
      </div>
      <div
        style={{
          borderTop: "1px solid #60605c",
          display: "flex",
          flexDirection: "column",
          gap: 24,
          paddingTop: 44,
        }}
      >
        <div
          style={{
            display: "flex",
            fontSize: 76,
            letterSpacing: "-0.045em",
            lineHeight: 1,
            maxWidth: 940,
          }}
        >
          Coordinate city traffic as one intelligent network
        </div>
        <div style={{ color: "#aaa9a3", display: "flex", fontSize: 24 }}>
          Radar-powered edge AI with Solana-backed shared network state for
          existing city traffic signals.
        </div>
      </div>
    </div>,
    size,
  );
}
