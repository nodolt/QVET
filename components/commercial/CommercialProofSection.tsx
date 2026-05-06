import Image from "next/image";
import type { CSSProperties } from "react";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function CommercialProofSection() {
  const { commercialProof } = siteContent;

  return (
    <section
      className="commercial-proof section-shell"
      id="commercial-proof"
      aria-labelledby="commercial-proof-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{commercialProof.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          02 / 10
        </p>
      </div>

      <div className="commercial-proof__intro editorial-grid">
        <Reveal className="commercial-proof__heading" variant="heading">
          <h2 id="commercial-proof-title">{commercialProof.headline}</h2>
        </Reveal>
        <Reveal className="commercial-proof__body" delay={0.06}>
          <p>{commercialProof.body}</p>
        </Reveal>
      </div>

      <Reveal>
        <dl
          className="proof-row commercial-proof__metrics"
          aria-label="Commercial proof figures"
        >
          {commercialProof.metrics.map((metric) => (
            <div key={metric.label}>
              <dt>
                <span className="proof-row__value">{metric.value}</span>
                <span className="proof-row__label">{metric.label}</span>
              </dt>
            </div>
          ))}
        </dl>
      </Reveal>

      <Reveal variant="media">
        <div className="commercial-proof__groups">
          {commercialProof.groups.map((group) => (
            <div className="commercial-proof__group" key={group.label}>
              <p className="commercial-proof__group-label mono-label">
                {group.label}
              </p>
              <ul
                className="commercial-proof__logos"
                style={{ "--logo-count": group.logos.length } as CSSProperties}
              >
                {group.logos.map((logo) => (
                  <li key={logo.name}>
                    <span className="commercial-proof__logo-frame">
                      <Image
                        className="commercial-proof__logo"
                        src={logo.src}
                        alt={`${logo.name} logo`}
                        width={logo.width}
                        height={logo.height}
                        sizes="160px"
                        loading="lazy"
                        decoding="async"
                      />
                    </span>
                    <span className="commercial-proof__name">{logo.name}</span>
                    <span className="commercial-proof__role">{logo.role}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Reveal>
    </section>
  );
}
