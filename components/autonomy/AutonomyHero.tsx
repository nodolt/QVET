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
          src="/media/autonomy/fusion-hero.webp"
          alt="Daylight street scene with vehicles, pedestrians, tracked objects, and sparse spatial returns."
          fill
          priority
          sizes="(max-width: 900px) calc(100vw - 3rem), 28rem"
        />
      </figure>
    </section>
  );
}
