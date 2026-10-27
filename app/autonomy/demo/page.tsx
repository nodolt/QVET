import type { Metadata } from "next";

import { AutonomyDemo } from "@/components/autonomy/demo/AutonomyDemo";

export const metadata: Metadata = {
  title: "QVET Autonomy Operational Demo",
  description:
    "Replay a deterministic mobile radar session through WorldGraph reconstruction, mapping rewards, and Solana marketplace settlement.",
  robots: {
    index: false,
    follow: false,
  },
};

export default function AutonomyDemoPage() {
  return <AutonomyDemo />;
}
