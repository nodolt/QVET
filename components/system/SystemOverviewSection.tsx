import { siteContent } from "@/content/site-content";

import { QvetNodeExperience } from "../qvet-node/QvetNodeExperience";
import { NodeHardwareDiagnostics } from "../qvet-node/NodeHardwareDiagnostics";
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

          <ol className="system-overview__steps" aria-label="How QVET works">
            {systemOverview.steps.map((step, index) => (
              <Reveal as="li" key={step.label} delay={index * 0.025}>
                <span className="mono-label">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <strong>{step.label}</strong>
                <span>{step.detail}</span>
              </Reveal>
            ))}
          </ol>

          <Reveal className="system-overview__note" delay={0.08}>
            <p>{systemOverview.controllerNote}</p>
          </Reveal>
        </div>

        <Reveal className="system-overview__stage" variant="media">
          <QvetNodeExperience />
          <NodeHardwareDiagnostics />
        </Reveal>
      </div>

      <Reveal>
        <dl className="node-architecture">
          {systemOverview.architecture.map((item) => (
            <div key={item.index}>
              <dt>
                <span className="mono-label">{item.index}</span>
                <strong>{item.label}</strong>
              </dt>
              <dd>{item.detail}</dd>
            </div>
          ))}
        </dl>
      </Reveal>
    </section>
  );
}
