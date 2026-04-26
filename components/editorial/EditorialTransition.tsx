import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function EditorialTransition() {
  const { editorial } = siteContent;

  return (
    <section
      className="editorial-transition section-shell"
      id="technology"
      aria-labelledby="technology-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{editorial.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          03 / 10
        </p>
      </div>

      <div className="editorial-transition__statement editorial-grid">
        <div className="editorial-transition__headline">
          <Reveal variant="heading">
            <h2 id="technology-title">{editorial.statement}</h2>
          </Reveal>
          <Reveal className="editorial-transition__body" delay={0.06}>
            <p>{editorial.primary}</p>
            <p className="editorial-transition__consequence">
              {editorial.impact}
            </p>
          </Reveal>
        </div>

        <Reveal className="editorial-transition__failures" delay={0.08}>
          <dl aria-label="Why current traffic systems fall short">
            {editorial.failureModes.map((mode, index) => (
              <div key={mode.label}>
                <dt>
                  <span className="mono-label">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <strong>{mode.label}</strong>
                </dt>
                <dd>{mode.detail}</dd>
              </div>
            ))}
          </dl>
        </Reveal>
      </div>

      <Reveal className="editorial-transition__impact" variant="heading">
        <p>{editorial.supporting}</p>
      </Reveal>

      <Reveal delay={0.04}>
        <dl className="problem-stats" aria-label="Problem evidence">
          {editorial.stats.map((stat) => (
            <div key={stat.label}>
              <dt>
                <span className="proof-row__value">{stat.value}</span>
                <span className="proof-row__label">{stat.label}</span>
              </dt>
              <dd>{stat.source}</dd>
            </div>
          ))}
        </dl>
        <dl
          className="problem-economic"
          aria-label="Economic cost of congestion"
        >
          <div>
            <dt>
              <span className="proof-row__value">
                {editorial.economicCost.value}
              </span>
              <span className="proof-row__label">
                {editorial.economicCost.label}
              </span>
            </dt>
            <dd>{editorial.economicCost.source}</dd>
          </div>
        </dl>
      </Reveal>
    </section>
  );
}
