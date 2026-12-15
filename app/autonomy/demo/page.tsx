import type { Metadata } from "next";

import { AutonomyDemo } from "@/components/autonomy/demo/AutonomyDemo";
import { autonomyContent } from "@/content/autonomy-content";
import { pageMetadata } from "@/lib/site-metadata";

export const metadata: Metadata = {
  ...pageMetadata("/autonomy/demo", autonomyContent.demoMetadata),
  robots: {
    index: false,
    follow: false,
  },
};

export default function AutonomyDemoPage() {
  return <AutonomyDemo />;
}
