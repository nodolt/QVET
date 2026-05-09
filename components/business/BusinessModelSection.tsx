import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function BusinessModelSection() {
  const { businessModel } = siteContent;

  return (
    <section
      className="business-model section-shell"
      id="business-model"
      aria-labelledby="business-model-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{businessModel.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          09 / 10
        </p>
      </div>

      <div className="business-model__intro editorial-grid">
        <Reveal className="business-model__heading" variant="heading">
          <h2 id="business-model-title">{businessModel.headline}</h2>
        </Reveal>
        <Reveal className="business-model__body" delay={0.06}>
          <p>{businessModel.body}</p>
        </Reveal>
      </div>

      <Reveal variant="media">
        <ol
          className="business-model__stages"
          aria-label="Deployment progression"
        >
          {businessModel.stages.map((stage, index) => (
            <li key={stage.label}>
              <span className="mono-label">
                {String(index + 1).padStart(2, "0")}
              </span>
              <strong>{stage.label}</strong>
              <span className="business-model__scale">{stage.scale}</span>
              <span className="business-model__detail">{stage.detail}</span>
            </li>
          ))}
        </ol>
      </Reveal>

      <Reveal className="business-model__channel" delay={0.04}>
        <p>{businessModel.channel}</p>
      </Reveal>

      <Reveal className="impact-targets-block" delay={0.04}>
        <p className="eyebrow">{businessModel.targetsLabel}</p>
        <dl className="impact-targets" aria-label="Deployment target outcomes">
          {businessModel.targets.map((target) => (
            <div key={target.label}>
              <dt>{target.value}</dt>
              <dd>{target.label}</dd>
            </div>
          ))}
        </dl>
      </Reveal>
    </section>
  );
}
