import Image from "next/image";
import Link from "next/link";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";
import { DecisionVideoStack } from "./DecisionVideoStack";

export function QuantumVerseSection() {
  const { quantumVerse } = siteContent;

  return (
    <section
      className="system-section section-shell"
      id="quantum-verse"
      aria-labelledby="system-title"
    >
      <div className="screen">
        <div className="section-rule">
          <p className="eyebrow">{quantumVerse.eyebrow}</p>
        </div>

        <div className="section-split">
          <Reveal className="system-section__heading" variant="heading">
            <h2 id="system-title">{quantumVerse.headline}</h2>
          </Reveal>
          <Reveal className="system-section__detail section-lead" delay={0.06}>
            <p>{quantumVerse.body}</p>
          </Reveal>
        </div>

        <div className="intelligence-spread">
          <Reveal className="intelligence-spread__modes">
            <dl className="ruled-grid">
              {quantumVerse.modes.map((mode, index) => (
                <div key={mode.label}>
                  <dt>
                    <span className="mono-label">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {mode.label}
                  </dt>
                  <dd>{mode.detail}</dd>
                </div>
              ))}
            </dl>
          </Reveal>

          <Reveal className="marketplace-flow" delay={0.06} variant="media">
            <div className="marketplace-flow__copy">
              <div className="marketplace-flow__head">
                <Image
                  src="/solana-logo-mark.svg"
                  alt=""
                  width={42}
                  height={36}
                  aria-hidden="true"
                />
                <p className="eyebrow">{quantumVerse.marketplace.eyebrow}</p>
              </div>
              <h3>{quantumVerse.marketplace.headline}</h3>
              <p className="marketplace-flow__body">
                {quantumVerse.marketplace.body}
              </p>
            </div>
            <div className="marketplace-flow__steps">
              <ol aria-label="Solana mapping mission payment flow">
                {quantumVerse.marketplace.flow.map((step, index) => (
                  <li key={step}>
                    <span className="mono-label">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {step}
                  </li>
                ))}
              </ol>
              <p className="marketplace-flow__note">
                {quantumVerse.marketplace.note}
              </p>
            </div>
            <Link href="/autonomy" className="marketplace-flow__link">
              Explore the autonomy application
            </Link>
          </Reveal>
        </div>
      </div>

      <div className="quantum-evidence screen">
        <Reveal className="quantum-evidence__copy" variant="heading">
          <p className="eyebrow">First application, discontinued</p>
          <h3>Coordinated traffic state.</h3>
        </Reveal>
        <Reveal
          className="quantum-evidence__media"
          delay={0.05}
          variant="media"
        >
          <DecisionVideoStack />
        </Reveal>
      </div>
    </section>
  );
}
