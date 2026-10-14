import Image from "next/image";
import Link from "next/link";

import { autonomyContent } from "@/content/autonomy-content";

export function AutonomyHero() {
  const { hero } = autonomyContent;

  return (
    <section
      className="autonomy-marketing-hero"
      id="top"
      aria-labelledby="autonomy-hero-title"
    >
      <div className="autonomy-marketing-hero__copy">
        <p className="eyebrow">{hero.eyebrow}</p>
        <h1 id="autonomy-hero-title">{hero.headline}</h1>
        <p className="autonomy-marketing-hero__body">{hero.body}</p>
        <div className="autonomy-marketing-hero__actions">
          <a href="#workflow">See how it works</a>
          <Link href="/autonomy/demo">Explore technical demo</Link>
        </div>
        <p className="autonomy-marketing-hero__note mono-label">{hero.note}</p>
      </div>

      <figure className="autonomy-marketing-hero__media">
        <Image
          src="/visual-01.jpg"
          alt="An urban intersection at night with vehicles and pedestrians moving through several approaches."
          fill
          priority
          sizes="(max-width: 900px) 100vw, 52vw"
        />
        <figcaption className="mono-label">Urban operating context</figcaption>
      </figure>
    </section>
  );
}
