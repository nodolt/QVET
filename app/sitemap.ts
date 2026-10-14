import type { MetadataRoute } from "next";

import { canonicalSiteUrl } from "@/lib/site-url";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    {
      url: canonicalSiteUrl.href,
      changeFrequency: "monthly",
      priority: 1,
    },
    {
      url: new URL("/autonomy", canonicalSiteUrl).href,
      changeFrequency: "monthly",
      priority: 0.9,
    },
  ];
}
