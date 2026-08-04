import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";
import { DecisionVideoStack } from "./DecisionVideoStack";
import { CityMeshVisualizer } from "./CityMeshVisualizer";
import { SolanaNetworkLayer } from "./SolanaNetworkLayer";

export function QuantumVerseSection() {
  const { quantumVerse } = siteContent;

  return (
    <section
      className="system-section section-shell"
      id="quantum-verse"
      aria-labelledby="system-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{quantumVerse.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          05 / 10
        </p>
      </div>

      <div className="system-section__intro editorial-grid">
        <Reveal className="system-section__heading" variant="heading">
          <h2 id="system-title">{quantumVerse.headline}</h2>
        </Reveal>
        <Reveal className="system-section__detail" delay={0.06}>
          <p>{quantumVerse.body}</p>
        </Reveal>
      </div>

      <SolanaNetworkLayer />

      <Reveal className="system-section__mesh" variant="media">
        <CityMeshVisualizer />
      </Reveal>

      <div className="system-section__media-band">
        <Reveal className="system-section__media" variant="media">
          <DecisionVideoStack />
        </Reveal>
      </div>

      <ol className="system-stages" aria-label="Quantum Verse decision logic">
        {quantumVerse.logic.map((item, index) => (
          <Reveal as="li" key={item} delay={index * 0.025}>
            <span className="mono-label">
              {String(index + 1).padStart(2, "0")}
            </span>
            <strong>{item}</strong>
          </Reveal>
        ))}
      </ol>
    </section>
  );
}
