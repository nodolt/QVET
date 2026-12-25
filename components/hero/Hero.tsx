import Image from "next/image";
import { type CSSProperties, Fragment } from "react";

import { type PartnerGroup, siteContent } from "@/content/site-content";

type LogoStyle = CSSProperties & {
  "--logo-height": string;
  "--logo-trim"?: number;
};

const partnerGroups: readonly PartnerGroup[] = siteContent.hero.partnerGroups;

export function Hero() {
  return (
    <section className="hero" id="top" aria-labelledby="hero-title">
      <div className="hero__content">
        <h1 className="hero__title" id="hero-title">
          {siteContent.hero.headlineLines.map((line) => (
            <Fragment key={line}>
              <span className="hero__title-line">{line}</span>{" "}
            </Fragment>
          ))}
        </h1>
        <div className="hero__lead">
          <div className="hero__network-note">
            <div
              className="hero__network-marks"
              role="img"
              aria-label="QVET and Solana"
            >
              <Image
                className="hero__network-logo"
                src="/media/brand/qvet-mark.svg"
                alt=""
                width={32}
                height={32}
                aria-hidden="true"
              />
              <span aria-hidden="true">&times;</span>
              <Image
                className="hero__network-logo"
                src="/solana-logo-mark.svg"
                alt=""
                width={32}
                height={32}
                aria-hidden="true"
              />
            </div>
            <p>
              {siteContent.hero.networkLines.map((line) => (
                <Fragment key={line}>
                  <span>{line}</span>{" "}
                </Fragment>
              ))}
            </p>
          </div>
          <nav className="hero__actions" aria-label="Explore QVET applications">
            {siteContent.hero.actions.map((action) => (
              <a className="hero__action" href={action.href} key={action.href}>
                {action.label}
              </a>
            ))}
          </nav>
          <div
            className="hero__partner-line"
            role="group"
            aria-label="QVET backing and technology partners"
          >
            {partnerGroups.map((group) => (
              <div className="hero__partner-group" key={group.label}>
                <span className="mono-label">{group.label}</span>
                <div className="hero__partner-logos">
                  {group.logos.map((logo) => {
                    const logoStyle: LogoStyle = {
                      "--logo-height": `${logo.displayHeight}rem`,
                      "--logo-trim": logo.trim,
                    };

                    return (
                      <span
                        className="hero__partner-mark"
                        data-label={
                          logo.nameDisplay === "tooltip" ? logo.name : undefined
                        }
                        key={logo.name}
                      >
                        <Image
                          className="hero__partner-logo"
                          data-invert={logo.invert || undefined}
                          data-strengthen={logo.strengthen || undefined}
                          data-named={
                            logo.nameDisplay === "inline" || undefined
                          }
                          style={logoStyle}
                          src={logo.src}
                          alt={`${logo.name} logo`}
                          width={logo.width}
                          height={logo.height}
                          loading="eager"
                          sizes="144px"
                        />
                        {logo.nameDisplay === "inline" ? (
                          <span className="hero__partner-name">
                            {logo.name}
                          </span>
                        ) : null}
                      </span>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="hero__aside">
          <figure className="hero__application-visual">
            <Image
              src="/visual-03.jpg"
              alt="Machine-readable view of street geometry and persistent physical features."
              fill
              preload
              sizes="(max-width: 1023px) 100vw, 40rem"
            />
          </figure>
          <p className="hero__supporting">{siteContent.hero.supporting}</p>
        </div>
      </div>
    </section>
  );
}
