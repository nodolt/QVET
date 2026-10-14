import Image from "next/image";

import { autonomyContent } from "@/content/autonomy-content";

export function AutonomyProductStory() {
  const { buyers, outputs, workflow } = autonomyContent;

  return (
    <>
      <section
        className="autonomy-marketing-section autonomy-marketing-outputs"
        id="outputs"
        aria-labelledby="autonomy-outputs-title"
      >
        <div className="autonomy-marketing-section__intro">
          <p className="eyebrow">{outputs.eyebrow}</p>
          <h2 id="autonomy-outputs-title">{outputs.headline}</h2>
          <p>{outputs.body}</p>
        </div>

        <div className="autonomy-marketing-outputs__composition">
          <figure className="autonomy-marketing-outputs__visual">
            <Image
              src="/visual-03.jpg"
              alt="Illustrative machine-readable view of street geometry and persistent physical features."
              fill
              sizes="(max-width: 900px) 100vw, 48vw"
            />
            <figcaption className="mono-label">
              Illustrative WorldGraph view
            </figcaption>
          </figure>

          <ol className="autonomy-marketing-list">
            {outputs.items.map((item, index) => (
              <li key={item.label}>
                <span className="mono-label">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div>
                  <h3>{item.label}</h3>
                  <p>{item.detail}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section
        className="autonomy-marketing-section autonomy-marketing-workflow"
        id="workflow"
        aria-labelledby="autonomy-workflow-title"
      >
        <div className="autonomy-marketing-section__intro">
          <p className="eyebrow">{workflow.eyebrow}</p>
          <h2 id="autonomy-workflow-title">{workflow.headline}</h2>
        </div>

        <ol className="autonomy-marketing-workflow__steps">
          {workflow.steps.map((step, index) => (
            <li key={step.label}>
              <span className="mono-label">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h3>{step.label}</h3>
              <p>{step.detail}</p>
            </li>
          ))}
        </ol>

        <div className="autonomy-marketing-workflow__boundary">
          <figure>
            <Image
              src="/visual-02.jpg"
              alt="Illustrative compact radar electronics module."
              fill
              sizes="(max-width: 900px) 100vw, 42vw"
            />
            <figcaption className="mono-label">
              Mobile sensing hardware direction
            </figcaption>
          </figure>
          <div>
            <p className="eyebrow">System boundary</p>
            <h3>Lightweight on the vehicle. Intensive in the cloud.</h3>
            <p>
              The mobile pod handles sensing, timestamps, buffering, and secure
              upload. Spatial reconstruction, behavior extraction, freshness,
              and WorldGraph generation run in QVET Cloud.
            </p>
          </div>
        </div>
      </section>

      <section
        className="autonomy-marketing-section autonomy-marketing-buyers"
        id="customers"
        aria-labelledby="autonomy-buyers-title"
      >
        <div className="autonomy-marketing-buyers__image">
          <Image
            src="/visual-04.jpg"
            alt="Illustrative autonomous delivery robot moving along an urban street."
            fill
            sizes="(max-width: 900px) 100vw, 40vw"
          />
          <p className="mono-label">Illustrative target application</p>
        </div>
        <div className="autonomy-marketing-buyers__content">
          <p className="eyebrow">{buyers.eyebrow}</p>
          <h2 id="autonomy-buyers-title">{buyers.headline}</h2>
          <dl>
            {buyers.items.map((item) => (
              <div key={item.label}>
                <dt>{item.label}</dt>
                <dd>{item.detail}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </>
  );
}
