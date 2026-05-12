import Image from "next/image";

import { siteContent } from "@/content/site-content";

import { CorridorMedia } from "../quantum-verse/CorridorMedia";
import { DesignTargets } from "../qvet-node/DesignTargets";
import { Reveal } from "../shared/Reveal";
import { TechnologyReadiness } from "./TechnologyReadiness";

export function ProductStatusSection() {
  const { productStatus } = siteContent;

  return (
    <section
      className="product-status section-shell"
      id="product-status"
      aria-labelledby="product-status-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{productStatus.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          06 / 10
        </p>
      </div>

      <Reveal className="product-status__heading" variant="heading">
        <h2 id="product-status-title">{productStatus.headline}</h2>
        <p className="product-status__readiness-kicker">
          {productStatus.readinessKicker}
        </p>
      </Reveal>

      <Reveal delay={0.03}>
        <TechnologyReadiness />
      </Reveal>

      <div className="product-status__prototype">
        <div className="product-status__prototype-intro editorial-grid">
          <Reveal
            className="product-status__prototype-heading"
            variant="heading"
          >
            <h3>{productStatus.prototype.headline}</h3>
          </Reveal>
          <Reveal className="product-status__prototype-body" delay={0.06}>
            <p>{productStatus.prototype.body}</p>
          </Reveal>
        </div>

        <Reveal className="prototype-media-pair" variant="media">
          <div className="prototype-media-pair__item">
            <CorridorMedia />
          </div>
          <div className="prototype-media-pair__item prototype-media-pair__image">
            <Image
              src="/Prototype-visualization-image.png"
              alt={productStatus.prototype.imageAlt}
              fill
              sizes="(max-width: 640px) calc(100vw - 2rem), 41vw"
              loading="lazy"
              decoding="async"
            />
          </div>
        </Reveal>

        <ol className="system-stages" aria-label="Sensing to decision sequence">
          {productStatus.prototype.stages.map((stage, index) => (
            <Reveal
              as="li"
              key={stage.index}
              delay={Math.min(index * 0.025, 0.1)}
            >
              <span className="mono-label">{stage.index}</span>
              <strong>{stage.label}</strong>
            </Reveal>
          ))}
        </ol>
      </div>

      <Reveal delay={0.05}>
        <DesignTargets
          label={productStatus.targetsLabel}
          specs={productStatus.specs}
        />
      </Reveal>
    </section>
  );
}
