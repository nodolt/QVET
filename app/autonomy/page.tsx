import type { Metadata } from "next";

import { AutonomyHero } from "@/components/autonomy/AutonomyHero";
import { AutonomyNavigation } from "@/components/autonomy/AutonomyNavigation";
import { AutonomyStatusDisclaimer } from "@/components/autonomy/AutonomyStatusDisclaimer";
import { BehaviorInspector } from "@/components/autonomy/BehaviorInspector";
import { FreshnessCoverageMap } from "@/components/autonomy/FreshnessCoverageMap";
import { MissionsAndRewardsPanel } from "@/components/autonomy/MissionsAndRewardsPanel";
import { SolanaSettlementConsole } from "@/components/autonomy/SolanaSettlementConsole";
import { VehicleRadarVisualizer } from "@/components/autonomy/VehicleRadarVisualizer";
import { WorldTileInspector } from "@/components/autonomy/WorldTileInspector";

export const metadata: Metadata = {
  title: "QVET Autonomy: Decentralized Environment-Intelligence Network",
  description:
    "Explore QVET's 76-81 GHz mobile radar perception, WorldGraph tile reconstruction, kinematic behavior extraction, and Solana USDC marketplace settlement console.",
};

export default function AutonomyPage() {
  return (
    <div className="autonomy-layout">
      <AutonomyNavigation />
      <main id="main-content" className="autonomy-content">
        <AutonomyHero />
        <VehicleRadarVisualizer />
        <WorldTileInspector />
        <BehaviorInspector />
        <FreshnessCoverageMap />
        <MissionsAndRewardsPanel />
        <SolanaSettlementConsole />
      </main>
      <AutonomyStatusDisclaimer />
    </div>
  );
}
