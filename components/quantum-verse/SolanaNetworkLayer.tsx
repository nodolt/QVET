import Image from "next/image";
import Link from "next/link";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function SolanaNetworkLayer() {
  const { marketplace } = siteContent.quantumVerse;

  return (
    <Reveal className="solana-network-layer">
      <section
        className="solana-network-layer__panel"
        aria-labelledby="solana-network-layer-title"
      >
        <div className="solana-network-layer__header">
          <div className="solana-network-layer__identity">
            <Image
              className="solana-network-layer__mark"
              src="/solana-logo-mark.svg"
              alt=""
              width={101}
              height={88}
              aria-hidden="true"
            />
            <p className="eyebrow">{marketplace.eyebrow}</p>
          </div>
          <div className="solana-network-layer__statement">
            <h3 id="solana-network-layer-title">{marketplace.headline}</h3>
            <p>{marketplace.body}</p>
          </div>
        </div>

        <ol className="system-stages" aria-label="Mapping mission payment flow">
          {marketplace.flow.map((step, index) => (
            <li key={step}>
              <span className="mono-label">
                {String(index + 1).padStart(2, "0")}
              </span>
              <strong>{step}</strong>
            </li>
          ))}
        </ol>

        <p className="solana-network-layer__note">{marketplace.note}</p>
        <div className="solana-network-layer__autonomy-link">
          <p>See the data and settlement flow in the autonomy product track.</p>
          <Link href="/autonomy" className="solana-network-layer__autonomy-cta">
            Explore autonomous mobility
          </Link>
        </div>
      </section>
    </Reveal>
  );
}
