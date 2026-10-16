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
    title: autonomyContent.metadata.title,
    description: autonomyContent.metadata.description,
    url: "/autonomy",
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
