import Image from "next/image";
import Link from "next/link";

import { autonomyContent } from "@/content/autonomy-content";

export function MobileDemoGate() {
  const content = autonomyContent.demoMobileGate;

  return (
    <main className="autonomy-demo-mobile" id="main-content">
      <Link className="autonomy-demo-mobile__brand" href="/autonomy">
        <Image
          src="/logo-button.svg"
          alt="QVET"
          width={233}
          height={78}
          priority
        />
      </Link>
      <section aria-labelledby="mobile-demo-title">
        <p className="mono-label">{content.eyebrow}</p>
        <h1 id="mobile-demo-title">{content.headline}</h1>
        <p>{content.body}</p>
        <Link className="autonomy-demo-mobile__action" href="/autonomy">
          {content.action}
        </Link>
      </section>
    </main>
  );
}
