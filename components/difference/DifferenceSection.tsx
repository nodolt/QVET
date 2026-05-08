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
        <p className="mono-label" aria-hidden="true">
          08 / 10
        </p>
      </div>

      <div className="difference-section__intro editorial-grid">
        <Reveal className="difference-section__heading" variant="heading">
          <h2 id="difference-title">{difference.headline}</h2>
        </Reveal>
        <Reveal className="difference-section__body" delay={0.06}>
          <p>{difference.body}</p>
        </Reveal>
      </div>

      <Reveal>
        <dl className="difference-moats" aria-label="QVET advantages">
          {difference.moats.map((moat, index) => (
            <div key={moat.label}>
              <dt>
                <span className="mono-label">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <strong>{moat.label}</strong>
              </dt>
              <dd>{moat.detail}</dd>
            </div>
          ))}
        </dl>
      </Reveal>

      <Reveal variant="media">
        <div className="difference-table-wrap">
          <table className="difference-table">
            <caption className="visually-hidden">
              {difference.tableCaption}
            </caption>
            <thead>
              <tr>
                {difference.columns.map((column) => (
                  <th key={column} scope="col" className="mono-label">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {difference.rows.map((row) => (
                <tr
                  key={row.system}
                  data-highlight={row.highlight || undefined}
                >
                  <th scope="row">{row.system}</th>
                  <td>{row.sensing}</td>
                  <td>{row.data}</td>
                  <td>{row.decision}</td>
                  <td>{row.coordination}</td>
                  <td>{row.deployment}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Reveal>
    </section>
  );
}
