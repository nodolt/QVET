import Image from "next/image";

import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";

export function EditorialTransition() {
  const { editorial } = siteContent;

  return (
    <section
      className="editorial-transition section-shell"
      id="applications"
      aria-labelledby="applications-title"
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
            <h2 id="applications-title">{editorial.statement}</h2>
          </Reveal>
          <Reveal className="editorial-transition__body" delay={0.06}>
            <p>{editorial.primary}</p>
          </Reveal>
        </div>

        <Reveal className="editorial-transition__image" variant="media">
          <Image
            src="/visual-01.jpg"
            alt={editorial.imageAlt}
            fill
            sizes="(max-width: 900px) 82vw, 38vw"
          />
          <p className="mono-label">Changing physical environment</p>
        </Reveal>
      </div>

      <Reveal delay={0.04}>
        <ol className="application-list" aria-label="QVET applications">
          {editorial.applications.map((application, index) => (
            <li key={application.label}>
              <span className="mono-label">
                {String(index + 1).padStart(2, "0")}
              </span>
              <div>
                <p className="application-list__status mono-label">
                  {application.status}
                </p>
                <h3>{application.label}</h3>
                <p>{application.detail}</p>
              </div>
            </li>
          ))}
        </ol>
      </Reveal>
    </section>
  );
}
