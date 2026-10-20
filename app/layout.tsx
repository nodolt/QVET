import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Instrument_Sans } from "next/font/google";
import type { ReactNode } from "react";

import { MediaDeterrence } from "@/components/shared/MediaDeterrence";
import { StructuredData } from "@/components/shared/StructuredData";
import { siteContent } from "@/content/site-content";
import {
  canonicalSiteUrl,
  getRuntimeSiteUrl,
  isSearchIndexableDeployment,
} from "@/lib/site-url";

import "./globals.css";

const instrumentSans = Instrument_Sans({
  variable: "--font-sans",
  subsets: ["latin"],
  display: "swap",
});

const ibmPlexMono = IBM_Plex_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
  display: "swap",
});

const runtimeSiteUrl = getRuntimeSiteUrl();
const isIndexable = isSearchIndexableDeployment();

export const metadata: Metadata = {
  metadataBase: runtimeSiteUrl,
  title: siteContent.metadata.title,
  description: siteContent.metadata.description,
  keywords: [...siteContent.metadata.keywords],
  alternates: {
    canonical: canonicalSiteUrl,
  },
  openGraph: {
    type: "website",
    url: canonicalSiteUrl,
    siteName: "QVET",
    title: siteContent.metadata.title,
    description: siteContent.metadata.description,
    images: [
      {
        url: new URL("/opengraph-image", runtimeSiteUrl),
        width: 1200,
        height: 630,
        alt: "QVET, environmental intelligence for the physical world",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: siteContent.metadata.title,
    description: siteContent.metadata.description,
    images: [new URL("/opengraph-image", runtimeSiteUrl)],
  },
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "QVET.AI",
  },
  robots: {
    index: isIndexable,
    follow: isIndexable,
    googleBot: {
      index: isIndexable,
      follow: isIndexable,
      "max-image-preview": "large",
      "max-snippet": -1,
      "max-video-preview": -1,
    },
  },
};

export const viewport: Viewport = {
  colorScheme: "dark",
  themeColor: "#050505",
  width: "device-width",
  initialScale: 1,
};

const organizationJsonLd = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": new URL("/#organization", canonicalSiteUrl).href,
      name: "QVET",
      url: canonicalSiteUrl.href,
      logo: new URL("/web-app-manifest-512x512.png", canonicalSiteUrl).href,
      description: siteContent.metadata.description,
      sameAs: [siteContent.contact.linkedin],
      knowsAbout: [
        "Environmental intelligence",
        "Physical AI",
        "Autonomous mobility",
        "Traffic intelligence",
        "WorldGraph",
      ],
    },
    {
      "@type": "WebSite",
      "@id": new URL("/#website", canonicalSiteUrl).href,
      name: "QVET",
      url: canonicalSiteUrl.href,
      description: siteContent.metadata.description,
      publisher: {
        "@id": new URL("/#organization", canonicalSiteUrl).href,
      },
      inLanguage: "en",
    },
  ],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      className={`${instrumentSans.variable} ${ibmPlexMono.variable}`}
      data-scroll-behavior="smooth"
      suppressHydrationWarning
    >
      <body>
        <StructuredData data={organizationJsonLd} />
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <MediaDeterrence />
        {children}
      </body>
    </html>
  );
}
