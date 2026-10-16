import Link from "next/link";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function DifferenceSection() {
  const { difference } = siteContent;

  return (
    <section
      className="difference-section section-shell"
      id="difference"
      aria-labelledby="difference-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{difference.eyebrow}</p>
      </div>

      <div className="difference-section__intro editorial-grid">
        <Reveal className="difference-section__heading" variant="heading">
          <h2 id="difference-title">{difference.headline}</h2>
        </Reveal>
        <Reveal className="difference-section__body" delay={0.06}>
          <p>{difference.body}</p>
        </Reveal>
      </div>

      <Reveal variant="media">
        <ol className="platform-chain" aria-label="QVET intelligence path">
          {difference.stages.map((stage, index) => (
            <li key={stage.label}>
              <span className="mono-label">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h3>{stage.label}</h3>
              <p>{stage.detail}</p>
            </li>
          ))}
        </ol>
      </Reveal>

      <Reveal className="platform-outcomes" delay={0.04}>
        <p className="eyebrow">Application outputs</p>
        <dl>
          {difference.outcomes.map((outcome) => (
            <div key={outcome.context}>
              <dt>{outcome.context}</dt>
              <dd>{outcome.output}</dd>
              {outcome.route ? (
                <Link href={outcome.route}>View this application</Link>
              ) : null}
            </div>
          ))}
        </dl>
      </Reveal>
    </section>
  );
}
