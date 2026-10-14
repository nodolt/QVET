import Image from "next/image";
import Link from "next/link";

import { autonomyContent } from "@/content/autonomy-content";

const settlementSteps = [
  "Customer defines target cells",
  "USDC budget enters campaign escrow",
  "Contributor covers requested cells",
  "Accepted reward settles once",
] as const;

export function AutonomyMarketplaceSection() {
  const { marketplace } = autonomyContent;

  return (
    <section
      className="autonomy-marketing-section autonomy-marketing-marketplace"
      id="marketplace"
      aria-labelledby="autonomy-marketplace-title"
    >
      <div className="autonomy-marketing-marketplace__copy">
        <div className="autonomy-marketing-marketplace__label">
          <Image
            src="/solana-logo-mark.svg"
            alt=""
            width={42}
            height={36}
            aria-hidden="true"
          />
          <p className="eyebrow">{marketplace.eyebrow}</p>
        </div>
        <h2 id="autonomy-marketplace-title">{marketplace.headline}</h2>
        <p>{marketplace.body}</p>
        <p className="autonomy-marketing-marketplace__note">
          {marketplace.note}
        </p>
        <Link href="/autonomy/demo">Explore the technical prototype</Link>
      </div>

      <ol aria-label="Mapping mission settlement flow">
        {settlementSteps.map((step, index) => (
          <li key={step}>
            <span className="mono-label">
              {String(index + 1).padStart(2, "0")}
            </span>
            <p>{step}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
