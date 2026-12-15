import { AutonomyCaptureSection } from "@/components/autonomy/AutonomyCaptureSection";
import { AutonomyCredentials } from "@/components/autonomy/AutonomyCredentials";
import { AutonomyHero } from "@/components/autonomy/AutonomyHero";
import { AutonomyMarketplaceSection } from "@/components/autonomy/AutonomyMarketplaceSection";
import { AutonomyNavigation } from "@/components/autonomy/AutonomyNavigation";
import { AutonomyProductStory } from "@/components/autonomy/AutonomyProductStory";
import { AutonomyStatusDisclaimer } from "@/components/autonomy/AutonomyStatusDisclaimer";
import { autonomyContent } from "@/content/autonomy-content";
import { pageMetadata } from "@/lib/site-metadata";

export const metadata = pageMetadata("/autonomy", autonomyContent.metadata);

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
