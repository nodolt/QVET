import { siteContent } from "@/content/site-content";

import { NavBrandLogo } from "../navigation/NavBrandLogo";
import { Reveal } from "../shared/Reveal";
import { ContactFooterBackdrop } from "./ContactFooterBackdrop";

export function ContactFooter() {
  const { businessModel, contact } = siteContent;

  return (
    <footer className="contact-footer" id="contact">
      <ContactFooterBackdrop />
      <div className="contact-footer__veil" aria-hidden="true" />

      <div className="contact-footer__inner section-shell">
        <section
          className="contact-footer__business"
          id="business-model"
          aria-labelledby="business-model-title"
        >
          <div className="contact-footer__business-intro">
            <p className="eyebrow">{businessModel.eyebrow}</p>
            <Reveal variant="heading">
              <h2 id="business-model-title">{businessModel.headline}</h2>
            </Reveal>
          </div>
          <Reveal as="div" variant="media">
            <ul aria-label="QVET commercial models">
              {businessModel.stages.map((stage) => (
                <li key={stage.label}>
                  <strong>{stage.label}</strong>
                  <span>{stage.scale}</span>
                  <p>{stage.detail}</p>
                </li>
              ))}
            </ul>
          </Reveal>
        </section>

        <div className="contact-footer__lead editorial-grid">
          <div className="section-rule contact-footer__rule">
            <p className="eyebrow">{contact.eyebrow}</p>
          </div>
          <Reveal className="contact-footer__headline" variant="heading">
            <h2>{contact.headline}</h2>
          </Reveal>
        </div>

        <Reveal className="contact-footer__cards" delay={0.04}>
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
          <p className="contact-footer__email-prompt mono-label">
            {contact.emailPrompt}
          </p>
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
      </div>
    </footer>
  );
}
