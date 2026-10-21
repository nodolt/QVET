import type { Metadata } from "next";

import { AutonomyCaptureSection } from "@/components/autonomy/AutonomyCaptureSection";
import { AutonomyCredentials } from "@/components/autonomy/AutonomyCredentials";
import { AutonomyHero } from "@/components/autonomy/AutonomyHero";
import { AutonomyMarketplaceSection } from "@/components/autonomy/AutonomyMarketplaceSection";
import { AutonomyNavigation } from "@/components/autonomy/AutonomyNavigation";
import { AutonomyProductStory } from "@/components/autonomy/AutonomyProductStory";
import { AutonomyStatusDisclaimer } from "@/components/autonomy/AutonomyStatusDisclaimer";
import { autonomyContent } from "@/content/autonomy-content";

export const metadata: Metadata = {
  title: autonomyContent.metadata.title,
  description: autonomyContent.metadata.description,
  alternates: { canonical: "/autonomy" },
  openGraph: {
    type: "website",
    title: autonomyContent.metadata.title,
    description: autonomyContent.metadata.description,
    url: "/autonomy",
    siteName: "QVET",
    images: [
      {
        url: "/opengraph-image",
        width: 1200,
        height: 630,
        alt: "QVET Autonomy environment intelligence",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: autonomyContent.metadata.title,
    description: autonomyContent.metadata.description,
    images: ["/opengraph-image"],
  },
};

export default function AutonomyPage() {
  return (
    <div className="autonomy-marketing">
      <AutonomyNavigation />
      <main id="main-content">
        <AutonomyHero />
        <AutonomyCredentials />
        <AutonomyCaptureSection />
        <AutonomyProductStory />
        <AutonomyMarketplaceSection />
      </main>
      <AutonomyStatusDisclaimer />
    </div>
  );
}
