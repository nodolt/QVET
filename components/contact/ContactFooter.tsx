import { siteContent } from "@/content/site-content";

import { NavBrandLogo } from "../navigation/NavBrandLogo";
import { Reveal } from "../shared/Reveal";
import { ContactFooterBackdrop } from "./ContactFooterBackdrop";

export function ContactFooter() {
  const { businessModel, contact } = siteContent;

  return (
    <footer className="contact-footer">
      <ContactFooterBackdrop />
      <div className="contact-footer__veil" aria-hidden="true" />

      <div className="contact-footer__inner section-shell">
        <section
          className="contact-footer__business screen"
          id="business-model"
          aria-labelledby="business-model-title"
        >
          <div className="section-rule">
            <p className="eyebrow">{businessModel.eyebrow}</p>
          </div>
          <div className="section-split section-split--media">
            <Reveal variant="heading">
              <h2 id="business-model-title">{businessModel.headline}</h2>
            </Reveal>
            <Reveal as="div" variant="media">
              <ul aria-label="QVET commercial models">
                {businessModel.stages.map((stage) => (
                  <li key={stage.label}>
                    <strong>{stage.label}</strong>
                    <div>
                      <span>{stage.scale}</span>
                      <p>{stage.detail}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </Reveal>
          </div>
        </section>

        <section
          className="contact-footer__contact screen"
          id="contact"
          aria-labelledby="contact-title"
        >
          <div className="section-rule">
            <p className="eyebrow">{contact.eyebrow}</p>
          </div>
          <Reveal variant="heading">
            <h2 id="contact-title">{contact.headline}</h2>
          </Reveal>

          <Reveal className="contact-footer__cards ruled-grid" delay={0.04}>
            {contact.cards.map((card) => (
              <div className="contact-footer__card" key={card.audience}>
                <p className="contact-footer__card-audience mono-label">
                  {card.audience}
                </p>
                <p className="contact-footer__card-title">{card.title}</p>
                <p className="contact-footer__card-detail">{card.detail}</p>
              </div>
            ))}
          </Reveal>

          <Reveal className="contact-footer__status" delay={0.06}>
            <p className="mono-label">{contact.emailPrompt}</p>
            <div className="contact-footer__channels">
              <a
                className="contact-footer__email"
                href={`mailto:${contact.email}`}
              >
                {contact.email}
              </a>
              <a
                className="contact-footer__linkedin"
                href={contact.linkedin}
                rel="noreferrer"
                target="_blank"
              >
                LinkedIn
              </a>
            </div>
          </Reveal>

          <div className="contact-footer__meta">
            <a
              className="contact-footer__brand"
              href="#top"
              aria-label="QVET, back to top"
            >
              <NavBrandLogo />
            </a>
            <p className="contact-footer__copyright">{contact.copyright}</p>
            <a className="contact-footer__top" href="#top">
              Back to top ↑
            </a>
          </div>
        </section>
      </div>
    </footer>
  );
}
