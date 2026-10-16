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
      <div className="section-rule">
        <p className="eyebrow">{editorial.eyebrow}</p>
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
                {application.route && application.action ? (
                  <Link
                    className="application-list__link"
                    href={application.route}
                  >
                    {application.action}
                  </Link>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
      </Reveal>

      <div
        className="environment-media"
        aria-label="Application visualizations"
      >
        <Reveal as="div" className="environment-media__weather" variant="media">
          <figure>
            <div className="environment-media__weather-image">
              <Image
                src="/media/environment/weather-atlas.webp"
                alt="Six road scenes comparing optical visibility with range and motion sensing under clear, wet, foggy, and obscured conditions."
                fill
                sizes="(max-width: 900px) calc(100vw - 2rem), 42vw"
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
          <figure>
            <DeferredMotionMedia
              posterSrc="/media/rail/corridor-visualization-poster.webp"
              motionSrc="/media/rail/corridor-visualization.webp"
              alt="Research visualization of rail geometry, detected objects, and a forward cab view through a curved corridor."
              sizes="(max-width: 900px) calc(100vw - 2rem), 34vw"
            />
            <figcaption>
              <span className="mono-label">Exploratory corridor direction</span>
              <p>
                Onboard sensing can combine with wayside nodes where curves,
                tunnels, and crossings limit sight lines.
              </p>
            </figcaption>
          </figure>
        </Reveal>
      </div>

      <WeatherConditionExplorer />
    </section>
  );
}
