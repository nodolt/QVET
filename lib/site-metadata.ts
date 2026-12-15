import type { Metadata } from "next";

import { canonicalSiteUrl } from "@/lib/site-url";

export const shareImage = {
  url: new URL("/share/qvet-autonomy.png", canonicalSiteUrl),
  type: "image/png",
  width: 1200,
  height: 630,
  alt: "QVET",
};

export function pageMetadata(
  path: "/" | "/autonomy" | "/autonomy/demo",
  { title, description }: { title: string; description: string },
): Metadata {
  const url = new URL(path, canonicalSiteUrl);
  const social = { title, description, images: [shareImage] };

  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: { ...social, type: "website", siteName: "QVET", url },
    twitter: { ...social, card: "summary_large_image" },
  };
}
