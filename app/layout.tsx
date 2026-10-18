import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Instrument_Sans } from "next/font/google";
import type { ReactNode } from "react";

import { MediaDeterrence } from "@/components/shared/MediaDeterrence";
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
  },
};

export const viewport: Viewport = {
  colorScheme: "dark",
  themeColor: "#050505",
  width: "device-width",
  initialScale: 1,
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
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <MediaDeterrence />
        {children}
      </body>
    </html>
  );
}
