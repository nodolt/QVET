import type { MetadataRoute } from "next";

import { canonicalSiteUrl } from "@/lib/site-url";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    {
      url: canonicalSiteUrl.href,
      changeFrequency: "monthly",
      priority: 1,
    },
  ];
}
