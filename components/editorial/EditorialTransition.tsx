import Image from "next/image";
import Link from "next/link";

import { siteContent } from "@/content/site-content";

import { DeferredMotionMedia } from "../shared/DeferredMotionMedia";
import { Reveal } from "../shared/Reveal";
import { WeatherConditionExplorer } from "./WeatherConditionExplorer";

export function EditorialTransition() {
  const { editorial } = siteContent;

  return (
    <section
      className="editorial-transition section-shell"
      id="applications"
      aria-labelledby="applications-title"
    >
      <div className="screen">
        <div className="section-rule">
          <p className="eyebrow">{editorial.eyebrow}</p>
        </div>

        <div className="section-split section-split--media">
          <div className="section-copy">
            <Reveal variant="heading">
              <h2 id="applications-title">{editorial.statement}</h2>
            </Reveal>
            <Reveal
              className="editorial-transition__body section-lead"
              delay={0.06}
            >
              <p>{editorial.primary}</p>
            </Reveal>
          </div>

          <Reveal className="editorial-transition__image" variant="media">
            <Image
              src="/visual-01.jpg"
              alt={editorial.imageAlt}
              fill
              sizes="(max-width: 1023px) 100vw, 40rem"
            />
          </Reveal>
        </div>

        <Reveal delay={0.04}>
          <ul
            className="application-list ruled-grid"
            aria-label="QVET applications"
          >
            {editorial.applications.map((application) => (
              <li key={application.label}>
                <p className="application-list__status mono-label">
                  {application.status}
                </p>
                <h3>{application.label}</h3>
                <p>{application.detail}</p>
                {application.route && application.action ? (
                  <Link
                    className="application-list__link"
                    href={application.route}
                  >
                    {application.action}
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        </Reveal>
      </div>

      <div className="screen">
        <div
          className="environment-media"
          aria-label="Application visualizations"
        >
          <Reveal
            as="div"
            className="environment-media__weather"
            variant="media"
          >
            <figure>
              <div className="environment-media__weather-image">
                <Image
                  src="/media/environment/weather-atlas.webp"
                  alt="Six road scenes comparing optical visibility with range and motion sensing under clear, wet, foggy, and obscured conditions."
                  fill
                  sizes="(max-width: 767px) 100vw, (max-width: 1023px) 40rem, 44rem"
                />
              </div>
              <figcaption>
                <span className="mono-label">All-weather context</span>
                <p>
                  Optical detail can fall away while range and movement returns
                  remain available to the machine.
                </p>
              </figcaption>
            </figure>
          </Reveal>

          <Reveal as="div" className="environment-media__rail" variant="media">
            <figure id="corridor-direction">
              <DeferredMotionMedia
                posterSrc="/media/rail/corridor-visualization-poster.webp"
                motionSrc="/media/rail/corridor-visualization.webp"
                alt="Research visualization of rail geometry, detected objects, and a forward cab view through a curved corridor."
                sizes="(max-width: 767px) 100vw, (max-width: 1023px) 40rem, 24rem"
              />
              <figcaption>
                <span className="mono-label">
                  Exploratory corridor direction
                </span>
                <p>
                  Onboard sensing can combine with wayside nodes where curves,
                  tunnels, and crossings limit sight lines.
                </p>
              </figcaption>
            </figure>
          </Reveal>
        </div>

        <WeatherConditionExplorer />
      </div>
    </section>
  );
}
