import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";
import { ImpactMapFigure, impactMapAssets } from "./ImpactMapFigure";

export function ImpactProof() {
  const { benchmark } = siteContent;

  return (
    <section
      className="impact-proof section-shell"
      id="benchmark"
      aria-labelledby="benchmark-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{benchmark.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          07 / 10
        </p>
      </div>

      <div className="impact-proof__composition editorial-grid">
        <div className="impact-proof__copy">
          <Reveal className="impact-proof__heading" variant="heading">
            <h2 id="benchmark-title">{benchmark.headline}</h2>
          </Reveal>
          <Reveal className="impact-proof__body" delay={0.06}>
            <p>{benchmark.body}</p>
          </Reveal>

          <Reveal className="impact-proof__variables" delay={0.08}>
            <ul aria-label="Benchmark variables">
              {benchmark.variables.map((variable, index) => (
                <li
                  key={variable}
                  data-changed={
                    index === benchmark.variables.length - 1 || undefined
                  }
                >
                  {variable}
                </li>
              ))}
            </ul>
          </Reveal>

          <Reveal className="impact-proof__support" delay={0.1}>
            <details className="impact-proof__method">
              <summary>
                <span>{benchmark.methodology.title}</span>
                <span
                  className="impact-proof__method-hint"
                  aria-hidden="true"
                />
              </summary>
              <p>{benchmark.methodology.body}</p>
            </details>
          </Reveal>
        </div>

        <Reveal className="impact-proof__media" delay={0.08} variant="media">
          <div className="impact-proof__map-compare">
            <ImpactMapFigure
              alt={benchmark.maps.without.alt}
              assets={impactMapAssets.without}
              captionId="impact-map-without-label"
              label={benchmark.maps.without.label}
              detail={benchmark.maps.without.detail}
            />
            <ImpactMapFigure
              alt={benchmark.maps.with.alt}
              assets={impactMapAssets.with}
              captionId="impact-map-with-label"
              label={benchmark.maps.with.label}
              detail={benchmark.maps.with.detail}
            />
          </div>

          <div className="impact-proof__result">
            <p className="impact-proof__result-value">
              <span>{benchmark.result.value}</span> {benchmark.result.label}
            </p>
            <p className="impact-proof__result-detail">
              {benchmark.result.detail}
            </p>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
