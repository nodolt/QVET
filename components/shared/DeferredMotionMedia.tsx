"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

import { prefersDataSaver, prefersReducedMotion } from "@/lib/performance";

interface DeferredMotionMediaProps {
  readonly alt: string;
  readonly motionSrc: string;
  readonly posterSrc: string;
  readonly sizes: string;
}

export function DeferredMotionMedia({
  alt,
  motionSrc,
  posterSrc,
  sizes,
}: DeferredMotionMediaProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [isNearViewport, setIsNearViewport] = useState(false);
  const [motionLoaded, setMotionLoaded] = useState(false);

  useEffect(() => {
    const root = rootRef.current;
    if (!root || prefersReducedMotion() || prefersDataSaver()) return;

    const observer = new IntersectionObserver(
      ([entry]) => setIsNearViewport(Boolean(entry?.isIntersecting)),
      { rootMargin: "220px 0px", threshold: 0.01 },
    );
    observer.observe(root);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      className="deferred-motion-media"
      data-motion-loaded={motionLoaded || undefined}
      ref={rootRef}
      aria-busy={isNearViewport && !motionLoaded}
    >
      <span className="deferred-motion-media__skeleton" aria-hidden="true" />
      <Image
        className="deferred-motion-media__poster"
        src={posterSrc}
        alt={alt}
        fill
        sizes={sizes}
      />
      {isNearViewport ? (
        <Image
          className="deferred-motion-media__motion"
          src={motionSrc}
          alt=""
          aria-hidden="true"
          fill
          sizes={sizes}
          unoptimized
          onLoad={() => setMotionLoaded(true)}
          onError={() => setMotionLoaded(false)}
        />
      ) : null}
    </div>
  );
}
