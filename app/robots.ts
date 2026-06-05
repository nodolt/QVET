import type { MetadataRoute } from "next";

import { canonicalSiteUrl, isSearchIndexableDeployment } from "@/lib/site-url";

export default function robots(): MetadataRoute.Robots {
  const isIndexable = isSearchIndexableDeployment();

  return {
    rules: {
      userAgent: "*",
      ...(isIndexable ? { allow: "/" } : { disallow: "/" }),
    },
    sitemap: new URL("/sitemap.xml", canonicalSiteUrl).href,
    host: canonicalSiteUrl.href,
  };
}
