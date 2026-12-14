import type { Metadata, ResolvingMetadata } from "next";

import { AutonomyCaptureSection } from "@/components/autonomy/AutonomyCaptureSection";
import { AutonomyCredentials } from "@/components/autonomy/AutonomyCredentials";
import { AutonomyHero } from "@/components/autonomy/AutonomyHero";
import { AutonomyMarketplaceSection } from "@/components/autonomy/AutonomyMarketplaceSection";
import { AutonomyNavigation } from "@/components/autonomy/AutonomyNavigation";
import { AutonomyProductStory } from "@/components/autonomy/AutonomyProductStory";
import { AutonomyStatusDisclaimer } from "@/components/autonomy/AutonomyStatusDisclaimer";
import { autonomyContent } from "@/content/autonomy-content";

export async function generateMetadata(
  _props: unknown,
  parent: ResolvingMetadata,
): Promise<Metadata> {
  const { title, description } = autonomyContent.metadata;
  const images = (await parent).openGraph?.images;

  return {
    title,
    description,
    alternates: { canonical: "/autonomy" },
    openGraph: {
      type: "website",
      title,
      description,
      url: "/autonomy",
      siteName: "QVET",
      images,
    },
    twitter: { card: "summary_large_image", title, description },
  };
}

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
