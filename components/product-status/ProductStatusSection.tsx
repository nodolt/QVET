import { siteContent } from "@/content/site-content";

import { Reveal } from "../shared/Reveal";
import { TechnologyReadiness } from "./TechnologyReadiness";

export function ProductStatusSection() {
  const { productStatus } = siteContent;

  return (
    <section
      className="product-status section-shell screen"
      id="product-status"
      aria-labelledby="product-status-title"
    >
      <div className="section-rule">
        <p className="eyebrow">{productStatus.eyebrow}</p>
      </div>

      <Reveal className="product-status__heading" variant="heading">
        <h2 id="product-status-title">{productStatus.headline}</h2>
        <p className="section-lead">{productStatus.readinessKicker}</p>
      </Reveal>

      <Reveal delay={0.02}>
        <TechnologyReadiness />
      </Reveal>

      <Reveal delay={0.03}>
        <dl className="product-status__evidence ruled-grid">
          {productStatus.evidence.map((item) => (
            <div key={item.label}>
              <dt className="mono-label">{item.label}</dt>
              <dd>{item.detail}</dd>
            </div>
          ))}
        </dl>
      </Reveal>

      <div className="product-status__prototype section-split">
        <Reveal className="product-status__prototype-heading" variant="heading">
          <h3>{productStatus.prototype.headline}</h3>
        </Reveal>
        <Reveal
          className="product-status__prototype-body section-lead"
          delay={0.06}
        >
          <p>{productStatus.prototype.body}</p>
        </Reveal>
      </div>
    </section>
  );
}
