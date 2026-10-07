import Image from "next/image";
import Link from "next/link";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";
import { CorridorExplorer } from "./CorridorExplorer";

export function SolanaNetworkLayer() {
  const { networkLayer } = siteContent.quantumVerse;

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
            <div className="solana-network-layer__labels">
              <p className="eyebrow">{networkLayer.eyebrow}</p>
              <p className="mono-label">{networkLayer.depinLabel}</p>
            </div>
          </div>
          <div className="solana-network-layer__statement">
            <h3 id="solana-network-layer-title">{networkLayer.headline}</h3>
            <p>{networkLayer.summary}</p>
          </div>
        </div>

        <div className="solana-network-layer__content">
          <div
            className="solana-network-layer__diagram"
            role="img"
            aria-label={networkLayer.diagram.accessibleLabel}
          >
            <div className="solana-network-layer__nodes" aria-hidden="true">
              <p className="solana-network-layer__node">
                {networkLayer.diagram.nodeA}
              </p>
              <p className="solana-network-layer__local-link">
                <span>{networkLayer.diagram.localLink}</span>
              </p>
              <p className="solana-network-layer__node">
                {networkLayer.diagram.nodeB}
              </p>
            </div>
            <div className="solana-network-layer__shared" aria-hidden="true">
              <span className="mono-label">{networkLayer.diagram.network}</span>
              <strong>{networkLayer.diagram.sharedState}</strong>
            </div>
          </div>

          <dl
            className="solana-network-layer__items"
            aria-label="Solana network functions"
          >
            {networkLayer.items.map((item) => (
              <div key={item.label}>
                <dt className="mono-label">{item.label}</dt>
                <dd>{item.detail}</dd>
              </div>
            ))}
          </dl>
        </div>

        <p className="solana-network-layer__note">{networkLayer.note}</p>
        <div className="solana-network-layer__autonomy-link">
          <div>
            <span className="mono-label solana-network-layer__autonomy-label">
              AUTONOMY PRODUCT TRACK
            </span>
            <p className="solana-network-layer__autonomy-copy">
              Explore 76-81 GHz mobile radar replay, WorldGraph tile
              reconstruction, and Solana USDC escrow settlement.
            </p>
          </div>
          <Link href="/autonomy" className="solana-network-layer__autonomy-cta">
            Launch Autonomy Console &rarr;
          </Link>
        </div>
        <CorridorExplorer />
      </section>
    </Reveal>
  );
}
