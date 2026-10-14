import { siteContent } from "@/content/site-content";

import { DesignTargets } from "../qvet-node/DesignTargets";
import { QvetNodeExperience } from "../qvet-node/QvetNodeExperience";
import { Reveal } from "../shared/Reveal";

export function SystemOverviewSection() {
  const { systemOverview } = siteContent;

  return (
    <section
      className="system-overview section-shell"
      id="system-overview"
      aria-labelledby="system-overview-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{systemOverview.eyebrow}</p>
        <p className="mono-label" aria-hidden="true">
          04 / 10
        </p>
      </div>

      <div className="system-overview__composition editorial-grid">
        <div className="system-overview__copy">
          <Reveal variant="heading">
            <h2 id="system-overview-title">{systemOverview.headline}</h2>
          </Reveal>
          <Reveal className="system-overview__body" delay={0.06}>
            <p>{systemOverview.body}</p>
          </Reveal>

          <dl className="system-overview__platforms">
            {systemOverview.platforms.map((platform) => (
              <div key={platform.label}>
                <dt>{platform.label}</dt>
                <dd>{platform.detail}</dd>
              </div>
            ))}
          </dl>
        </div>

        <Reveal className="system-overview__stage" variant="media">
          <QvetNodeExperience />
        </Reveal>
      </div>

      <Reveal>
        <DesignTargets
          label={siteContent.productStatus.targetsLabel}
          specs={siteContent.productStatus.specs}
        />
      </Reveal>
    </section>
  );
}
