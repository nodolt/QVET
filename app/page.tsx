import { BusinessModelSection } from "@/components/business/BusinessModelSection";
import { CommercialProofSection } from "@/components/commercial/CommercialProofSection";
import { ContactFooter } from "@/components/contact/ContactFooter";
import { DifferenceSection } from "@/components/difference/DifferenceSection";
import { EditorialTransition } from "@/components/editorial/EditorialTransition";
import { Hero } from "@/components/hero/Hero";
import { Navigation } from "@/components/navigation/Navigation";
import { NavBrandLogo } from "@/components/navigation/NavBrandLogo";
import { ProductStatusSection } from "@/components/product-status/ProductStatusSection";
import { ImpactProof } from "@/components/proof/ImpactProof";
import { QuantumVerseSection } from "@/components/quantum-verse/QuantumVerseSection";
import { RevealController } from "@/components/shared/RevealController";
import { ViewportDepth } from "@/components/shared/ViewportDepth";
import { SystemOverviewSection } from "@/components/system/SystemOverviewSection";

export default function Home() {
  return (
    <>
      <Navigation brandLogo={<NavBrandLogo />} />
      <RevealController />
      <main id="main-content">
        <Hero />
        <CommercialProofSection />
        <EditorialTransition />
        <SystemOverviewSection />
        <QuantumVerseSection />
        <ProductStatusSection />
        <ImpactProof />
        <DifferenceSection />
        <BusinessModelSection />
      </main>
      <ContactFooter />
      <ViewportDepth />
    </>
  );
}
