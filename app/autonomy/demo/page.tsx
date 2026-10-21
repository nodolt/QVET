import type { Metadata } from "next";
import { headers } from "next/headers";
import { userAgentFromString } from "next/server";

import { MobileDemoGate } from "@/components/autonomy/demo/MobileDemoGate";

export const metadata: Metadata = {
  title: "QVET Autonomy Operational Demo",
  description:
    "Replay a deterministic mobile radar session through WorldGraph reconstruction, mapping rewards, and Solana marketplace settlement.",
  robots: {
    index: false,
    follow: false,
  },
};

export default async function AutonomyDemoPage() {
  const userAgent = (await headers()).get("user-agent") ?? undefined;
  const isMobilePhone = userAgentFromString(userAgent).device.type === "mobile";

  if (isMobilePhone) return <MobileDemoGate />;

  const { AutonomyDemo } =
    await import("@/components/autonomy/demo/AutonomyDemo");
  return <AutonomyDemo />;
}
