import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  images: {
    formats: ["image/avif", "image/webp"],
  },
  poweredByHeader: false,
  reactStrictMode: true,
  async headers() {
    const mediaDeterrenceHeaders = [
      {
        key: "Cross-Origin-Resource-Policy",
        value: "same-origin",
      },
      {
        key: "X-Robots-Tag",
        value: "noindex, noimageindex, noarchive",
      },
    ];
    const immutableAssetHeaders = [
      {
        key: "Cache-Control",
        value: "public, max-age=31536000, immutable",
      },
      ...mediaDeterrenceHeaders,
    ];

    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          {
            key: "Referrer-Policy",
            value: "strict-origin-when-cross-origin",
          },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          { key: "X-DNS-Prefetch-Control", value: "off" },
        ],
      },
      {
        source: "/qvet-node-desktop-v1.glb",
        headers: immutableAssetHeaders,
      },
      {
        source: "/qvet-node-mobile-v1.glb",
        headers: immutableAssetHeaders,
      },
      {
        source: "/qvet-node-poster-v1.webp",
        headers: immutableAssetHeaders,
      },
      {
        source: "/solana-logo-mark.svg",
        headers: immutableAssetHeaders,
      },
      {
        source: "/media/:path*",
        headers: immutableAssetHeaders,
      },
      {
        source: "/corridor-poster-v1.webp",
        headers: immutableAssetHeaders,
      },
      ...[
        "/hero-section-video-desktop-v1.mp4",
        "/hero-section-video-mobile-v1.mp4",
        "/corridor-v2.mp4",
        "/quantum-decision-queue-v1.mp4",
        "/quantum-decision-lanes-v1.mp4",
        "/quantum-decision-queue-v1.webp",
        "/quantum-decision-lanes-v1.webp",
        "/without-qvet-desktop-v1.avif",
        "/without-qvet-desktop-v1.webp",
        "/without-qvet-tablet-mobile-v1.avif",
        "/without-qvet-tablet-mobile-v1.webp",
        "/with-qvet-desktop-v1.avif",
        "/with-qvet-desktop-v1.webp",
        "/with-qvet-tablet-mobile-v1.avif",
        "/with-qvet-tablet-mobile-v1.webp",
      ].map((source) => ({ source, headers: immutableAssetHeaders })),
      {
        source: "/hero-section-video-3.mp4",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=3600, stale-while-revalidate=86400",
          },
        ],
      },
      {
        source: "/corridor.mp4",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=3600, stale-while-revalidate=86400",
          },
        ],
      },
      {
        source: "/Video-1.mp4",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=3600, stale-while-revalidate=86400",
          },
        ],
      },
      {
        source: "/Video-2.mp4",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=3600, stale-while-revalidate=86400",
          },
        ],
      },
      {
        source: "/hero-section-poster.webp",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
          ...mediaDeterrenceHeaders,
        ],
      },
      {
        source: "/Prototype-visualization-image.png",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
          ...mediaDeterrenceHeaders,
        ],
      },
      {
        source: "/web-app-manifest-:size.png",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      },
      ...[
        "/Delta.png",
        "/AzRy.png",
        "/Tbilisi-city-hall.png",
        "/Balcom-Group.png",
        "/sergek-group.png",
        "/Qaztech.png",
        "/Center-for-Management-Technologies-of-Yerevan-City.png",
      ].map((source) => ({
        source,
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      })),
      {
        source: "/logo-button.svg",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=3600, stale-while-revalidate=86400",
          },
        ],
      },
      {
        source: "/without-qvet-desktop.jpg",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      },
      {
        source: "/without-qvet-tablet-mobile.jpg",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      },
      {
        source: "/with-qvet-desktop.jpg",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      },
      {
        source: "/with-qvet-tablet-mobile.jpg",
        headers: [
          {
            key: "Cache-Control",
            value: "public, max-age=86400, stale-while-revalidate=604800",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
